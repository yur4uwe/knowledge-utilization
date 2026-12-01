"""Idempotently materialize the frozen Hub graph and recommendation projection in Neo4j."""

import csv

from src.reco.catalog import HUB


def import_snapshot(driver, catalog):
    with (HUB / "nodes.csv").open(encoding="utf-8") as stream:
        nodes = list(csv.DictReader(stream))
    with (HUB / "relationships.csv").open(encoding="utf-8") as stream:
        edges = list(csv.DictReader(stream))
    concepts = [
        {"id": concept, "name": name, "anchor": anchor}
        for concept, (name, anchor) in catalog.concepts.items()
    ]
    topics = [{"id": topic, "concepts": ids} for topic, ids in catalog.topics.items()]
    documents = [{"id": doc.id, "concepts": list(doc.concepts)} for doc in catalog.documents.values()]

    statements = (
        ("""
        UNWIND $rows AS row
        MERGE (n:RecoHubEntity {snapshot: $snapshot, id: row.id})
        SET n += row
        """, nodes),
        ("""
        UNWIND $rows AS row
        MATCH (a:RecoHubEntity {snapshot: $snapshot, id: row.start_id})
        MATCH (b:RecoHubEntity {snapshot: $snapshot, id: row.end_id})
        MERGE (a)-[r:HUB_EDGE {kind: row.type}]->(b)
        SET r.source = row.source, r.confidence = toFloat(row.confidence), r.validFrom = row.validFrom
        """, edges),
        ("""
        UNWIND $rows AS row
        MERGE (c:RecoConcept {snapshot: $snapshot, id: row.id})
        SET c.name = row.name
        WITH c, row
        MATCH (n:RecoHubEntity {snapshot: $snapshot, id: row.anchor})
        MERGE (c)-[:ILLUSTRATED_BY]->(n)
        """, concepts),
        ("""
        UNWIND $rows AS row
        MERGE (t:RecoTopic {snapshot: $snapshot, id: row.id})
        WITH t, row
        UNWIND row.concepts AS concept
        MATCH (c:RecoConcept {snapshot: $snapshot, id: concept})
        MERGE (t)-[:FOCUSES_ON]->(c)
        """, topics),
        ("""
        UNWIND $rows AS row
        MERGE (d:RecoDocument {snapshot: $snapshot, id: row.id})
        WITH d, row
        UNWIND row.concepts AS concept
        MATCH (c:RecoConcept {snapshot: $snapshot, id: concept})
        MERGE (d)-[:ABOUT]->(c)
        """, documents),
    )
    for label in ("RecoHubEntity", "RecoConcept", "RecoTopic", "RecoDocument"):
        driver.execute_query(
            f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE (n.snapshot, n.id) IS UNIQUE",
        )

    def load(tx):
        for statement, rows in statements:
            tx.run(statement, rows=rows, snapshot=catalog.snapshot).consume()

    with driver.session() as session:
        session.execute_write(load)
    return len(nodes), len(edges)
