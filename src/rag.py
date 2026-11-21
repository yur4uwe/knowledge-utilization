"""
Facade for RAG Pipeline with Citations, Abstention, and Conflict Handling.
Maintains backward compatibility with Lab 11 artifacts and imports.
"""

from src.rag.client import LLMClient
from src.rag.constants import (
    DEFAULT_CANDIDATES_K,
    DEFAULT_RETRIEVAL_MODE,
    DEFAULT_TOP_K,
    ROLE_SENSITIVITY_MAP,
)
from src.rag.pipeline import RAGPipeline
from src.rag.prompt import assemble_prompt, load_prompt_template


def run_pipeline_demo() -> None:
    print("=" * 70)
    print("Running Lab 11 Result 1: RAG Pipeline Demo (5 Benchmark Queries)")
    print("=" * 70)
    pipeline = RAGPipeline()

    demo_queries = [
        "Яка номінальна частота синхронної зони континентальної Європи ENTSO-E та діапазон нормального стану?",
        "Які критерії аналізу розчинених газів (DGA) за стандартом IEC 60599 використовуються для діагностики трансформаторів?",
        "Які підстанції 750 кВ зв'язані лініями з ПС Вінницька?",
        "Яка середня температура поверхні Марса взимку?",
        "Як налаштовуються реле дистанційного захисту для зон 1 та 2 на лініях 330-750 кВ?",
    ]

    for i, q in enumerate(demo_queries, start=1):
        print(f"\n--- [Demo Query {i}] ---")
        print(f"Query: {q}")
        res = pipeline.run(q, user_role="admin")
        print(f"Response: {res['response']}")
        print(f"Sources: {[s['id'] for s in res['sources']]}")
        print(
            f"Citations: {res['citations']} (Accuracy: {res['citation_accuracy'] * 100:.1f}%)"
        )
        print(f"Abstention: {res['is_abstention']}")
        print(f"Tokens: {res['tokens']} | Latency: {res['latency_ms']} ms")


if __name__ == "__main__":
    run_pipeline_demo()

__all__ = [
    "DEFAULT_CANDIDATES_K",
    "DEFAULT_RETRIEVAL_MODE",
    "DEFAULT_TOP_K",
    "ROLE_SENSITIVITY_MAP",
    "LLMClient",
    "RAGPipeline",
    "assemble_prompt",
    "load_prompt_template",
    "run_pipeline_demo",
]
