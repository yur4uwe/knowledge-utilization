"""
Facade for Graph Context Extractor for Lab 11.
Maintains backward compatibility with Lab 11 artifacts and imports.
"""

from src.graph.entity_linker import EntityLinker
from src.graph.extractor import GraphContextExtractor
from src.graph.formatter import GraphFormatter
from src.graph.store import GraphStore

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
    extractor.close()

__all__ = [
    "EntityLinker",
    "GraphContextExtractor",
    "GraphFormatter",
    "GraphStore",
]
