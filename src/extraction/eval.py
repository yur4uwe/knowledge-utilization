"""Score Lab 13 extraction on a held-out document split."""

import argparse
import json
from collections import Counter
from pathlib import Path

from src.extraction.corpus import read_jsonl
from src.extraction.schema import ENTITY_TYPES, RELATIONS, claim_key, corpus_documents


def metrics(expected, predicted):
    tp = len(expected & predicted)
    fp = len(predicted - expected)
    fn = len(expected - predicted)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    return {
        "tp": tp, "fp": fp, "fn": fn, "support": tp + fn, "precision": precision,
        "recall": recall, "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0,
    }


def score(expected, predicted, *, strict=True):
    gold = {claim_key(row, strict=strict) for row in expected}
    proposed = {claim_key(row, strict=strict) for row in predicted}
    return {
        "overall": metrics(gold, proposed),
        "relations": {
            rel: metrics({key for key in gold if key[2] == rel},
                         {key for key in proposed if key[2] == rel})
            for rel in RELATIONS
        },
    }


def entity_score(expected, predicted):
    def mentions(claims):
        return {
            (row["doc_id"], row[role]["type"], row[role]["start"], row[role]["end"])
            for row in claims
            for role in ["subject", "object"]
        }

    gold, proposals = mentions(expected), mentions(predicted)
    return {
        "overall": metrics(gold, proposals),
        "types": {
            kind: metrics({key for key in gold if key[1] == kind},
                          {key for key in proposals if key[1] == kind})
            for kind in ENTITY_TYPES
        },
    }


def claim_summary(row):
    return {
        "doc": row["doc_id"], "subject": row["subject"]["text"],
        "relation": row["relation"], "object": row["object"]["text"],
        "evidence": row["evidence"], "offset": row["evidence_start"],
    }


def compare_errors(expected, predicted):
    gold = {claim_key(row): row for row in expected}
    proposed = {claim_key(row): row for row in predicted}
    normalized = {claim_key(row, strict=False): row for row in expected}
    missed = gold.keys() - proposed.keys()
    extra = proposed.keys() - gold.keys()
    counts, examples = Counter(), {}

    def record(category, row, reference=None):
        counts[category] += 1
        examples.setdefault(category, [])
        if len(examples[category]) < 6:
            examples[category].append({
                "claim": claim_summary(row),
                "reference": claim_summary(reference) if reference else None,
            })

    for key in sorted(extra):
        row = proposed[key]
        doc, subject, relation, obj = claim_key(row, strict=False)
        reversed_key = (doc, obj, relation, subject)
        normal_key = (doc, subject, relation, obj)
        if reversed_key in normalized:
            record("direction", row, normalized[reversed_key])
        elif normal_key in normalized:
            record("span_or_type", row, normalized[normal_key])
        else:
            record("unmatched_prediction", row)
    for key in sorted(missed):
        record("missed_reference", gold[key])
    return {"counts": dict(counts), "examples": examples}


def audit_cost(logs, count):
    units = [unit for doc in logs for unit in doc.get("chunks", [doc])]
    calls = [call for unit in units for call in unit.get("prior_attempts", []) + unit["attempts"]]
    selected = [unit["attempts"][unit["selected_attempt"] - 1] for unit in units]
    costs = [call["cost"] for call in calls if call["cost"] is not None]
    rejected = [entry for call in selected for entry in call["rejected"]]
    without_quote = sum(not entry["has_quote"] for entry in rejected)
    denominator = sum(
        call.get("proposal_count", len(call["accepted"]) + len(call["rejected"]))
        for call in selected
    )
    all_rejected = [entry for call in calls for entry in call["rejected"]]
    return {
        "attempts": len(calls), "billing_records": len(costs),
        "cost_per_document_usd": sum(costs) / count if costs else None,
        "selected_candidates": denominator, "selected_without_quote": without_quote,
        "without_quote_rate": without_quote / denominator if denominator else None,
        "all_attempts_without_quote": sum(not entry["has_quote"] for entry in all_rejected),
        "all_attempts_known_rejections": len(all_rejected),
    }


def evaluate(docs, gold, rules, llm, logs):
    results = {}
    for name, predictions in (("rules", rules), ("llm", llm)):
        results[name] = {
            "claims": len(predictions),
            "strict": score(gold, predictions),
            "normalized": score(gold, predictions, strict=False),
            "entities": entity_score(gold, predictions),
            "error_review": compare_errors(gold, predictions),
        }
    results["rules"]["audit"] = {
        "cost_per_document_usd": 0, "selected_candidates": len(rules),
        "selected_without_quote": 0, "without_quote_rate": 0,
    }
    if {doc["doc_id"] for doc in logs} != docs:
        raise ValueError("LLM audit does not cover exactly the evaluation split")
    results["llm"]["audit"] = audit_cost(logs, len(docs))
    return {"documents": sorted(docs), "reference_claims": len(gold), **results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--corpus", default="data/lab13/corpus.jsonl")
    parser.add_argument("--gold", default="data/lab13/gold.jsonl")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    docs = corpus_documents(args.corpus, args.split)
    gold = [row for row in read_jsonl(args.gold) if row["doc_id"] in docs]
    rules = read_jsonl(f"data/lab13/predictions/rules_{args.split}.jsonl")
    llm = read_jsonl(f"data/lab13/predictions/llm_{args.split}.jsonl")
    for row in rules + llm:
        if row["doc_id"] not in docs or row["source_sha256"] != docs[row["doc_id"]]["sha256"]:
            raise ValueError("Prediction written against a different corpus or split")
    logs = read_jsonl(f"docs/llm_log/lab13/llm-{args.split}.jsonl")
    results = evaluate(set(docs), gold, rules, llm, logs)
    Path(args.output).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    for method in ("rules", "llm"):
        total = results[method]["strict"]["overall"]
        print(f"{method}: P={total['precision']:.3f} R={total['recall']:.3f} F1={total['f1']:.3f}")


if __name__ == "__main__":
    main()
