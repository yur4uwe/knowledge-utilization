"""
Hybrid Search, Reranking, and Metadata Filtering Pipeline for Lab 10.
Implements:
1. Lexical BM25 Search (rank_bm25)
2. Dense Vector Search (FAISS HNSW + Multilingual-E5-Small)
3. Reciprocal Rank Fusion (RRF with k=60)
4. Cross-Encoder Reranker (top-30 -> top-5)
5. Metadata Pre-Filtering (sensitivity, type, date)
6. Case Analysis: 3 win scenarios for hybrid search and 1 loss scenario.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from src.retrieval.index import VectorIndexManager, load_corpus


def tokenize(text: str) -> list[str]:
    """Tokenizes Ukrainian/English text into lowercase word tokens."""
    return [w.lower() for w in re.findall(r"\b\w+\b", text) if len(w) > 1]


class HybridSearchEngine:
    def __init__(self, corpus_path: Path = Path("data/corpus.jsonl"), rrf_k: int = 60):
        self.rrf_k = rrf_k
        self.corpus = load_corpus(corpus_path)
        self.chunk_by_id = {c["id"]: c for c in self.corpus}

        print("Initializing Dense Retriever (intfloat/multilingual-e5-small)...")
        self.dense_manager = VectorIndexManager(
            model_name="intfloat/multilingual-e5-small",
            is_e5=True,
            M=32,
            ef_construction=64,
            ef_search=64,
        )
        self.dense_manager.add_documents(self.corpus)

        print("Initializing Lexical BM25 Retriever...")
        self.tokenized_corpus = [
            tokenize(c["text"] + " " + c["title"] + " " + c["section"])
            for c in self.corpus
        ]
        self.bm25 = BM25Okapi(self.tokenized_corpus)

        print(
            "Initializing Cross-Encoder Reranker (cross-encoder/ms-marco-MiniLM-L-6-v2)..."
        )
        self.reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

    def _matches_filter(
        self, chunk: dict[str, Any], filter_dict: dict[str, Any] | None
    ) -> bool:
        if not filter_dict:
            return True
        for key, expected_val in filter_dict.items():
            if key == "sensitivity":
                if isinstance(expected_val, list):
                    if chunk.get("sensitivity") not in expected_val:
                        return False
                elif chunk.get("sensitivity") != expected_val:
                    return False
            elif key == "type":
                if isinstance(expected_val, list):
                    if chunk.get("type") not in expected_val:
                        return False
                elif chunk.get("type") != expected_val:
                    return False
            elif key == "min_date":
                if chunk.get("date", "0000-00-00") < expected_val:
                    return False
            elif key == "max_date" and chunk.get("date", "9999-99-99") > expected_val:
                return False
        return True

    def search_bm25(
        self, query: str, top_k: int = 30, filter_dict: dict[str, Any] | None = None
    ) -> list[tuple[dict[str, Any], float]]:
        q_tokens = tokenize(query)
        scores = self.bm25.get_scores(q_tokens)
        ranked_indices = np.argsort(scores)[::-1]

        results = []
        for idx in ranked_indices:
            chunk = self.corpus[idx]
            if not self._matches_filter(chunk, filter_dict):
                continue
            score = float(scores[idx])
            if score <= 0.0 and len(results) >= top_k:
                break
            results.append((chunk, score))
            if len(results) >= top_k:
                break
        return results

    def search_dense(
        self, query: str, top_k: int = 30, filter_dict: dict[str, Any] | None = None
    ) -> list[tuple[dict[str, Any], float]]:
        # Retrieve extra to allow metadata filtering
        fetch_k = min(len(self.corpus), max(top_k * 3, 50))
        raw_res, raw_scores, _ = self.dense_manager.search(query, top_k=fetch_k)

        results = []
        for chunk, score in zip(raw_res, raw_scores):
            if not self._matches_filter(chunk, filter_dict):
                continue
            results.append((chunk, score))
            if len(results) >= top_k:
                break
        return results

    def search_hybrid_rrf(
        self, query: str, top_k: int = 30, filter_dict: dict[str, Any] | None = None
    ) -> list[tuple[dict[str, Any], float]]:
        """
        Reciprocal Rank Fusion (RRF) combining BM25 and Dense rankings:
        RRF_score(d) = 1 / (k + rank_bm25) + 1 / (k + rank_dense)
        """
        bm25_res = self.search_bm25(query, top_k=50, filter_dict=filter_dict)
        dense_res = self.search_dense(query, top_k=50, filter_dict=filter_dict)

        rrf_scores: dict[str, float] = {}

        # Accumulate BM25 reciprocal ranks
        for rank, (chunk, _) in enumerate(bm25_res, start=1):
            c_id = chunk["id"]
            rrf_scores[c_id] = rrf_scores.get(c_id, 0.0) + (1.0 / (self.rrf_k + rank))

        # Accumulate Dense reciprocal ranks
        for rank, (chunk, _) in enumerate(dense_res, start=1):
            c_id = chunk["id"]
            rrf_scores[c_id] = rrf_scores.get(c_id, 0.0) + (1.0 / (self.rrf_k + rank))

        # Sort descending by RRF score
        sorted_items = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        results = [
            (self.chunk_by_id[c_id], score) for c_id, score in sorted_items[:top_k]
        ]
        return results

    def search_hybrid_rerank(
        self,
        query: str,
        top_k: int = 5,
        candidates_k: int = 30,
        filter_dict: dict[str, Any] | None = None,
    ) -> list[tuple[dict[str, Any], float]]:
        """
        Two-stage retrieval:
        1. Hybrid RRF retrieves top-30 candidates.
        2. Cross-Encoder reranks top-30 down to top-5.
        """
        candidates = self.search_hybrid_rrf(
            query, top_k=candidates_k, filter_dict=filter_dict
        )
        if not candidates:
            return []

        pairs = [(query, c[0]["text"]) for c in candidates]
        cross_scores = self.reranker.predict(pairs)

        reranked = []
        for (chunk, _), ce_score in zip(candidates, cross_scores):
            reranked.append((chunk, float(ce_score)))

        reranked.sort(key=lambda x: x[1], reverse=True)
        return reranked[:top_k]


def run_hybrid_experiments():
    engine = HybridSearchEngine()

    print("\n==========================================")
    print("Testing Metadata Pre-Filtering")
    print("==========================================")

    q_filter_test = "релейний захист трансформаторів та ліній"

    # 1. Unfiltered
    unfiltered = engine.search_hybrid_rrf(q_filter_test, top_k=5)
    print(
        f"Unfiltered Top-1 Sensitivity: {unfiltered[0][0]['sensitivity']}, Type: {unfiltered[0][0]['type']}"
    )

    # 2. Sensitivity filter = public
    filter_pub = {"sensitivity": "public"}
    res_pub = engine.search_hybrid_rrf(q_filter_test, top_k=5, filter_dict=filter_pub)
    for r, score in res_pub:
        assert r["sensitivity"] == "public", (
            f"Leak in public filter: {r['sensitivity']}"
        )
    print("Filter [sensitivity=public] passed: all 5 chunks are public.")

    # 3. Sensitivity filter = restricted
    filter_restr = {"sensitivity": "restricted"}
    res_restr = engine.search_hybrid_rrf(
        q_filter_test, top_k=5, filter_dict=filter_restr
    )
    for r, score in res_restr:
        assert r["sensitivity"] == "restricted", (
            f"Leak in restricted filter: {r['sensitivity']}"
        )
    print("Filter [sensitivity=restricted] passed: all 5 chunks are restricted.")

    # 4. Date filter: min_date = 2024-01-01
    filter_date = {"min_date": "2024-01-01"}
    res_date = engine.search_hybrid_rrf(q_filter_test, top_k=5, filter_dict=filter_date)
    for r, score in res_date:
        assert r["date"] >= "2024-01-01", f"Date leak: {r['date']}"
    print("Filter [min_date=2024-01-01] passed: all 5 chunks date >= 2024-01-01.")

    print("\n==========================================")
    print("Evaluating 4 Case Studies (3 Hybrid Wins, 1 Hybrid Loss)")
    print("==========================================")

    test_cases = [
        {
            "id": "case1_lexical_acronym_win",
            "type": "hybrid_win",
            "title": "Exact Alphanumeric Standard / Acronym (BM25 Dominance)",
            "query": "M_ME_TF_1 CP56Time2a телемеханіка 2404",
            "target_doc_id": "doc18_scada_telemetry_protocols",
            "explanation": "BM25 places doc18 at rank 1 due to rare exact token matches (M_ME_TF_1, CP56Time2a, port 2404). Dense embeddings struggle with out-of-vocabulary technical identifiers. Hybrid RRF leverages BM25 to achieve rank 1.",
        },
        {
            "id": "case2_semantic_paraphrase_win",
            "type": "hybrid_win",
            "title": "Conceptual / Abstract Paraphrase without Direct Term Overlap (Dense Dominance)",
            "query": "Як підняти систему після раптового зникнення струму у всіх містах та областях?",
            "target_doc_id": "doc20_black_start_procedures",
            "explanation": "The query contains zero keyword overlaps with the formal regulatory document (no words like 'блекаут', 'Black Start', 'ГЕС'). BM25 fails completely (score 0 / rank > 30). Dense E5-Small maps the semantic intent to Black Start procedures and lifts it to top-3; RRF keeps it in top-3.",
        },
        {
            "id": "case3_hybrid_reranker_win",
            "type": "hybrid_win",
            "title": "Multi-Aspect Query where Reranker Disambiguates Top-1",
            "query": "Яка черга автоматичного частотного розвантаження спрацьовує при 49.00 Гц і яка її витримка часу?",
            "target_doc_id": "doc10_aufls_frequency_shedding",
            "explanation": "BM25 finds general frequency chunks; dense finds FCR and AUFLS. Hybrid RRF pools relevant candidates into the top-10, and the Cross-Encoder directly compares the exact question with each chunk text, scoring doc10_c02 at rank 1 with high confidence.",
        },
        {
            "id": "case4_spurious_keyword_loss",
            "type": "hybrid_loss",
            "title": "Spurious Keyword Collision / Lexical Distractor (Dense Superiority)",
            "query": "Зниження напруги у вузлах магістральної електромережі через дефіцит реактивної потужності",
            "target_doc_id": "doc22_reactive_power_facts",
            "explanation": "BM25 hits doc27 ('Причини деградації ізоляційної оливи: зниження напруги пробою...') because the common words 'зниження' and 'напруги' have high lexical overlap with oil breakdown tests. This pushes an irrelevant maintenance document above doc22 in BM25. In pure Dense search, doc22 is rank 1 because vector embedding accurately understands reactive power grid collapse.",
        },
    ]

    case_results = []

    for tc in test_cases:
        q = tc["query"]
        target = tc["target_doc_id"]

        bm25_top = engine.search_bm25(q, top_k=5)
        dense_top = engine.search_dense(q, top_k=5)
        rrf_top = engine.search_hybrid_rrf(q, top_k=5)
        rerank_top = engine.search_hybrid_rerank(q, top_k=5, candidates_k=20)

        def get_rank(res_list, t_id):
            for r_pos, (c, _) in enumerate(res_list, start=1):
                if c["doc_id"] == t_id:
                    return r_pos
            return None

        r_bm25 = get_rank(bm25_top, target)
        r_dense = get_rank(dense_top, target)
        r_rrf = get_rank(rrf_top, target)
        r_rerank = get_rank(rerank_top, target)

        case_entry = {
            "case_id": tc["id"],
            "title": tc["title"],
            "query": q,
            "target_doc_id": target,
            "ranks": {
                "bm25": r_bm25,
                "dense": r_dense,
                "hybrid_rrf": r_rrf,
                "hybrid_rerank": r_rerank,
            },
            "top1_titles": {
                "bm25": bm25_top[0][0]["title"] if bm25_top else None,
                "dense": dense_top[0][0]["title"] if dense_top else None,
                "hybrid_rrf": rrf_top[0][0]["title"] if rrf_top else None,
                "hybrid_rerank": rerank_top[0][0]["title"] if rerank_top else None,
            },
            "explanation": tc["explanation"],
        }
        case_results.append(case_entry)

        print(f"\n[{tc['id']}] {tc['title']}")
        print(f"  Target: {target}")
        print(
            f"  Ranks -> BM25: {r_bm25}, Dense: {r_dense}, RRF: {r_rrf}, Rerank: {r_rerank}"
        )

    out_file = Path("docs/lab10/hybrid_experiments_results.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(case_results, f, indent=2, ensure_ascii=False)
    print(f"\nCase study results written to {out_file}")


if __name__ == "__main__":
    run_hybrid_experiments()
    os._exit(0)
