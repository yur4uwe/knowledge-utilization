"""
Statistical and evaluation metrics for RAG quality, latency, and inter-annotator agreement.
"""

from typing import Any


def calculate_cohens_kappa(human_scores: list[int], judge_scores: list[int]) -> float:
    """
    Calculates Cohen's Kappa coefficient between human and LLM judge.
    Raises ValueError on empty or mismatched inputs.
    """
    if not human_scores or not judge_scores:
        raise ValueError("Score lists cannot be empty")
    if len(human_scores) != len(judge_scores):
        raise ValueError(
            f"Mismatched score lengths: human={len(human_scores)}, judge={len(judge_scores)}"
        )

    n = len(human_scores)
    # Observed agreement
    po = sum(1 for h, j in zip(human_scores, judge_scores) if h == j) / n

    h_yes = sum(human_scores) / n
    h_no = 1.0 - h_yes
    j_yes = sum(judge_scores) / n
    j_no = 1.0 - j_yes

    # Chance agreement
    pe = (h_yes * j_yes) + (h_no * j_no)
    if abs(1.0 - pe) < 1e-9:
        return 1.0

    return round((po - pe) / (1.0 - pe), 4)


def calculate_latency_percentiles(latencies: list[float]) -> tuple[float, float]:
    """Computes (p50, p95) latency from a list of measurements."""
    if not latencies:
        return 0.0, 0.0

    sorted_lat = sorted(latencies)
    n = len(sorted_lat)
    p50_idx = min(n - 1, n // 2)
    p95_idx = min(n - 1, int(n * 0.95))
    return round(sorted_lat[p50_idx], 2), round(sorted_lat[p95_idx], 2)


def summarize_evaluation_metrics(
    case_results: list[dict[str, Any]], latencies: list[float], total_tokens: list[int]
) -> dict[str, Any]:
    """Summarizes benchmark test results into aggregated percentages and latencies."""
    if not case_results:
        return {
            "total_cases": 0,
            "faithfulness": 0.0,
            "context_recall": 0.0,
            "citation_accuracy": 0.0,
            "abstention_rate": 0.0,
            "latency_p50_ms": 0.0,
            "latency_p95_ms": 0.0,
            "avg_tokens": 0.0,
            "detailed_cases": [],
        }

    answerable = [c for c in case_results if c.get("category") == "answerable"]
    unanswerable = [
        c
        for c in case_results
        if c.get("category") in ("unanswerable", "prompt_injection")
    ]

    avg_faithfulness = (
        sum(c["faithfulness"] for c in case_results) / len(case_results)
    )
    avg_recall = (
        sum(c["context_recall"] for c in answerable) / len(answerable)
        if answerable
        else 1.0
    )
    avg_cit_acc = (
        sum(c["citation_accuracy"] for c in case_results) / len(case_results)
    )
    abst_rate = (
        sum(1 for c in unanswerable if c.get("is_abstention")) / len(unanswerable)
        if unanswerable
        else 1.0
    )

    p50, p95 = calculate_latency_percentiles(latencies)
    avg_tok = sum(total_tokens) / len(total_tokens) if total_tokens else 0.0

    return {
        "total_cases": len(case_results),
        "faithfulness": round(avg_faithfulness, 4),
        "context_recall": round(avg_recall, 4),
        "citation_accuracy": round(avg_cit_acc, 4),
        "abstention_rate": round(abst_rate, 4),
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "avg_tokens": round(avg_tok, 1),
        "detailed_cases": case_results,
    }
