"""Run the three SR 13 baselines and score them against human labels."""

import argparse
import hashlib
import json
import random
import re
from pathlib import Path
from threading import Event
from time import perf_counter

import spacy

from src.extraction.corpus import read_jsonl, write_jsonl
from src.extraction.eval import metrics
from src.extraction.extract_llm import (
    complete, extract_numbered, numbered_sentences, selected_document_attempts,
)
from src.extraction.extract_rules import MATCHERS, MODEL, VOCAB
from src.extraction.schema import RELATIONS, corpus_documents, locate, normalize


DATA = Path("data/se13")
CORPUS = "data/lab13/corpus.jsonl"
LLM = "openai/gpt-5.6-luna#none"
VERBS = {verb: relation for relation, verbs in MATCHERS.items() for verb in verbs}


def sample(split, size, seed):
    pool = {}
    for doc in sorted(corpus_documents(CORPUS, split).values(), key=lambda row: row["doc_id"]):
        for index, text in enumerate(numbered_sentences(doc["text"]), 1):
            pool.setdefault(text, {
                "id": f"{doc['doc_id']}:{index}", "text": text,
                "source": doc["source"], "source_sha256": doc["sha256"],
            })
    return random.Random(seed).sample(list(pool.values()), size)


def prepare():
    DATA.mkdir(exist_ok=True)
    for name, rows in (("sentences", sample("test", 50, 13)), ("pilot", sample("dev", 4, 14))):
        path = DATA / f"{name}.jsonl"
        if path.exists() and read_jsonl(path) != rows:
            raise ValueError(f"Frozen data differs: {path}")
        if not path.exists():
            write_jsonl(path, rows)
    labels = DATA / "gold.jsonl"
    if not labels.exists():
        write_jsonl(labels, ({**row, "triples": None} for row in read_jsonl(DATA / "sentences.jsonl")))


def surface_forms(verb):
    if verb == "make":
        return r"make(?:s)?|made|making"
    if verb == "supply":
        return r"suppl(?:y|ies|ied|ying)"
    if verb.endswith("e"):
        return rf"{verb}(?:s|d)?|{verb[:-1]}ing"
    return rf"{verb}(?:s|ed|ing)?"


MENTION = "(?:" + "|".join(VOCAB.values()) + ")"
ACTIVE = {
    relation: re.compile(
        rf"(?P<s>{MENTION})\s+(?:can\s+)?(?:"
        + "|".join(surface_forms(verb) for verb in verbs)
        + rf")\s+(?:an?\s+|the\s+)?(?P<o>{MENTION})",
        re.I,
    )
    for relation, verbs in MATCHERS.items()
}
SPECIAL = {
    "part_of": re.compile(
        rf"(?P<s>{MENTION})\s+(?:is|are)\s+(?:a\s+)?part of\s+(?:the\s+|an?\s+)?(?P<o>{MENTION})",
        re.I,
    ),
    "converts": re.compile(
        rf"\b(?:converts?|transforms?)\s+(?P<s>{MENTION})\s+into\s+(?P<o>{MENTION})",
        re.I,
    ),
}


def rules(text):
    return [
        (match["s"], relation, match["o"])
        for relation, pattern in (ACTIVE | SPECIAL).items()
        for match in pattern.finditer(text)
    ]


def parsed(doc):
    phrases = {
        chunk.root.i: doc[chunk.start + (chunk[0].dep_ == "det"):chunk.end].text
        for chunk in doc.noun_chunks if chunk.root.pos_ != "PRON"
    }
    for verb in doc:
        if verb.pos_ != "VERB" or any(child.dep_ == "neg" for child in verb.children):
            continue
        children = {child.dep_: child for child in verb.children}
        subject, obj = children.get("nsubj"), children.get("dobj")
        relation = VERBS.get(verb.lemma_)
        if "nsubjpass" in children:
            subject, obj = None, children["nsubjpass"]
            agent = children.get("agent")
            if agent is not None:
                subject = next((child for child in agent.children if child.dep_ == "pobj"), None)
        if verb.lemma_ in {"convert", "transform"}:
            subject, obj = obj, None
            for prep in verb.children:
                if prep.dep_ == "prep" and prep.lower_ in {"into", "to"}:
                    obj = next((child for child in prep.children if child.dep_ == "pobj"), None)
            relation = "converts"
        elif verb.lemma_ in {"contain", "include"}:
            subject, obj, relation = obj, subject, "part_of"
        if relation and subject is not None and obj is not None:
            for left in (subject, *subject.conjuncts):
                for right in (obj, *obj.conjuncts):
                    if left.i in phrases and right.i in phrases:
                        yield phrases[left.i], relation, phrases[right.i]


def run_local(rows, directory):
    start = perf_counter()
    rule_rows = [{"id": row["id"], "triples": rules(row["text"])} for row in rows]
    rule_time = perf_counter() - start
    start = perf_counter()
    nlp = spacy.load(MODEL, exclude=["ner"])
    load_time = perf_counter() - start
    start = perf_counter()
    parsed_rows = [
        {"id": row["id"], "triples": list(parsed(doc))}
        for row, doc in zip(rows, nlp.pipe(row["text"] for row in rows), strict=True)
    ]
    parse_time = perf_counter() - start
    write_jsonl(directory / "rules.jsonl", rule_rows)
    write_jsonl(directory / "spacy.jsonl", parsed_rows)
    write_jsonl(directory / "local-cost.jsonl", [
        {"method": "rules", "seconds": rule_time, "api_usd": 0},
        {"method": "spacy", "seconds": parse_time, "load_seconds": load_time, "api_usd": 0,
         "spacy": spacy.__version__, "model": MODEL, "version": nlp.meta["version"]},
    ])


