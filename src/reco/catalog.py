"""Load the frozen Lab 16 document catalog and its topical graph projection."""

import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import yaml

from src.quality.model import jsonl


DATA = Path("data/lab16")
HUB = Path("data/lab14/cleaned")
EVIDENCE = Path("docs/lab16/evidence")
AS_OF = date(2026, 12, 1)
FRESHNESS_DAYS = 1461
ACCESS = {
    "public": {"public"},
    "operator": {"public", "internal"},
    "admin": {"public", "internal", "restricted"},
}


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    date: date
    available: date
    sensitivity: str
    verified: bool
    concepts: tuple[str, ...]
    passages: tuple[str, ...]


class Catalog:
    def __init__(self):
        manifest_bytes = (DATA / "catalog.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        self.snapshot = hashlib.sha256(manifest_bytes + (HUB / "nodes.csv").read_bytes()
                                       + (HUB / "relationships.csv").read_bytes()).hexdigest()
        self.topics = manifest["topics"]
        self.concepts = manifest["concepts"]
        with (HUB / "nodes.csv").open(encoding="utf-8") as stream:
            hub_ids = {row["id"] for row in csv.DictReader(stream)}
        if any(anchor is not None and anchor not in hub_ids for _, anchor in self.concepts.values()):
            raise ValueError("Catalog links to an unknown Hub node")
        if any(concept not in self.concepts for ids in self.topics.values() for concept in ids):
            raise ValueError("Topic links to an unknown concept")

        chunks = defaultdict(list)
        for row in jsonl(Path(manifest["snapshot"])):
            chunks[row["doc_id"]].append(row)
        if chunks.keys() != manifest["documents"].keys():
            raise ValueError("Document manifest and corpus differ")

        self.documents = {}
        for doc_id, (status, concepts) in manifest["documents"].items():
            rows = chunks[doc_id]
            source_path = Path("data/kb") / f"{doc_id}.md"
            source = yaml.safe_load(source_path.read_text().split("---", 2)[1])
            row = rows[0]
            keys = ("title", "date", "source_url", "sensitivity")
            matches_source = all(
                chunk[key] == source[key] for chunk in rows for key in keys
            )
            if status not in {"verified", "pending"} or not concepts or set(concepts) - self.concepts.keys():
                raise ValueError(f"Invalid review entry for {doc_id}")
            if status == "verified" and not matches_source:
                raise ValueError(f"Metadata differs from local source: {doc_id}")
            published = date.fromisoformat(row["date"])
            available = date.fromisoformat(manifest["available_from"].get(doc_id, row["date"]))
            self.documents[doc_id] = Document(
                doc_id, row["title"], row["source_url"], published, available,
                row["sensitivity"], status == "verified",
                tuple(concepts), tuple(f'{chunk["title"]}. {chunk["section"]}. {chunk["text"]}' for chunk in rows),
            )

    def eligible(self, role, as_of):
        minimum = as_of - timedelta(days=FRESHNESS_DAYS)
        return {
            doc_id: doc for doc_id, doc in self.documents.items()
            if doc.verified and doc.sensitivity in ACCESS[role]
            and minimum <= doc.date <= as_of and doc.available <= as_of
        }

    def paths(self, topics, eligible, driver=None):
        """Return topic → concept ← document paths, restricted to eligible endpoints."""
        if not topics or not eligible:
            return []
        if driver is not None:
            records, _, _ = driver.execute_query(
                """
                MATCH (t:RecoTopic)-[:FOCUSES_ON]->(c:RecoConcept)<-[:ABOUT]-(d:RecoDocument)
                WHERE t.snapshot = $snapshot AND c.snapshot = $snapshot AND d.snapshot = $snapshot
                  AND t.id IN $topics AND d.id IN $eligible
                RETURN t.id AS topic, c.id AS concept, d.id AS document
                ORDER BY topic, concept, document
                """,
                snapshot=self.snapshot, topics=sorted(topics), eligible=sorted(eligible), routing_="r",
            )
            return [tuple(record.values()) for record in records]
        return [
            (topic, concept, doc_id)
            for topic in sorted(topics)
            for concept in sorted(self.topics[topic])
            for doc_id, doc in sorted(eligible.items())
            if concept in doc.concepts
        ]
