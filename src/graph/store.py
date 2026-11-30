"""
Graph data store managing Neo4j connection and local CSV fallback with safe resource handling.
"""

import csv
import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

try:
    from neo4j import GraphDatabase
    from neo4j.exceptions import DriverError, Neo4jError, ServiceUnavailable
    NEO4J_EXCEPTIONS = (
        DriverError,
        Neo4jError,
        ServiceUnavailable,
        OSError,
        ConnectionError,
        RuntimeError,
    )
except ImportError:
    GraphDatabase = None
    NEO4J_EXCEPTIONS = (OSError, ConnectionError, RuntimeError)


class GraphStore:
    """Manages graph data storage in Neo4j and fallback in-memory structures."""

    def __init__(
        self,
        uri: str | None = None,
        user: str | None = None,
        password: str | None = None,
        nodes_csv: Path = Path("data/nodes.csv"),
        rels_csv: Path = Path("data/relationships.csv"),
        use_neo4j: bool = True,
    ):
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = user or os.getenv("NEO4J_USER", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password123")
        self.nodes_csv = nodes_csv
        self.rels_csv = rels_csv

        self.nodes: dict[str, dict[str, Any]] = {}
        self.adj: dict[str, list[dict[str, Any]]] = {}
        self._load_csv_cache()

        self.driver = None
        if GraphDatabase and use_neo4j:
            try:
                drv = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
                with drv.session() as s:
                    s.run("RETURN 1").single()
                self.driver = drv
                logger.info("Connected to live Neo4j at %s", self.uri)
            except NEO4J_EXCEPTIONS as exc:
                logger.warning("Neo4j connection unavailable (%s). Using local CSV cache.", exc)
                self.driver = None

    def close(self) -> None:
        """Closes the Neo4j driver connection if active."""
        if self.driver is not None:
            try:
                self.driver.close()
            except NEO4J_EXCEPTIONS as exc:
                logger.warning("Error closing Neo4j driver: %s", exc)
            finally:
                self.driver = None

    def _load_csv_cache(self) -> None:
        """Loads nodes and relationships from CSV files into memory."""
        if self.nodes_csv.exists():
            try:
                with open(self.nodes_csv, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for r in reader:
                        nid = r.get("id")
                        if nid:
                            self.nodes[nid] = r
                            self.adj[nid] = []
            except (OSError, csv.Error) as exc:
                logger.error("Failed to read nodes CSV at %s: %s", self.nodes_csv, exc)

        if self.rels_csv.exists():
            try:
                with open(self.rels_csv, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for r in reader:
                        src = r.get("start_id") or r.get("source")
                        tgt = r.get("end_id") or r.get("target")
                        if src in self.adj:
                            self.adj[src].append(r)
                        if tgt in self.adj:
                            rev = dict(r)
                            rev["_reverse"] = True
                            self.adj[tgt].append(rev)
            except (OSError, csv.Error) as exc:
                logger.error("Failed to read relationships CSV at %s: %s", self.rels_csv, exc)

    def extract_subgraph_neo4j(
        self, entity_ids: list[str], max_hops: int, max_triples: int
    ) -> list[dict[str, Any]]:
        """Queries Neo4j for 1-2 hop subgraph around target entity IDs."""
        if not self.driver:
            return []

        triples: list[dict[str, Any]] = []
        cypher = """
        MATCH (s)-[r]->(t)
        WHERE s.id IN $entity_ids OR t.id IN $entity_ids
        RETURN s.id AS src_id, coalesce(s.name, s.id) AS src_name, labels(s)[0] AS src_label,
               type(r) AS rel_type, coalesce(r.id, type(r)) AS rel_id, properties(r) AS rel_props,
               t.id AS tgt_id, coalesce(t.name, t.id) AS tgt_name, labels(t)[0] AS tgt_label
        LIMIT $limit
        """
        try:
            with self.driver.session() as session:
                result = session.run(cypher, entity_ids=entity_ids, limit=max_triples)
                for rec in result:
                    triples.append(
                        {
                            "source_id": rec["src_id"],
                            "source_name": rec["src_name"],
                            "source_label": rec["src_label"],
                            "rel_type": rec["rel_type"],
                            "rel_id": rec["rel_id"],
                            "rel_props": rec["rel_props"],
                            "target_id": rec["tgt_id"],
                            "target_name": rec["tgt_name"],
                            "target_label": rec["tgt_label"],
                        }
                    )

            if max_hops >= 2 and len(triples) < max_triples:
                found_targets = list(
                    {t["target_id"] for t in triples if t["target_id"] not in entity_ids}
                )
                if found_targets:
                    remaining = max_triples - len(triples)
                    with self.driver.session() as session:
                        result = session.run(
                            cypher, entity_ids=found_targets[:5], limit=remaining
                        )
                        existing_keys = {
                            (t["source_id"], t["rel_type"], t["target_id"]) for t in triples
                        }
                        for rec in result:
                            k = (rec["src_id"], rec["rel_type"], rec["tgt_id"])
                            if k not in existing_keys:
                                triples.append(
                                    {
                                        "source_id": rec["src_id"],
                                        "source_name": rec["src_name"],
                                        "source_label": rec["src_label"],
                                        "rel_type": rec["rel_type"],
                                        "rel_id": rec["rel_id"],
                                        "rel_props": rec["rel_props"],
                                        "target_id": rec["tgt_id"],
                                        "target_name": rec["tgt_name"],
                                        "target_label": rec["tgt_label"],
                                    }
                                )
                                existing_keys.add(k)
        except NEO4J_EXCEPTIONS as exc:
            logger.warning("Neo4j query execution failed: %s. Falling back to local store.", exc)
            return []

        return triples[:max_triples]

    def extract_subgraph_local(
        self, entity_ids: list[str], max_hops: int, max_triples: int
    ) -> list[dict[str, Any]]:
        """Traverses in-memory graph to collect 1-2 hop triples."""
        triples: list[dict[str, Any]] = []
        seen = set()
        queue = [(eid, 1) for eid in entity_ids]
        visited_nodes = set(entity_ids)

        while queue and len(triples) < max_triples:
            curr_id, hop = queue.pop(0)
            edges = self.adj.get(curr_id, [])
            for e in edges:
                src_id = e.get("start_id") or e.get("source")
                tgt_id = e.get("end_id") or e.get("target")
                rel_type = e.get("type", "CONNECTED_TO")
                rel_id = e.get("id", f"{src_id}_{rel_type}_{tgt_id}")
                edge_key = (src_id, rel_type, tgt_id)
                if edge_key in seen:
                    continue
                seen.add(edge_key)

                src_node = self.nodes.get(src_id, {})
                tgt_node = self.nodes.get(tgt_id, {})

                triples.append(
                    {
                        "source_id": src_id,
                        "source_name": src_node.get("name", src_id),
                        "source_label": src_node.get("type", "Node"),
                        "rel_type": rel_type,
                        "rel_id": rel_id,
                        "rel_props": {
                            k: v
                            for k, v in e.items()
                            if k not in ("id", "target", "start_id", "end_id", "type", "_reverse")
                            and (k != "source" or "start_id" in e)
                        },
                        "target_id": tgt_id,
                        "target_name": tgt_node.get("name", tgt_id),
                        "target_label": tgt_node.get("type", "Node"),
                    }
                )

                if hop < max_hops:
                    next_node = tgt_id if e.get("_reverse") is None else src_id
                    if next_node not in visited_nodes:
                        visited_nodes.add(next_node)
                        queue.append((next_node, hop + 1))

                if len(triples) >= max_triples:
                    break

        return triples[:max_triples]
