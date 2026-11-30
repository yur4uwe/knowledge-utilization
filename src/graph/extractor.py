"""
Unified Graph Context Extractor facade coordinating store, entity linker, and formatter.
"""

from pathlib import Path
from typing import Any

from src.graph.entity_linker import EntityLinker
from src.graph.formatter import GraphFormatter
from src.graph.store import GraphStore


class GraphContextExtractor:
    """Facade for graph context extraction with Neo4j and CSV support."""

    def __init__(
        self,
        uri: str | None = None,
        user: str | None = None,
        password: str | None = None,
        nodes_csv: Path = Path("data/nodes.csv"),
        rels_csv: Path = Path("data/relationships.csv"),
        use_neo4j: bool = True,
    ):
        self.store = GraphStore(
            uri=uri,
            user=user,
            password=password,
            nodes_csv=nodes_csv,
            rels_csv=rels_csv,
            use_neo4j=use_neo4j,
        )
        self.linker = EntityLinker(self.store.nodes)
        self.formatter = GraphFormatter()

    @property
    def driver(self):
        return self.store.driver

    @property
    def nodes(self) -> dict[str, dict[str, Any]]:
        return self.store.nodes

    @property
    def adj(self) -> dict[str, list[dict[str, Any]]]:
        return self.store.adj

    def link_entities(self, query: str, top_k: int = 3) -> list[str]:
        return self.linker.link(query, top_k=top_k)

    def extract_subgraph(
        self,
        entity_ids: list[str],
        max_hops: int = 2,
        max_triples: int = 15,
    ) -> list[dict[str, Any]]:
        if not entity_ids:
            return []

        if self.store.driver is not None:
            neo4j_triples = self.store.extract_subgraph_neo4j(
                entity_ids, max_hops=max_hops, max_triples=max_triples
            )
            if neo4j_triples:
                return neo4j_triples

        return self.store.extract_subgraph_local(
            entity_ids, max_hops=max_hops, max_triples=max_triples
        )

    def linearize_subgraph(self, triples: list[dict[str, Any]]) -> str:
        return self.formatter.linearize(triples)

    def close(self) -> None:
        self.store.close()
