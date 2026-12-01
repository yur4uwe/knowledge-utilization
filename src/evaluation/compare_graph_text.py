"""
Comparative Evaluation: Text-only RAG vs Text + Subgraph (Knowledge Graph) for Lab 11 Result 2.
Evaluates 10 complex topology and dependency queries on the Ukrainian Power Grid.
Generates docs/lab11/graph_vs_text.md with comparative tables, token costs, and qualitative insights.
"""

from pathlib import Path

from src.evaluation.comparison import QUERIES_RELATIONSHIPS, run_comparative_benchmark
from src.evaluation.reporting import generate_graph_vs_text_report
from src.rag.pipeline import RAGPipeline


def run_comparative_experiment() -> None:
    print("=" * 70)
    print("Executing Lab 11 Result 2: Text-only vs Text + Subgraph Comparison (10 Queries)")
    print("=" * 70)

    pipeline = RAGPipeline(top_k=4)
    results = run_comparative_benchmark(pipeline)

    out_path = generate_graph_vs_text_report(results, output_path=Path("docs/lab11/graph_vs_text.md"))
    print(f"\nSaved comparative report to {out_path}")


if __name__ == "__main__":
    run_comparative_experiment()

__all__ = [
    "QUERIES_RELATIONSHIPS",
    "run_comparative_benchmark",
    "run_comparative_experiment",
]
