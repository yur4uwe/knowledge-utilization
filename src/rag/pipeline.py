"""
Core RAG Pipeline implementation with retrieval dispatch and citation validation.
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.graph.extractor import GraphContextExtractor
from src.retrieval.hybrid import HybridSearchEngine
from src.rag.citations import extract_citations, validate_citations
from src.rag.client import LLMClient
from src.rag.constants import (
    DEFAULT_CANDIDATES_K,
    DEFAULT_RETRIEVAL_MODE,
    DEFAULT_TOP_K,
    ROLE_SENSITIVITY_MAP,
)
from src.rag.prompt import assemble_prompt, load_prompt_template

logger = logging.getLogger(__name__)

RetrievalStrategy = Callable[[HybridSearchEngine, str, int, dict[str, Any]], list[tuple[dict[str, Any], float]]]

RETRIEVAL_DISPATCH: dict[str, RetrievalStrategy] = {
    "hybrid_rerank": lambda engine, q, k, f: engine.search_hybrid_rerank(
        query=q, top_k=k, candidates_k=DEFAULT_CANDIDATES_K, filter_dict=f
    ),
    "hybrid_rrf": lambda engine, q, k, f: engine.search_hybrid_rrf(
        query=q, top_k=k, filter_dict=f
    ),
}

ABSTENTION_PHRASES = (
    "недостатньо інформації",
    "не маю достатньо",
    "у наданому контексті немає",
    "інформація відсутня",
)


class RAGPipeline:
    """End-to-end grounded RAG pipeline."""

    def __init__(
        self,
        hybrid_engine: HybridSearchEngine | None = None,
        graph_extractor: GraphContextExtractor | None = None,
        prompt_path: Path = Path("src/rag/prompts/rag_v1.md"),
        log_file: Path = Path("docs/llm_log/rag_interactions.jsonl"),
        top_k: int = DEFAULT_TOP_K,
        include_graph: bool = False,
        retrieval_mode: str = DEFAULT_RETRIEVAL_MODE,
        llm_client: LLMClient | None = None,
    ):
        self.hybrid_engine = hybrid_engine or HybridSearchEngine()
        self.graph_extractor = graph_extractor or GraphContextExtractor()
        self.prompt_template = load_prompt_template(prompt_path)
        self.log_file = log_file
        self.top_k = top_k
        self.include_graph = include_graph
        self.retrieval_mode = retrieval_mode
        self.llm = llm_client or LLMClient.from_env()

        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.warning("Failed to create log directory %s: %s", self.log_file.parent, exc)

    def extract_citations(self, text: str) -> list[str]:
        return extract_citations(text)

    def validate_citations(
        self, citations: list[str], allowed_ids: set[str]
    ) -> dict[str, Any]:
        return validate_citations(citations, allowed_ids)

    def assemble_prompt(
        self,
        query: str,
        text_chunks: list[dict[str, Any]],
        graph_context_text: str = "",
    ) -> tuple[str, set[str]]:
        return assemble_prompt(
            self.prompt_template, query, text_chunks, graph_context_text=graph_context_text
        )

    def _execute_retrieval(
        self, query: str, top_k: int, mode: str, filter_dict: dict[str, Any]
    ) -> list[tuple[dict[str, Any], float]]:
        search_fn = RETRIEVAL_DISPATCH.get(mode, RETRIEVAL_DISPATCH[DEFAULT_RETRIEVAL_MODE])
        try:
            return search_fn(self.hybrid_engine, query, top_k, filter_dict)
        except Exception:
            logger.exception("Retrieval execution failed for mode '%s'", mode)
            return []

    def _extract_graph_context(self, query: str, enabled: bool) -> tuple[str, list[dict[str, Any]]]:
        if not enabled:
            return "", []

        try:
            linked = self.graph_extractor.link_entities(query, top_k=3)
            if not linked:
                return "", []
            triples = self.graph_extractor.extract_subgraph(linked, max_hops=2, max_triples=8)
            text = self.graph_extractor.linearize_subgraph(triples)
            return text, triples
        except (KeyError, ValueError, RuntimeError, OSError) as exc:
            logger.warning("Graph context extraction failed: %s", exc)
            return "", []

    def _is_abstention(self, text: str) -> bool:
        lower = text.lower()
        return any(phrase in lower for phrase in ABSTENTION_PHRASES)

    def _write_log_record(self, record: dict[str, Any]) -> None:
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Failed to append RAG interaction to %s: %s", self.log_file, exc)

    def run(
        self,
        query: str,
        user_role: str = "admin",
        allowed_sensitivities: list[str] | None = None,
        top_k: int | None = None,
        include_graph: bool | None = None,
        retrieval_mode: str | None = None,
    ) -> dict[str, Any]:
        start_ts = datetime.now(UTC).isoformat()
        k = top_k if top_k is not None else self.top_k
        use_graph = self.include_graph if include_graph is None else include_graph
        mode = retrieval_mode or self.retrieval_mode

        if allowed_sensitivities is None:
            allowed_sensitivities = ROLE_SENSITIVITY_MAP.get(
                user_role.lower(), ["public"]
            )
        else:
            allowed_sensitivities = [s.lower() for s in allowed_sensitivities]

        filter_dict = {"sensitivity": allowed_sensitivities}

        # 1. Retrieval
        t0 = time.perf_counter()
        retrieved_results = self._execute_retrieval(query, k, mode, filter_dict)
        retrieval_ms = (time.perf_counter() - t0) * 1000

        text_chunks = [c for c, _ in retrieved_results]
        retrieved_sources = [
            {
                "id": c.get("id", ""),
                "title": c.get("title", ""),
                "section": c.get("section", ""),
                "sensitivity": c.get("sensitivity", "PUBLIC"),
                "score": round(score, 4),
            }
            for c, score in retrieved_results
        ]

        # 2. Graph Context
        graph_text, graph_triples = self._extract_graph_context(query, use_graph)

        # 3. Prompt Assembly
        prompt, allowed_ids = self.assemble_prompt(
            query, text_chunks, graph_context_text=graph_text
        )

        # 4. LLM Generation
        llm_out = self.llm.generate(prompt)
        response_text = llm_out.get("response", "")

        # 5. Citation Verification
        extracted = self.extract_citations(response_text)
        cit_eval = self.validate_citations(extracted, allowed_ids)

        total_latency_ms = retrieval_ms + (llm_out.get("duration_seconds", 0.0) * 1000)
        is_abstention = self._is_abstention(response_text)

        record = {
            "timestamp": start_ts,
            "query": query,
            "user_role": user_role,
            "allowed_sensitivities": allowed_sensitivities,
            "include_graph": use_graph,
            "sources": retrieved_sources,
            "graph_triples_count": len(graph_triples),
            "response": response_text,
            "citations": cit_eval["all_citations"],
            "valid_citations": cit_eval["valid_citations"],
            "hallucinated_citations": cit_eval["hallucinated_citations"],
            "citation_accuracy": cit_eval["citation_accuracy"],
            "is_abstention": is_abstention,
            "tokens": {
                "input": llm_out.get("input_tokens", 0),
                "output": llm_out.get("output_tokens", 0),
                "total": llm_out.get("total_tokens", 0),
            },
            "latency_ms": round(total_latency_ms, 2),
            "retrieval_ms": round(retrieval_ms, 2),
            "generation_seconds": round(llm_out.get("duration_seconds", 0.0), 3),
        }

        # 6. Log record
        self._write_log_record(record)
        return record
