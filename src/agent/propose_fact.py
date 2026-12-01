"""Local reviewer CLI for provenance-bearing additions to a staging graph."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import PROV, RDF

from src.quality.model import jsonl
from src.extraction.graph import LAB as EXTRACTION
from src.extraction.graph import key_for

LAB = Namespace("https://example.org/energy-hub/lab15/")
RISK = {"annotation": "low", "shared": "medium", "operational": "high"}
DEMO = (
    ("coal", "annotation"),
    ("natural gas", "shared"),
    ("wind energy", "operational"),
)


def grounded_fact(subject):
    rows = [
        row
        for row in jsonl(Path("data/lab13/gold.jsonl"))
        if row["subject"]["canonical"] == subject
        and row["doc_id"] == "eia_electricity"
        and row["relation"] == "converts"
        and row["object"]["canonical"] == "electrical power"
    ]
    if len(rows) != 1:
        raise ValueError("The frozen reference must contain one matching fact")
    row = rows[0]
    doc = next(
        doc
        for doc in jsonl(Path("data/lab13/corpus.jsonl"))
        if doc["doc_id"] == row["doc_id"]
    )
    start, end = row["evidence_start"], row["evidence_end"]
    digest = hashlib.sha256(doc["text"].encode()).hexdigest()
    if (
        not 0 <= start < end <= len(doc["text"])
        or row["evidence"] != doc["text"][start:end]
        or row["source"] != doc["source"]
        or row["source_sha256"] != digest
        or doc["sha256"] != digest
    ):
        raise ValueError("Frozen source, offsets or hash do not match")
    return row


def propose_fact(db, subject, scope):
    row = grounded_fact(subject)
    ident = key_for(
        subject,
        row["relation"],
        row["object"]["canonical"],
        row["source_sha256"],
        scope,
    )
    statement = LAB[f"proposal/{ident}"]
    graph = Graph()
    graph.add((statement, RDF.type, RDF.Statement))
    for role, predicate in (("subject", RDF.subject), ("object", RDF.object)):
        term = row[role]
        graph.add(
            (
                statement,
                predicate,
                EXTRACTION["entity/" + key_for(term["type"], term["canonical"])],
            )
        )
    graph.add((statement, RDF.predicate, EXTRACTION["relation/" + row["relation"]]))
    graph.add((statement, PROV.wasDerivedFrom, URIRef(row["source"])))
    for predicate, value in (
        (LAB.evidence, row["evidence"]),
        (LAB.snapshotHash, row["source_sha256"]),
        (LAB.start, row["evidence_start"]),
        (LAB.end, row["evidence_end"]),
    ):
        graph.add((statement, predicate, Literal(value)))
    valid, _, report = validate(graph, shacl_graph="src/agent/proposal_shapes.ttl")
    if not valid:
        raise ValueError(report)
    risk = RISK[scope]
    prep = datetime.now(UTC).isoformat()
    auto = risk == "low"
    with db:
        db.execute(
            """INSERT OR IGNORE INTO proposals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ident,
                subject,
                scope,
                risk,
                row["source"],
                row["evidence"],
                graph.serialize(format="nt"),
                prep,
                "approved" if auto else "pending",
                prep if auto else None,
                "policy" if auto else None,
                "Grounded staging annotation" if auto else None,
            ),
        )
    return ident


def decide(db, ident, decision, reviewer, reason):
    if not reviewer.strip() or not reason.strip():
        raise ValueError("Reviewer and reason are required")
    with db:
        changed = db.execute(
            """UPDATE proposals SET status=?, decided=?, reviewer=?, reason=?
               WHERE id=? AND status='pending'""",
            (decision, datetime.now(UTC).isoformat(), reviewer, reason, ident),
        ).rowcount
        if changed != 1:
            raise ValueError("Only an existing pending proposal can be decided")


def export(db):
    audit = []
    graph = Graph()
    for row in db.execute("SELECT * FROM proposals ORDER BY proposed, id"):
        item = dict(row)
        if item["status"] == "approved":
            graph.parse(data=item["rdf"], format="nt")
        del item["rdf"]
        item["review_seconds"] = (
            (
                datetime.fromisoformat(item["decided"])
                - datetime.fromisoformat(item["proposed"])
            ).total_seconds()
            if item["decided"]
            else None
        )
        audit.append(item)
    return {
        "audit": audit,
        "accepted_rdf": sorted(graph.serialize(format="nt").strip().splitlines()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("local/lab15_proposals.sqlite"))
    actions = parser.add_subparsers(dest="command", required=True)
    actions.add_parser("demo")
    actions.add_parser("export")
    propose = actions.add_parser("propose")
    propose.add_argument("subject")
    propose.add_argument("scope", choices=RISK)
    review = actions.add_parser("decide")
    review.add_argument("id")
    review.add_argument("status", choices=["approved", "rejected"])
    review.add_argument("--reviewer", required=True)
    review.add_argument("--reason", required=True)
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS proposals (
            id TEXT PRIMARY KEY, subject TEXT NOT NULL, scope TEXT NOT NULL, risk TEXT NOT NULL,
            source TEXT NOT NULL, evidence TEXT NOT NULL, rdf TEXT NOT NULL, proposed TEXT NOT NULL,
            status TEXT NOT NULL, decided TEXT, reviewer TEXT, reason TEXT
        )""")
        if args.command == "demo":
            for subject, scope in DEMO:
                propose_fact(db, subject, scope)
        elif args.command == "propose":
            propose_fact(db, args.subject, args.scope)
        elif args.command == "decide":
            decide(db, args.id, args.status, args.reviewer, args.reason)
        print(json.dumps(export(db), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
