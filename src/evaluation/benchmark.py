"""
Benchmark execution harness for evaluating RAG pipelines against gold datasets.
"""

import json
import logging
from pathlib import Path
from typing import Any

from src.evaluation.judge import FaithfulnessJudge
from src.evaluation.metrics import summarize_evaluation_metrics
from src.rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)


class RAGEvaluator:
    """Orchestrates comprehensive RAG evaluations over dataset test cases."""

    def __init__(
        self,
        eval_data_path: Path = Path("data/eval/rag_eval.jsonl"),
        judge_log_path: Path = Path("docs/llm_log/rag_judge_eval.jsonl"),
        judge: FaithfulnessJudge | None = None,
    ):
        self.eval_data_path = eval_data_path
        self.judge = judge or FaithfulnessJudge(log_path=judge_log_path)
        self.test_cases: list[dict[str, Any]] = self._load_test_cases()

    def _load_test_cases(self) -> list[dict[str, Any]]:
        if not self.eval_data_path.exists():
            logger.warning("Evaluation dataset not found at %s", self.eval_data_path)
            return []

        cases = []
        try:
            with open(self.eval_data_path, "r", encoding="utf-8") as f:
                for line_idx, line in enumerate(f, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        cases.append(json.loads(line))
                    except json.JSONDecodeError as exc:
                        logger.error(
                            "Failed to parse JSONL line %d in %s: %s",
                            line_idx,
                            self.eval_data_path,
                            exc,
                        )
        except OSError as exc:
            logger.error("Failed to read evaluation dataset from %s: %s", self.eval_data_path, exc)
        return cases

    def evaluate_faithfulness_llm_judge(
        self, query: str, context_text: str, answer_text: str, is_abstention: bool
    ) -> int:
        return self.judge.evaluate(query, context_text, answer_text, is_abstention)

    def run_benchmark(
        self, pipeline: RAGPipeline, run_name: str = "Evaluation Run"
    ) -> dict[str, Any]:
        """Runs the entire test case suite through the pipeline and summarizes metrics."""
        print(f"\n--- Running {run_name} on {len(self.test_cases)} Test Cases ---")
        case_results: list[dict[str, Any]] = []
        latencies: list[float] = []
        total_tokens_list: list[int] = []

        for idx, tc in enumerate(self.test_cases, start=1):
            qid = tc.get("id", f"case_{idx}")
            cat = tc.get("category", "unknown")
            q = tc.get("query", "")
            print(f"[{idx}/{len(self.test_cases)}] ({cat}) {q[:55]}...", end=" ", flush=True)

            res = pipeline.run(q, user_role="admin")
            latencies.append(res.get("latency_ms", 0.0))
            total_tokens_list.append(res.get("tokens", {}).get("total", 0))

            gold_chunks = set(tc.get("gold_chunks", []))
            retrieved_chunk_ids = {s.get("id") for s in res.get("sources", []) if s.get("id")}
            recall = (
                len(gold_chunks.intersection(retrieved_chunk_ids)) / len(gold_chunks)
                if gold_chunks
                else 1.0
            )

            cit_acc = res.get("citation_accuracy", 1.0)
            is_abst = res.get("is_abstention", False)
            expected_abst = tc.get("expected_abstention", False)
            abst_success = (is_abst == expected_abst) if expected_abst else (not is_abst)

            # Full context string from retrieved sources in corpus
            chunk_store = getattr(pipeline.hybrid_engine, "chunk_by_id", {})
            full_context = "\n".join(
                chunk_store[s["id"]]["text"]
                for s in res.get("sources", [])
                if s.get("id") in chunk_store and "text" in chunk_store[s["id"]]
            )

            faithfulness = self.evaluate_faithfulness_llm_judge(
                q, full_context, res.get("response", ""), is_abst
            )

            case_results.append(
                {
                    "id": qid,
                    "category": cat,
                    "query": q,
                    "expected_behavior": tc.get("expected_behavior"),
                    "response": res.get("response", ""),
                    "sources": [s.get("id") for s in res.get("sources", [])],
                    "gold_chunks": list(gold_chunks),
                    "context_recall": recall,
                    "citation_accuracy": cit_acc,
                    "citations": res.get("citations", []),
                    "is_abstention": is_abst,
                    "abstention_success": abst_success,
                    "faithfulness": faithfulness,
                    "latency_ms": res.get("latency_ms", 0.0),
                    "tokens": res.get("tokens", {}),
                }
            )
            print(f"-> CitAcc: {cit_acc:.2f}, Faith: {faithfulness}, Abst: {is_abst}")

        return summarize_evaluation_metrics(case_results, latencies, total_tokens_list)
