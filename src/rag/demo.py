"""
Demo runner for grounded hybrid RAG pipeline.
Executes 5 domain benchmark queries and prints response, citations, and metrics.
"""

from src.rag.pipeline import RAGPipeline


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
