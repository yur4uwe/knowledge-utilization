"""Run the Lab 14 quality gate and write machine-readable evidence by rule."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import OWL, RDF, SH, Graph
from rdflib.collection import Collection

from src.quality.dedup import ENERGY, read_csv
from src.quality.model import jsonl


SPARQL = {
    "SPARQL-ID-UNIQUE": """
        SELECT ?id WHERE { ?s e:hasAssetIdentifier ?id }
        GROUP BY ?id HAVING (COUNT(DISTINCT ?s) > 1)
    """,
    "SPARQL-LINE-SELF": """
        SELECT ?s WHERE { ?s e:connectedTo ?s }
    """,
    "SPARQL-ASSET-REF": """
        SELECT ?s ?o WHERE {
          ?s a owl:NamedIndividual; e:suppliesPowerTo ?o .
          FILTER NOT EXISTS { ?o a owl:NamedIndividual }
        }
    """,
}


def disjoint_conflicts(graph, nodes):
    """Reason over explicit RDF plus the graph import's physical-device interpretation."""
    for node in nodes:
        subject = ENERGY[node["id"]]
        if node["label"] == "ProtectionDevice" and (subject, RDF.type, OWL.NamedIndividual) in graph:
            graph.add((subject, RDF.type, ENERGY.GridAsset))
    DeductiveClosure(OWLRL_Semantics).expand(graph)
    conflicts = set()
    for axiom in graph.subjects(RDF.type, OWL.AllDisjointClasses):
        classes = set(Collection(graph, graph.value(axiom, OWL.members)))
        for subject in graph.subjects(RDF.type, OWL.NamedIndividual):
            types = classes.intersection(graph.objects(subject, RDF.type))
            if len(types) > 1:
                conflicts.add(f"{subject}: {', '.join(sorted(map(str, types)))}")
    return sorted(conflicts)


def inspect(snapshot):
    graph = Graph().parse(snapshot / "kb.ttl")
    nodes = read_csv(snapshot / "nodes.csv")
    edges = read_csv(snapshot / "relationships.csv")
    chunks = jsonl(snapshot / "corpus.jsonl")
    failures = {rule: [] for rule in ("LABEL", "IDENTIFIER", "TRIP", "POWER", "LAB08-SHACL")}
    for path in ("infra/shapes/shapes.ttl", "infra/shapes/lab14.ttl"):
        _, report, _ = validate(graph, shacl_graph=path, inference="rdfs")
        for violation in report.subjects(RDF.type, SH.ValidationResult):
            rule = "LAB08-SHACL" if path == "infra/shapes/shapes.ttl" else str(
                report.value(violation, SH.sourceShape)
            ).rsplit(":", 1)[-1]
            failures[rule].append(
                f"{report.value(violation, SH.focusNode)}: {report.value(violation, SH.resultPath)}"
            )
    for rule, query in SPARQL.items():
        failures[rule] = [list(map(str, row)) for row in graph.query(
            query, initNs={"e": ENERGY, "owl": OWL},
        )]
    validator = Draft202012Validator(
        json.loads(Path("infra/schemas/lab14-chunk.json").read_text()), format_checker=FormatChecker(),
    )
    failures["JSON-SCHEMA"] = [
        f"{chunk.get('id')}: {error.message}" for chunk in chunks for error in validator.iter_errors(chunk)
    ]
    failures["CSV-NODE-ID"] = [key for key, count in Counter(row["id"] for row in nodes).items() if count > 1]
    failures["JSONL-CHUNK-ID"] = [key for key, count in Counter(row["id"] for row in chunks).items() if count > 1]
    node_ids = {row["id"] for row in nodes}
    failures["CSV-EDGE-ENDS"] = [
        [row["start_id"], row["end_id"]]
        for row in edges if not {row["start_id"], row["end_id"]} <= node_ids
    ]
    failures["CSV-EDGE-SOURCE"] = [
        [row["start_id"], row["end_id"]] for row in edges if not row["source"].strip()
    ]
    failures["CSV-PLACEHOLDER-DATE"] = [
        [row["start_id"], row["type"], row["end_id"]]
        for row in edges if row["validFrom"] == "2026-01-01T00:00:00Z"
    ]
    failures["CSV-DGA-UNIT"] = [
        row["id"] for row in nodes
        if row["label"] in {"ProtectionDevice", "SystemProcess"} and float(row["dgaH2Ppm"])
    ]
    failures["OWL-DISJOINT"] = disjoint_conflicts(graph, nodes)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = {
        "date": datetime.now(UTC).isoformat(), "snapshot": str(args.snapshot),
        "rules": inspect(args.snapshot),
    }
    output = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print("\n".join(f"{rule}: {len(rows)}" for rule, rows in result["rules"].items()))
    raise SystemExit(int(any(result["rules"].values())))


if __name__ == "__main__":
    main()
