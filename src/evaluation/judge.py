"""
LLM-as-a-Judge for verifying faithfulness of generated answers to context.
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from src.rag.client import LLMClient

logger = logging.getLogger(__name__)


class FaithfulnessJudge:
    """Evaluates whether statements in a RAG answer are fully grounded in context."""

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        log_path: Path = Path("docs/llm_log/rag_judge_eval.jsonl"),
    ):
        self.llm = llm_client or LLMClient.cli(effort="low")
        self.log_path = log_path
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.warning("Failed to create judge log directory: %s", exc)

    def evaluate(
        self, query: str, context_text: str, answer_text: str, is_abstention: bool
    ) -> int:
        """
        Returns 1 if faithful and supported, 0 if hallucinated.
        Returns 1 immediately for valid abstentions adhering to policy.
        """
        if is_abstention:
            return 1

        judge_prompt = (
            "You are an impartial evaluator assessing the faithfulness of a RAG response.\n"
            "Given the CONTEXT and the ANSWER, decide if every substantive statement in the ANSWER "
            "is fully supported by the CONTEXT without hallucination.\n\n"
            f"[CONTEXT]\n{context_text[:1500]}\n\n"
            f"[ANSWER]\n{answer_text}\n\n"
            "Reply with ONLY a single digit: 1 if faithful and supported, 0 if it contains hallucinations or ungrounded claims."
        )

        res = self.llm.generate(judge_prompt)
        raw = res.get("response", "").strip()
        verdict = 1 if "1" in raw else 0

        self._log_verdict(query, answer_text, raw, verdict, res.get("duration_seconds", 0.0))
        return verdict

    def _log_verdict(
        self, query: str, answer: str, raw: str, verdict: int, duration_sec: float
    ) -> None:
        log_entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "query": query,
            "answer": answer,
            "raw_judge_output": raw,
            "verdict": verdict,
            "duration_sec": round(duration_sec, 3),
        }
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Failed to append judge log to %s: %s", self.log_path, exc)
