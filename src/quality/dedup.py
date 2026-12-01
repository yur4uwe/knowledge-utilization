"""Resolve RDF/LPG entity records; keep source records with the canonical entity."""

import argparse
import csv
import json
import random
import re
import unicodedata
from collections import Counter
from itertools import combinations
from pathlib import Path

from rapidfuzz import fuzz
from rdflib import OWL, RDF, RDFS, Graph, Namespace


SEED = 14
ENERGY = Namespace("http://www.semanticweb.org/ontologies/2026/energy-system#")
GOLD = Path("data/lab14/pairs_gold.csv")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def normalize(name):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", name).casefold()))


def records(snapshot):
    graph = Graph().parse(snapshot / "kb.ttl")
    result = {}
    for subject in graph.subjects(RDF.type, OWL.NamedIndividual):
        ident = str(subject).rsplit("#", 1)[1]
        result[f"rdf:{ident}"] = {
            "id": ident,
            "source": "kb.ttl",
            "name": str(graph.value(subject, RDFS.label)),
            "voltageKV": float(graph.value(subject, ENERGY.hasVoltageLevelKV, default=0)),
            "iri": str(subject),
            "assertions": sorted((str(predicate), value.n3()) for predicate, value in graph.predicate_objects(subject)),
        }
    for node in read_csv(snapshot / "nodes.csv"):
        result[f"csv:{node['id']}"] = {"source": "nodes.csv", **node}
    return result


def make_gold(items):
    """Use shared projection IDs as positives and distinct registered assets as negatives."""
    rng = random.Random(SEED)
    positives = sorted(key[4:] for key in items if key.startswith("rdf:") and f"csv:{key[4:]}" in items)
    rng.shuffle(positives)
    assignments = {ident: index % 2 for index, ident in enumerate(positives)}
    for ident in sorted({row["id"] for row in items.values()} - assignments.keys()):
        assignments[ident] = rng.randrange(2)
    gold = []
    for index, split in enumerate(("dev", "test")):
        aligned = [ident for ident in positives if assignments[ident] == index]
        rows = [
            (f"rdf:{ident}", f"csv:{ident}", 1, "Same named individual in the documented RDF projection")
            for ident in aligned
        ]
        # Include hard negatives within a type (often at the same voltage), avoiding
        # process/device rows for which distinct graph IDs alone are weak evidence.
        candidates = [
            (left, right) for left, right in combinations(sorted(items), 2)
            if left.startswith("csv:") and right.startswith("csv:")
            and assignments[items[left]["id"]] == assignments[items[right]["id"]] == index
            and items[left]["type"] == items[right]["type"]
            and items[left]["label"] in {"Substation", "GeneratingUnit", "TransmissionLine", "EnergyStorage"}
            and normalize(items[left]["name"]) != normalize(items[right]["name"])
        ]
        ranked = sorted(candidates, key=lambda pair: fuzz.ratio(
            normalize(items[pair[0]]["name"]), normalize(items[pair[1]]["name"])
        ), reverse=True)
        rows.extend(
            (left, right, 0, "Distinct registered assets; compare the named site, unit, phase or endpoints")
            for left, right in ranked[:50 - len(rows)]
        )
        if len(rows) != 50:
            raise ValueError(f"Insufficient evidence-supported pairs for {split}")
        gold.extend(
            {"split": split, "left": left, "right": right, "duplicate": label, "evidence": note}
            for left, right, label, note in rows
        )
    return gold


def score(left, right, names, vectors, items):
    a, b = items[left], items[right]
    # Drop very short tokens; block on a shared descriptor or shared nonzero voltage.
    common = set(names[left].split()) & set(names[right].split())
    voltage_match = float(a["voltageKV"]) == float(b["voltageKV"]) > 0
    if not voltage_match and not any(len(token) >= 4 for token in common):
        return None
    string = fuzz.ratio(names[left], names[right]) / 100
    cosine = float(vectors[left] @ vectors[right])
    same_id = a["id"] == b["id"]
    return 0.40 * string + 0.30 * cosine + 0.25 * same_id + 0.05 * voltage_match


def evaluate(scored, threshold):
    counts = Counter()
    for row, score_value in scored:
        prediction = score_value is not None and score_value >= threshold
        counts[int(row["duplicate"]), prediction] += 1
    tp, fp, fn = counts[1, True], counts[0, True], counts[1, False]
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": counts[0, False],
        "precision": tp / (tp + fp) if tp + fp else 0,
        "recall": tp / (tp + fn) if tp + fn else 0,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
        "blocked_out": sum(value is None for _, value in scored),
    }


def merge(items):
    entities = {}
    for key, record in items.items():
        entity = entities.setdefault(record["id"], {"id": record["id"], "sources": {}})
        entity["sources"][key] = record
    return entities


def unmerge(entities):
    return {key: record for entity in entities.values() for key, record in entity["sources"].items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--make-gold", action="store_true")
    args = parser.parse_args()
    items = records(Path("data"))
    if args.make_gold:
        write_csv(GOLD, make_gold(items))
    from sentence_transformers import SentenceTransformer

    names = {key: normalize(record["name"]) for key, record in items.items()}
    model = SentenceTransformer("intfloat/multilingual-e5-small")
    vectors = dict(zip(names, model.encode(
        [f"query: {name}" for name in names.values()], normalize_embeddings=True,
    )))
    rows = read_csv(GOLD)
    scored = {
        split: [(row, score(row["left"], row["right"], names, vectors, items))
                for row in rows if row["split"] == split]
        for split in ("dev", "test")
    }
    candidates = sorted({value for _, value in scored["dev"] if value is not None})
    threshold = max(candidates, key=lambda value: (evaluate(scored["dev"], value)["f1"], value))
    proposals = []
    blocked = 0
    for left, right in combinations(sorted(items), 2):
        value = score(left, right, names, vectors, items)
        if value is None:
            blocked += 1
        elif value >= threshold:
            proposals.append({
                "left": left, "right": right, "score": value,
                "projection_identity_verified": items[left]["id"] == items[right]["id"],
            })
    entities = merge(items)
    assert unmerge(entities) == items
    results = {
        "seed": SEED, "threshold": threshold,
        **{split: evaluate(pairs, threshold) for split, pairs in scored.items()},
        "source_records": len(items), "canonical_entities": len(entities),
        "unmerge_round_trip": True,
        "all_pair_blocking_rejections": blocked, "proposed_matches": proposals,
    }
    output = Path("docs/lab14/evidence/dedup/dedup_results.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
