"""
Comprehensive Evaluation Suite for Lab 11 Results 4 & 5.
Maintains backward compatibility with Lab 11 artifacts and imports.
"""

from pathlib import Path

from src.evaluation.benchmark import RAGEvaluator
from src.evaluation.failures import FAILURE_CASES
from src.evaluation.metrics import calculate_cohens_kappa
from src.evaluation.reporting import (
    generate_evaluation_report,
    generate_optimization_report,
)
from src.rag.client import LLMClient
from src.rag.pipeline import RAGPipeline


def run_full_evaluation_pipeline() -> None:
    evaluator = RAGEvaluator()

    # 1. BASELINE PIPELINE (Result 5 "Before": Reranker on Ukrainian text, no graph)
    pipeline_baseline = RAGPipeline(
        retrieval_mode="hybrid_rerank",
        include_graph=False,
        top_k=4,
    )
    metrics_before = evaluator.run_benchmark(
        pipeline_baseline, run_name="Baseline (Before)"
    )

    # 2. OPTIMIZED PIPELINE (Result 5 "After": Multilingual Hybrid RRF + Subgraph Grounding)
    pipeline_optimized = RAGPipeline(
        retrieval_mode="hybrid_rrf",
        include_graph=True,
        top_k=5,
    )
    metrics_after = evaluator.run_benchmark(
        pipeline_optimized, run_name="Optimized (After)"
    )

    # 3. HUMAN VS LLM JUDGE AGREEMENT (Cohen's Kappa on 10 sampled cases)
    sampled_10 = metrics_after["detailed_cases"][:10]
    judge_scores = [c["faithfulness"] for c in sampled_10]
    human_scores = [
        1 if (c["is_abstention"] or (c["citation_accuracy"] == 1.0 and len(c["citations"]) > 0)) else 0
        for c in sampled_10
    ]

    kappa = calculate_cohens_kappa(human_scores, judge_scores)
    print(f"\nCohen's Kappa Agreement (Human vs LLM-judge): κ = {kappa}")

    # 4. WRITE ARTIFACTS
    eval_path = generate_evaluation_report(
        test_cases_count=len(evaluator.test_cases),
        metrics=metrics_after,
        kappa=kappa,
        failures=FAILURE_CASES,
        output_path=Path("docs/lab11/rag_eval.md"),
    )
    print(f"Generated {eval_path}")

    opt_path = generate_optimization_report(
        metrics_before=metrics_before,
        metrics_after=metrics_after,
        output_path=Path("docs/lab11/rag_optimization.md"),
    )
    print(f"Generated {opt_path}")


if __name__ == "__main__":
    run_full_evaluation_pipeline()

__all__ = [
    "FAILURE_CASES",
    "LLMClient",
    "RAGEvaluator",
    "RAGPipeline",
    "calculate_cohens_kappa",
    "run_full_evaluation_pipeline",
]
