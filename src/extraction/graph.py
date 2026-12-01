"""Load grounded extraction results into RDF and find document-level patterns."""

import argparse
import hashlib
import json
from collections import defaultdict
from itertools import permutations
from pathlib import Path

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, RDFS
from scipy.stats import fisher_exact

from src.extraction.corpus import read_jsonl
from src.extraction.schema import RELATIONS, claim_key, corpus_documents


LAB = Namespace("https://example.org/energy-hub/lab13/")
PROOF = """
PREFIX lab: <https://example.org/energy-hub/lab13/>
SELECT (COUNT(?s) AS ?statements) (COUNT(DISTINCT ?src) AS ?sources)
WHERE {
  ?s a lab:Extraction ; lab:source ?src ; lab:evidence ?evidence ;
     lab:offset ?offset ; lab:endOffset ?end ;
     lab:model ?model ; lab:confidence ?confidence .
}
"""


def key_for(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:24]


def build(rows, reference=None):
    graph = Graph()
    graph.bind("lab", LAB)
    for row in rows:
        mentions = []
        for role in ("subject", "object"):
            value = row[role]
            entity = LAB["entity/" + key_for(value["type"], value["canonical"])]
            mentions.append(entity)
            graph.add((entity, RDF.type, LAB["type/" + value["type"]]))
            graph.add((entity, RDFS.label, Literal(value["canonical"], lang="en")))
            graph.add((entity, LAB.surfaceForm, Literal(value["text"], lang="en")))
        subject, obj = mentions
        statement = LAB["claim/" + key_for(*claim_key(row), row["method"])]
        graph.add((statement, RDF.type, RDF.Statement))
        graph.add((statement, RDF.type, LAB.Extraction))
        graph.add((statement, RDF.subject, subject))
        graph.add((statement, RDF.predicate, LAB["relation/" + row["relation"]]))
        graph.add((statement, RDF.object, obj))
        for field, predicate in {
            "source": "source", "source_sha256": "snapshotHash", "doc_id": "document",
            "evidence": "evidence", "evidence_start": "offset", "evidence_end": "endOffset",
            "model": "model", "confidence": "confidence", "prompt_version": "promptVersion",
            "method": "method",
        }.items():
            graph.add((statement, LAB[predicate], Literal(row[field])))
        graph.add((statement, LAB.reviewStatus, Literal("pending human review")))
        if reference is not None:
            graph.add((statement, LAB.referenceMatch, Literal(claim_key(row, strict=False) in reference)))
    return graph


def table(baskets, antecedent, consequent):
    n = len(baskets)
    a = sum(antecedent in basket for basket in baskets)
    b = sum(consequent in basket for basket in baskets)
    ab = sum({antecedent, consequent} <= basket for basket in baskets)
    return {
        "n": n, "a": a, "b": b, "ab": ab,
        "support": ab / n,
        "confidence": ab / a if a else None,
        "lift": ab * n / (a * b) if a and b else None,
    }


def patterns(documents, rows):
    predicates = defaultdict(set)
    for row in rows:
        predicates[row["doc_id"]].add(row["relation"])
    partitions = {
        split: [predicates[key] for key, doc in documents.items() if doc["split"] == split]
        for split in ("dev", "test")
    }
    baskets = partitions["dev"] + partitions["test"]
    pairs = list(permutations(RELATIONS, 2))
    rules = []
    for antecedent, consequent in pairs:
        stats = table(baskets, antecedent, consequent)
        if stats["ab"] < 2:
            continue
        n, a, b, ab = (stats[key] for key in ("n", "a", "b", "ab"))
        p = fisher_exact([[ab, a - ab], [b - ab, n - a - b + ab]],
                         alternative="greater").pvalue
        rules.append({
            "if": antecedent, "then": consequent, **stats, "p": p,
            "adjusted_p": min(1, p * (len(pairs) // 2)),
            **{split: table(part, antecedent, consequent) for split, part in partitions.items()},
        })
    rules.sort(key=lambda row: (-row["lift"], -row["support"], row["if"], row["then"]))
    return rules


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="data/lab13/corpus.jsonl")
    parser.add_argument("--gold", default="data/lab13/gold.jsonl")
    parser.add_argument("--output", default="data/lab13/graph_load.ttl")
    parser.add_argument("--patterns", default="docs/lab13/lab13_patterns_results.json")
    args = parser.parse_args()
    documents = corpus_documents(args.corpus)
    reference = {claim_key(row, strict=False) for row in read_jsonl(args.gold)}
    rows = [
        row
        for method in ("rules", "llm")
        for split in ("dev", "test")
        for row in read_jsonl(f"data/lab13/predictions/{method}_{split}.jsonl")
    ]
    graph = build(rows, reference)
    graph.serialize(destination=args.output, format="turtle")
    loaded = Graph().parse(args.output, format="turtle")
    statements, sources = next(iter(loaded.query(PROOF)))
    if int(statements) != len(rows):
        raise ValueError("RDF provenance proof did not find every serialized assertion")
    entities = set(loaded.objects(None, RDF.subject)) | set(loaded.objects(None, RDF.object))
    rules = patterns(documents, rows)
    examples, pairs = [], set()
    for rule in rules:
        pair = frozenset((rule["if"], rule["then"]))
        if pair not in pairs:
            examples.append(rule)
            pairs.add(pair)
        if len(examples) == 3:
            break
    results = {
        "statements": int(statements), "sources": int(sources), "entities": len(entities),
        "triples": len(loaded), "proof_query": PROOF.strip(), "rules": rules, "examples": examples,
    }
    Path(args.patterns).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print(f"Loaded {len(loaded)} RDF triples; {statements} statements, "
          f"{sources} sources, {len(entities)} normalized entities")


if __name__ == "__main__":
    main()
