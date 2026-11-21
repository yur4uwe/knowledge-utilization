"""
Evaluation package exports.
"""

from src.evaluation.benchmark import RAGEvaluator
from src.evaluation.comparison import QUERIES_RELATIONSHIPS, run_comparative_benchmark
from src.evaluation.failures import FAILURE_CASES
from src.evaluation.judge import FaithfulnessJudge
from src.evaluation.metrics import (
    calculate_cohens_kappa,
    calculate_latency_percentiles,
    summarize_evaluation_metrics,
)
from src.evaluation.reporting import (
    generate_evaluation_report,
    generate_graph_vs_text_report,
    generate_optimization_report,
)

__all__ = [
    "FAILURE_CASES",
    "QUERIES_RELATIONSHIPS",
    "FaithfulnessJudge",
    "RAGEvaluator",
    "calculate_cohens_kappa",
    "calculate_latency_percentiles",
    "generate_evaluation_report",
    "generate_graph_vs_text_report",
    "generate_optimization_report",
    "run_comparative_benchmark",
    "summarize_evaluation_metrics",
]
