"""
Graph Context Extractor for Lab 11.
Implements:
1. Entity linking from query text to Knowledge Graph entities (name/alias matching).
2. 1-2 hop subgraph extraction with limit constraints.
3. Linearized graph formatting with explicit IDs for RAG prompt injection.
"""

import csv
import json
import os
import re
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

load_dotenv()

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None


class GraphContextExtractor:
    def __init__(
        self,
        uri: str | None = None,
        user: str | None = None,
        password: str | None = None,
        nodes_csv: Path = Path("data/nodes.csv"),
        rels_csv: Path = Path("data/relationships.csv"),
    ):
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = user or os.getenv("NEO4J_USER", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "password123")
        self.driver = None
        self.nodes_csv = nodes_csv
        self.rels_csv = rels_csv

        # In-memory graph structures (for fallback & fast entity alias matching)
        self.nodes: dict[str, dict[str, Any]] = {}
        self.adj: dict[str, list[dict[str, Any]]] = {}
        self._load_csv_cache()

        # Connect to live Neo4j if available
        if GraphDatabase:
            try:
                drv = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
                with drv.session() as s:
                    s.run("RETURN 1").single()
                self.driver = drv
            except Exception as e:
                self.driver = None

    def _load_csv_cache(self):
        if self.nodes_csv.exists():
            with open(self.nodes_csv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    nid = r.get("id")
                    if nid:
                        self.nodes[nid] = r
                        self.adj[nid] = []

        if self.rels_csv.exists():
            with open(self.rels_csv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    src = r.get("source")
                    tgt = r.get("target")
                    if src in self.adj:
                        self.adj[src].append(r)
                    if tgt in self.adj:
                        # bidirectional traversal convenience
                        rev = dict(r)
                        rev["_reverse"] = True
                        self.adj[tgt].append(rev)

    def link_entities(self, query: str, top_k: int = 3) -> list[str]:
        """
        Links query tokens to knowledge graph node IDs using fuzzy/substring alias matching.
        """
        q_lower = query.lower()
        matched = []

        for nid, node in self.nodes.items():
            name = (node.get("name") or "").lower()
            score = 0
            if nid.lower() in q_lower:
                score += 10
            if name and name in q_lower:
                score += 8
            else:
                # check significant tokens (>= 4 chars)
                name_tokens = [t for t in re.findall(r"\w+", name) if len(t) >= 4]
                overlap = sum(1 for t in name_tokens if t in q_lower)
                if overlap > 0:
                    score += overlap * 2

            if score > 0:
                matched.append((nid, score))

        matched.sort(key=lambda x: x[1], reverse=True)
        return [nid for nid, _ in matched[:top_k]]

    def extract_subgraph(
        self,
        entity_ids: list[str],
        max_hops: int = 2,
        max_triples: int = 15,
    ) -> list[dict[str, Any]]:
        """
        Extracts 1-2 hop subgraph around linked entities.
        Uses live Neo4j Cypher query if connected; falls back to in-memory graph.
        """
        if not entity_ids:
            return []

        if self.driver:
            try:
                return self._extract_subgraph_neo4j(entity_ids, max_hops, max_triples)
            except Exception:
                pass

        return self._extract_subgraph_local(entity_ids, max_hops, max_triples)

    def _extract_subgraph_neo4j(
        self, entity_ids: list[str], max_hops: int, max_triples: int
    ) -> list[dict[str, Any]]:
        triples = []
        cypher = f"""
        MATCH (s)-[r]->(t)
        WHERE s.id IN $entity_ids OR t.id IN $entity_ids
        RETURN s.id AS src_id, coalesce(s.name, s.id) AS src_name, labels(s)[0] AS src_label,
               type(r) AS rel_type, coalesce(r.id, type(r)) AS rel_id, properties(r) AS rel_props,
               t.id AS tgt_id, coalesce(t.name, t.id) AS tgt_name, labels(t)[0] AS tgt_label
        LIMIT $limit
        """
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

        # 2nd hop if requested and under limit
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
        return triples[:max_triples]

    def _extract_subgraph_local(
        self, entity_ids: list[str], max_hops: int, max_triples: int
    ) -> list[dict[str, Any]]:
        triples = []
        seen = set()
        queue = [(eid, 1) for eid in entity_ids]
        visited_nodes = set(entity_ids)

        while queue and len(triples) < max_triples:
            curr_id, hop = queue.pop(0)
            edges = self.adj.get(curr_id, [])
            for e in edges:
                src_id = e.get("source")
                tgt_id = e.get("target")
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
                            if k
                            not in (
                                "id",
                                "source",
                                "target",
                                "type",
                                "_reverse",
                            )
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

    def linearize_subgraph(self, triples: list[dict[str, Any]]) -> str:
        """
        Formats triples into clean, readable text with IDs for citation by LLM.
        """
        if not triples:
            return ""

        lines = ["Підграф зв'язків та топології онтології знань:"]
        seen_nodes = {}
        for t in triples:
            seen_nodes[t["source_id"]] = (t["source_name"], t["source_label"])
            seen_nodes[t["target_id"]] = (t["target_name"], t["target_label"])

        # Nodes declaration with [id]
        lines.append("Сутності графа:")
        for nid, (name, lbl) in seen_nodes.items():
            lines.append(f"  - [{nid}] {name} ({lbl})")

        # Triples with [id]
        lines.append("Зв'язки між сутностями:")
        for i, t in enumerate(triples, 1):
            rel_label = t["rel_type"]
            props = ""
            if t["rel_props"]:
                active_props = [
                    f"{k}={v}"
                    for k, v in t["rel_props"].items()
                    if v and k not in ("source", "confidence")
                ]
                if active_props:
                    props = f" ({', '.join(active_props)})"
            rel_id = t["rel_id"] if t["rel_id"] else f"rel_{i}"
            lines.append(
                f"  - [{rel_id}] [{t['source_id']}] --(:{rel_label}{props})--> [{t['target_id']}]"
            )

        return "\n".join(lines)


if __name__ == "__main__":
    extractor = GraphContextExtractor()
    print(f"Loaded {len(extractor.nodes)} nodes from CSV/Neo4j")
    test_queries = [
        "Які трансформатори встановлені на ПС Київська?",
        "З якими підстанціями з'єднана ПС 750 кВ Західноукраїнська?",
        "Які накопичувачі активуються при зниженні частоти?",
    ]
    for q in test_queries:
        linked = extractor.link_entities(q)
        subgraph = extractor.extract_subgraph(linked, max_hops=2, max_triples=5)
        print(f"\nQuery: {q}")
        print(f"Linked Entities: {linked}")
        print(extractor.linearize_subgraph(subgraph))