def batches(rows):
    by_source = {}
    for row in rows:
        by_source.setdefault(row["source"], []).append(row)
    for group in by_source.values():
        batch = []
        for row in group:
            texts = [item["text"] for item in [*batch, row]]
            if batch and (len(batch) == 4 or numbered_sentences("\n".join(texts)) != texts):
                yield batch
                batch = []
            batch.append(row)
        yield batch


def run_llm(rows, directory):
    audit = directory / "llm-audit.jsonl"
    records = {row["doc_id"]: row for row in read_jsonl(audit)} if audit.exists() else {}
    stopped = Event()
    predictions = {}
    for group in batches(rows):
        texts = [row["text"] for row in group]
        text = "\n".join(texts)
        if numbered_sentences(text) != texts:
            raise ValueError("Batch changes sentence boundaries")
        ids = [row["id"] for row in group]
        doc = {"doc_id": ids[0], "text": text, "source": group[0]["source"], "split": "se13",
               "sha256": hashlib.sha256(text.encode()).hexdigest()}
        record = records.get(doc["doc_id"])
        if record and (record["source_sha256"], record["model"], record["ids"]) != (
            doc["sha256"], LLM, ids
        ):
            raise ValueError(f"Incompatible audit record: {doc['doc_id']}")
        if not record or not complete(record):
            start = perf_counter()
            updated = extract_numbered(doc, LLM, 4, record, stopped)
            updated.update(ids=ids, seconds=perf_counter() - start + (record or {}).get("seconds", 0))
            record = records[doc["doc_id"]] = updated
            write_jsonl(audit, records.values())
        if complete(record):
            by_sentence = {sentence: [] for sentence in texts}
            for call in selected_document_attempts(record):
                for claim in call["accepted"]:
                    by_sentence[claim["evidence"]].append((
                        claim["subject"]["text"], claim["relation"], claim["object"]["text"],
                    ))
            predictions.update({row["id"]: by_sentence[row["text"]] for row in group})
        if stopped.is_set():
            break
    write_jsonl(directory / "llm.jsonl", [
        {"id": row["id"], "triples": predictions[row["id"]]}
        for row in rows if row["id"] in predictions
    ])
    if len(predictions) != len(rows):
        raise SystemExit(f"LLM incomplete: {len(predictions)}/{len(rows)}; see {audit}")


def keys(rows, sentences):
    if len(rows) != len(sentences) or {row["id"] for row in rows} != sentences.keys():
        raise ValueError("Results must cover each sentence exactly once")
    result = {}
    for row in rows:
        sid = row["id"]
        if not isinstance(row["triples"], list):
            raise ValueError(f"{sid}: missing triple list; use [] for a reviewed negative")
        for subject, relation, obj in row["triples"]:
            if relation not in RELATIONS:
                raise ValueError(f"{sid}: unknown predicate {relation!r}")
            left, right = locate(sentences[sid], subject), locate(sentences[sid], obj)
            if left[0] < right[1] and right[0] < left[1]:
                raise ValueError(f"{sid}: overlapping arguments")
            result[sid, normalize(subject), relation, normalize(obj)] = (sid, subject, relation, obj)
    return result


def evaluate(rows, directory):
    sentences = {row["id"]: row["text"] for row in rows}
    expected = keys(read_jsonl(DATA / "gold.jsonl"), sentences)
    results = {row["method"]: row for row in read_jsonl(directory / "local-cost.jsonl")}
    records = read_jsonl(directory / "llm-audit.jsonl")
    calls = [
        call for record in records for chunk in record["chunks"]
        for call in chunk.get("prior_attempts", []) + chunk["attempts"]
    ]
    costs = [call["cost"] for call in calls if call["cost"] is not None]
    results["llm"] = {
        "model": LLM, "seconds": sum(row["seconds"] for row in records),
        "api_usd": sum(costs) if len(costs) == len(calls) else None,
        "recorded_api_usd": sum(costs) if costs else None,
        "billed_attempts": len(costs), "attempts": len(calls),
    }
    for method, result in results.items():
        predicted = keys(read_jsonl(directory / f"{method}.jsonl"), sentences)
        result.update(metrics(expected.keys(), predicted.keys()))
        result["false_positives"] = [predicted[key] for key in sorted(predicted.keys() - expected.keys())]
        result["false_negatives"] = [expected[key] for key in sorted(expected.keys() - predicted.keys())]
    (DATA / "scores.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["prepare", "local", "llm", "score"])
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    if args.task == "prepare":
        prepare()
        return
    if args.task == "score" and args.pilot:
        parser.error("Only the frozen benchmark has gold labels")
    rows = read_jsonl(DATA / ("pilot.jsonl" if args.pilot else "sentences.jsonl"))
    directory = DATA / ("pilot" if args.pilot else "predictions")
    directory.mkdir(exist_ok=True)
    {"local": run_local, "llm": run_llm, "score": evaluate}[args.task](rows, directory)


if __name__ == "__main__":
    main()
