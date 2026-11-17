"""
RAG Pipeline with Citations, Abstention, and Conflict Handling for Lab 11.
Implements:
1. Query processing with Hybrid Retrieval (BM25 + Dense FAISS + Cross-Encoder Reranker).
2. Metadata & Sensitivity pre-filtering (PUBLIC, INTERNAL, RESTRICTED).
3. Optional Knowledge Graph context augmentation (1-2 hop subgraph).
4. Prompt assembly with strict grounding and [id] citation policy (prompts/rag_v1.md).
5. Execution via LLM (using `agy` CLI with token and latency tracking).
6. Automated citation verification against retrieved context IDs.
7. Structured JSONL logging to llm_log/.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.hybrid import HybridSearchEngine
from src.graph_context import GraphContextExtractor


def load_prompt_template(path: Path = Path("prompts/rag_v1.md")) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (
        "Відповідайте виключно на підставі наданого контексту. "
        "Цитуйте джерела у форматі [id]. "
        "Якщо відповіді немає, відповідайте: 'Недостатньо інформації у наданому контексті для відповіді на це запитання.'"
    )


class LLMClient:
    """Wrapper around agy CLI for structured, reproducible LLM generation."""

    def __init__(self, model: str | None = None, effort: str = "low"):
        self.model = model
        self.effort = effort

    def generate(self, prompt: str, timeout: int = 45) -> dict[str, Any]:
        start_time = time.perf_counter()
        cmd = ["agy", "--effort", self.effort, "--output-format", "json", "-p", prompt]
        if self.model:
            cmd.extend(["--model", self.model])

        try:
            res = subprocess.run(
                cmd, capture_output=True, text=True, check=True, timeout=timeout
            )
            raw = json.loads(res.stdout)
            elapsed_sec = res.stdout and raw.get(
                "duration_seconds", time.perf_counter() - start_time
            )
            usage = raw.get("usage", {})
            return {
                "response": raw.get("response", "").strip(),
                "duration_seconds": elapsed_sec,
                "input_tokens": usage.get("input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "status": "SUCCESS",
            }
        except Exception as e:
            elapsed_sec = time.perf_counter() - start_time
            return {
                "response": f"Помилка генерації LLM: {str(e)}",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "ERROR",
                "error": str(e),
            }


class RAGPipeline:
    def __init__(
        self,
        hybrid_engine: HybridSearchEngine | None = None,
        graph_extractor: GraphContextExtractor | None = None,
        prompt_path: Path = Path("prompts/rag_v1.md"),
        log_file: Path = Path("llm_log/rag_interactions.jsonl"),
        top_k: int = 5,
        include_graph: bool = False,
        retrieval_mode: str = "hybrid_rrf",
    ):
        self.hybrid_engine = hybrid_engine or HybridSearchEngine()
        self.graph_extractor = graph_extractor or GraphContextExtractor()
        self.prompt_template = load_prompt_template(prompt_path)
        self.log_file = log_file
        self.top_k = top_k
        self.include_graph = include_graph
        self.retrieval_mode = retrieval_mode
        self.llm = LLMClient()
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def extract_citations(self, text: str) -> list[str]:
        """Extracts all [id] references from LLM text."""
        # matches [doc_id_c0] or [Substation_Name] or [rel_id]
        matches = re.findall(r"\[([a-zA-Z0-9_\-\.:]+)\]", text)
        return list(dict.fromkeys(matches))  # preserve order, deduplicate

    def validate_citations(
        self, citations: list[str], allowed_ids: set[str]
    ) -> dict[str, Any]:
        """Validates that cited IDs exist in the retrieved context."""
        valid = [c for c in citations if c in allowed_ids]
        hallucinated = [c for c in citations if c not in allowed_ids]
        precision = len(valid) / len(citations) if citations else 1.0
        return {
            "all_citations": citations,
            "valid_citations": valid,
            "hallucinated_citations": hallucinated,
            "citation_accuracy": precision,
            "is_fully_valid": len(hallucinated) == 0,
        }

    def assemble_prompt(
        self,
        query: str,
        text_chunks: list[dict[str, Any]],
        graph_context_text: str = "",
    ) -> tuple[str, set[str]]:
        """Assembles prompt and returns (full_prompt, set_of_allowed_context_ids)."""
        context_parts = []
        allowed_ids = set()

        # Add text chunks
        for chunk in text_chunks:
            cid = chunk["id"]
            allowed_ids.add(cid)
            title = chunk.get("title", "")
            section = chunk.get("section", "")
            text = chunk.get("text", "")
            context_parts.append(
                f"Джерело [{cid}] ({title} / {section}):\n{text.strip()}"
            )

        # Add graph context if provided
        if graph_context_text:
            context_parts.append(f"\n{graph_context_text}")
            # collect graph node/rel IDs from linearized text
            for gid in re.findall(r"\[([a-zA-Z0-9_\-\.:]+)\]", graph_context_text):
                allowed_ids.add(gid)

        context_str = "\n\n".join(context_parts)

        full_prompt = (
            f"[СИСТЕМНІ ІНСТРУКЦІЇ]\n{self.prompt_template}\n\n"
            f"[КОНТЕКСТ]\n{context_str}\n\n"
            f"[ЗАПИТ КОРИСТУВАЧА]\n{query}\n\n"
            f"[ВІДПОВІДЬ]\n"
        )
        return full_prompt, allowed_ids

    def run(
        self,
        query: str,
        user_role: str = "admin",
        allowed_sensitivities: list[str] | None = None,
        top_k: int | None = None,
        include_graph: bool | None = None,
        retrieval_mode: str | None = None,
    ) -> dict[str, Any]:
        start_ts = datetime.now(timezone.utc).isoformat()
        k = top_k or self.top_k
        use_graph = self.include_graph if include_graph is None else include_graph
        mode = retrieval_mode or self.retrieval_mode

        # 1. Determine sensitivity filter based on role (lowercase normalized)
        if allowed_sensitivities is None:
            if user_role.lower() == "public":
                allowed_sensitivities = ["public"]
            elif user_role.lower() == "operator":
                allowed_sensitivities = ["public", "internal"]
            else:  # admin / engineer
                allowed_sensitivities = ["public", "internal", "restricted"]
        else:
            allowed_sensitivities = [s.lower() for s in allowed_sensitivities]

        filter_dict = {"sensitivity": allowed_sensitivities}

        # 2. Hybrid search with metadata filtering
        t0 = time.perf_counter()
        if mode == "hybrid_rerank":
            retrieved_results = self.hybrid_engine.search_hybrid_rerank(
                query=query, top_k=k, candidates_k=30, filter_dict=filter_dict
            )
        else:
            retrieved_results = self.hybrid_engine.search_hybrid_rrf(
                query=query, top_k=k, filter_dict=filter_dict
            )
        retrieval_ms = (time.perf_counter() - t0) * 1000

        text_chunks = [c for c, _ in retrieved_results]
        retrieved_sources = [
            {
                "id": c["id"],
                "title": c.get("title", ""),
                "section": c.get("section", ""),
                "sensitivity": c.get("sensitivity", "PUBLIC"),
                "score": round(score, 4),
            }
            for c, score in retrieved_results
        ]

        # 3. Optional Graph Context extraction
        graph_text = ""
        graph_triples = []
        if use_graph:
            linked_entities = self.graph_extractor.link_entities(query, top_k=3)
            if linked_entities:
                graph_triples = self.graph_extractor.extract_subgraph(
                    linked_entities, max_hops=2, max_triples=8
                )
                graph_text = self.graph_extractor.linearize_subgraph(graph_triples)

        # 4. Prompt Assembly
        prompt, allowed_ids = self.assemble_prompt(
            query, text_chunks, graph_context_text=graph_text
        )

        # 5. LLM Call
        llm_out = self.llm.generate(prompt)
        response_text = llm_out["response"]

        # 6. Citation Verification
        extracted_cits = self.extract_citations(response_text)
        cit_eval = self.validate_citations(extracted_cits, allowed_ids)

        total_latency_ms = retrieval_ms + (llm_out["duration_seconds"] * 1000)

        # Detect abstention ("Недостатньо інформації")
        is_abstention = "недостатньо інформації" in response_text.lower() or "не маю достатньо" in response_text.lower()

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
                "input": llm_out["input_tokens"],
                "output": llm_out["output_tokens"],
                "total": llm_out["total_tokens"],
            },
            "latency_ms": round(total_latency_ms, 2),
            "retrieval_ms": round(retrieval_ms, 2),
            "generation_seconds": round(llm_out["duration_seconds"], 3),
        }

        # 7. Write to log
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        return record


def run_pipeline_demo():
    print("=" * 70)
    print("Running Lab 11 Result 1: RAG Pipeline Demo (5 Benchmark Queries)")
    print("=" * 70)
    pipeline = RAGPipeline()

    demo_queries = [
        "Яка номінальна частота синхронної зони континентальної Європи ENTSO-E та діапазон нормального стану?",
        "Які критерії аналізу розчинених газів (DGA) за стандартом IEC 60599 використовуються для діагностики трансформаторів?",
        "Які підстанції 750 кВ зв'язані лініями з ПС Вінницька?",
        "Яка середня температура поверхні Марса взимку?",  # Unanswerable -> Abstention test
        "Як налаштовуються реле дистанційного захисту для зон 1 та 2 на лініях 330-750 кВ?",
    ]

    for i, q in enumerate(demo_queries, start=1):
        print(f"\n--- [Demo Query {i}] ---")
        print(f"Query: {q}")
        res = pipeline.run(q, user_role="admin")
        print(f"Response: {res['response']}")
        print(f"Sources: {[s['id'] for s in res['sources']]}")
        print(f"Citations: {res['citations']} (Accuracy: {res['citation_accuracy'] * 100:.1f}%)")
        print(f"Abstention: {res['is_abstention']}")
        print(f"Tokens: {res['tokens']} | Latency: {res['latency_ms']} ms")


if __name__ == "__main__":
    run_pipeline_demo()
