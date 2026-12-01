"""Measure the same quality profile on both Lab 14 snapshots."""

import argparse
import hashlib
import json
import random
from datetime import date
from pathlib import Path

from rdflib import RDFS, Graph

from src.quality.dedup import ENERGY, SEED, read_csv, records, write_csv
from src.quality.gate import inspect
from src.quality.model import jsonl
from src.quality.snapshot import BASELINE, CLEANED, FILES
from src.retrieval.corpus import clean_text


BENCHMARK_INPUTS = ("data/eval/rag_eval.jsonl", "src/rag/prompts/rag_v1.md", "docs/lab14/evidence/rag/benchmark_overrides.json")
BASE_REVISION = "49e5040"


def projection_fields(node, graph):
    subject = ENERGY[node["id"]]
    yield "name", str(graph.value(subject, RDFS.label)), node.get("name")
    field_map = {
        "hasVoltageLevelKV": "voltageKV",
        "hasRatedActivePowerMW": "demandMW" if node["label"] == "PowerConsumer" else "capacityMW",
        "hasTripTimeMS": "tripTimeMS",
        "hasOperatingStatus": "status",
        "hasGridFrequencyHz": "gridFrequencyHz",
        "hasFaultCurrentKA": "faultCurrentKA",
    }
    for predicate, field in field_map.items():
        expected = graph.value(subject, ENERGY[predicate])
        if expected is not None:
            yield field, expected.toPython(), node.get(field)


def compare_projection(node, graph):
    mismatches = []
    for field, expected, actual in projection_fields(node, graph):
        if isinstance(expected, (int, float)):
            agrees = bool(actual) and float(actual) == float(expected)
        else:
            agrees = actual == expected
        if not agrees:
            mismatches.append(f"{field}: {actual!s} vs {expected!s}")
    return mismatches


def accuracy_sample():
    items = records(BASELINE)
    shared = sorted(row["id"] for key, row in items.items() if key.startswith("rdf:") and f"csv:{row['id']}" in items)
    # One checked-in corpus excerpt from each of nine additional source documents.
    chunks_by_doc = {}
    for chunk in jsonl(BASELINE / "corpus.jsonl"):
        chunks_by_doc.setdefault(chunk["doc_id"], chunk["id"])
    docs = random.Random(SEED).sample(sorted(chunks_by_doc), 9)
    return [("graph", ident, f"data/kb.ttl#{ident}") for ident in shared] + [
        ("corpus", chunks_by_doc[doc], f"data/kb/{doc}.md") for doc in docs
    ]


def review(snapshot, sample):
    graph = Graph().parse(snapshot / "kb.ttl")
    nodes = {row["id"]: row for row in read_csv(snapshot / "nodes.csv")}
    chunks = {row["id"]: row for row in jsonl(snapshot / "corpus.jsonl")}
    rows = []
    for kind, ident, evidence in sample:
        if kind == "graph":
            failures = compare_projection(nodes[ident], graph)
        else:
            excerpt = " ".join(chunks[ident]["text"].split())
            source = " ".join(clean_text(Path(evidence).read_text(encoding="utf-8")).split())
            failures = [] if excerpt in source else ["Excerpt does not match normalized local source"]
        rows.append({
            "kind": kind, "id": ident, "evidence": evidence, "matches": int(not failures),
            "findings": "; ".join(failures), "human_review": "pending",
        })
    return rows


def ratio(count, total, threshold):
    return {"value": count / total, "numerator": count, "denominator": total, "target": f">={threshold}"}


def profile(snapshot, as_of, review_rows):
    nodes = read_csv(snapshot / "nodes.csv")
    edges = read_csv(snapshot / "relationships.csv")
    chunks = jsonl(snapshot / "corpus.jsonl")
    failures = inspect(snapshot)
    required = ("id", "doc_id", "title", "section", "type", "date", "sensitivity", "source_url", "text")
    versions = {name: hashlib.sha256((snapshot / name).read_bytes()).hexdigest() for name in FILES}
    entity_records = records(snapshot)
    unique, total = len({row["id"] for row in entity_records.values()}), len(entity_records)
    if snapshot == CLEANED:
        total = len(jsonl(snapshot / "entity_provenance.jsonl"))
    addressable = {
        row["id"] for row in chunks
        if row["sensitivity"] in {"public", "internal", "restricted"} and row["text"].strip()
    }
    return {
        "snapshot": str(snapshot), "sha256": versions,
        "metrics": {
            "completeness": ratio(sum(all(row.get(key) for key in required) for row in chunks), len(chunks), 0.99),
            "consistency": {"value": len(failures["OWL-DISJOINT"]), "target": "<=0"},
            "accuracy_source_fidelity": ratio(sum(row["matches"] for row in review_rows), len(review_rows), 0.95),
            "freshness_1095_days": ratio(sum(0 <= (as_of - date.fromisoformat(row["date"])).days <= 1095
                                             for row in chunks), len(chunks), 0.90),
            "entity_uniqueness": ratio(unique, total, 1.0),
            "origin_metadata": ratio(sum(bool(row["source_url"].strip()) for row in chunks)
                                     + sum(bool(row["source"].strip()) for row in edges),
                                     len(chunks) + len(edges), 1.0),
            "validation_violations": {"value": sum(map(len, failures.values())), "target": "<=0"},
            "accessibility_by_id": ratio(len(addressable), len(chunks), 1.0),
            "edge_reference_integrity": ratio(len(edges) - len(failures["CSV-EDGE-ENDS"]), len(edges), 1.0),
        },
        "counts": {"nodes": len(nodes), "relationships": len(edges), "chunks": len(chunks)},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 11, 30))
    args = parser.parse_args()
    sample = accuracy_sample()
    results = {
        "baseline_git": BASE_REVISION, "as_of": args.as_of.isoformat(), "sample_seed": SEED,
        "benchmark_sha256": {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in BENCHMARK_INPUTS},
    }
    output = Path("docs/lab14/evidence/accuracy")
    output.mkdir(parents=True, exist_ok=True)
    for name, snapshot in (("before", BASELINE), ("after", CLEANED)):
        reviewed = review(snapshot, sample)
        write_csv(output / f"accuracy_{name}.csv", reviewed)
        results[name] = profile(snapshot, args.as_of, reviewed)
    Path("docs/lab14/metrics.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
