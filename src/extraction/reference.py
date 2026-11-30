"""Build the Lab 13 reference from the checked-in span annotations."""

import argparse
from pathlib import Path

import spacy

from src.extraction.corpus import write_jsonl
from src.extraction.schema import corpus_documents, distinct, ground


TYPES = {
    "a": "asset", "p": "process", "r": "resource", "o": "output",
    "q": "quantity", "h": "actor", "e": "event",
}


def mention(annotated):
    kind, text = annotated.split(":", 1)
    return {"text": text, "type": TYPES[kind]}


def annotate(documents, labels):
    nlp = spacy.blank("en")
    nlp.add_pipe("sentencizer")
    rows = []
    document = None
    for number, line in enumerate(labels.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            document = documents[line.removeprefix("[").removesuffix("]")]
            sentences = [sentence.text.strip() for sentence in nlp(document["text"]).sents]
            continue
        if not document:
            raise ValueError(f"No document header before annotation line {number}")
        index, subject, relation, obj = line.split(" | ")
        try:
            rows.append(ground(document, {
                "subject": mention(subject), "relation": relation, "object": mention(obj),
                "evidence": sentences[int(index)], "confidence": 1.0,
            }, method="gold", model="openai/gpt-6.2-sol", prompt_version="reference-assistant-1.0"))
        except ValueError as exc:
            raise ValueError(f"{document['doc_id']} annotation line {number}: {exc}") from exc
    return distinct(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="data/lab13/corpus.jsonl")
    parser.add_argument("--labels", default="data/lab13/annotations.txt")
    parser.add_argument("--output", default="data/lab13/gold.jsonl")
    args = parser.parse_args()
    documents = corpus_documents(args.corpus)
    rows = annotate(documents, Path(args.labels).read_text(encoding="utf-8"))
    count = len({row["doc_id"] for row in rows})
    if len(rows) < 150 or count < 20:
        raise SystemExit(f"Reference has {len(rows)} claims across {count} documents; needs 150/20")
    write_jsonl(args.output, rows)
    print(f"Saved {len(rows)} reference claims across {count} documents")


if __name__ == "__main__":
    main()
