"""
Chunking Strategies Comparison for Lab 10.
Implements 3 chunking strategies:
1. FixedWindowChunker (fixed character window with overlap)
2. StructuralChunker (by section/markdown structural boundaries)
3. SemanticRecursiveChunker (hierarchical section + sentence boundary splitting)

Evaluates Recall@5 and average context length across 10 domain queries.
"""

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from src.retrieval.corpus import clean_text, load_all_kb_documents


class BaseChunker:
    name: str

    def chunk_documents(self, raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        raise NotImplementedError


class FixedWindowChunker(BaseChunker):
    name = "fixed_window_overlap"

    def __init__(self, chunk_size: int = 250, overlap: int = 50):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_documents(self, raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chunks = []
        for doc in raw_docs:
            doc_id = doc["doc_id"]
            # Concatenate full document text
            full_text = " ".join([clean_text(sec[1]) for sec in doc["sections"]])
            start = 0
            idx = 1
            while start < len(full_text):
                end = min(start + self.chunk_size, len(full_text))
                chunk_str = full_text[start:end].strip()
                if chunk_str:
                    chunks.append(
                        {
                            "id": f"{doc_id}_fw_{idx:02d}",
                            "doc_id": doc_id,
                            "title": doc["title"],
                            "section": f"Offset {start}:{end}",
                            "text": chunk_str,
                            "strategy": self.name,
                        }
                    )
                    idx += 1
                if end >= len(full_text):
                    break
                start += self.chunk_size - self.overlap
        return chunks


class StructuralChunker(BaseChunker):
    name = "structural_section"

    def chunk_documents(self, raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chunks = []
        for doc in raw_docs:
            doc_id = doc["doc_id"]
            for idx, (sec_title, sec_text) in enumerate(doc["sections"], start=1):
                clean_sec = clean_text(sec_text)
                chunks.append(
                    {
                        "id": f"{doc_id}_str_{idx:02d}",
                        "doc_id": doc_id,
                        "title": doc["title"],
                        "section": clean_text(sec_title),
                        "text": clean_sec,
                        "strategy": self.name,
                    }
                )
        return chunks


class SemanticRecursiveChunker(BaseChunker):
    name = "semantic_recursive"

    def __init__(self, max_chunk_size: int = 320, min_chunk_size: int = 120):
        self.max_chunk_size = max_chunk_size
        self.min_chunk_size = min_chunk_size

    def chunk_documents(self, raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chunks = []
        for doc in raw_docs:
            doc_id = doc["doc_id"]
            for sec_idx, (sec_title, sec_text) in enumerate(doc["sections"], start=1):
                cleaned = clean_text(sec_text)
                # Split along sentence boundaries
                sentences = [
                    s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()
                ]

                curr_chunk = []
                curr_len = 0
                sub_idx = 1

                for s in sentences:
                    if (
                        curr_len + len(s) > self.max_chunk_size
                        and curr_len >= self.min_chunk_size
                    ):
                        c_text = " ".join(curr_chunk)
                        chunks.append(
                            {
                                "id": f"{doc_id}_sem_{sec_idx:02d}_{sub_idx:02d}",
                                "doc_id": doc_id,
                                "title": doc["title"],
                                "section": clean_text(sec_title),
                                "text": c_text,
                                "strategy": self.name,
                            }
                        )
                        sub_idx += 1
                        curr_chunk = [s]
                        curr_len = len(s)
                    else:
                        curr_chunk.append(s)
                        curr_len += len(s) + 1

                if curr_chunk:
                    c_text = " ".join(curr_chunk)
                    chunks.append(
                        {
                            "id": f"{doc_id}_sem_{sec_idx:02d}_{sub_idx:02d}",
                            "doc_id": doc_id,
                            "title": doc["title"],
                            "section": clean_text(sec_title),
                            "text": c_text,
                            "strategy": self.name,
                        }
                    )
        return chunks


BENCHMARK_QUERIES = [
    {
        "query": "Які часові межі активації резервів первинного регулювання FCR?",
        "target_doc_id": "doc01_entsoe_frequency",
    },
    {
        "query": "Які допустимі пороги швидкості зміни частоти RoCoF для інверторів?",
        "target_doc_id": "doc02_grid_code_inertia",
    },
    {
        "query": "Які фактори визначають динамічну пропускну здатність ЛЕП за IEEE 738?",
        "target_doc_id": "doc03_transmission_dlr",
    },
    {
        "query": "У чому полягає критерій надійності N-1 при відключенні лінії?",
        "target_doc_id": "doc04_n_minus_one_criterion",
    },
    {
        "query": "Які переваги має полуторна схема комутації ВРП підстанцій?",
        "target_doc_id": "doc05_substation_topologies",
    },
    {
        "query": "Яке діагностичне значення має поява ацетилену C2H2 в оливі трансформатора?",
        "target_doc_id": "doc06_dga_standards",
    },
    {
        "query": "Як геометрично визначаються зони дугових розрядів у трикутнику Дюваля?",
        "target_doc_id": "doc07_duval_triangle",
    },
    {
        "query": "Чому диференційний захист 87T блокується за другою гармонікою?",
        "target_doc_id": "doc08_transformer_protection",
    },
    {
        "query": "Як дистанційний захист 21 відбудовується від асинхронних хитань потужності?",
        "target_doc_id": "doc09_distance_protection",
    },
    {
        "query": "При якій частоті спрацьовує перша черга автоматичного розвантаження АЧР?",
        "target_doc_id": "doc10_aufls_frequency_shedding",
    },
]


def evaluate_chunking_strategies(
    model_name: str = "paraphrase-multilingual-MiniLM-L12-v2",
) -> dict[str, Any]:
    print(f"Loading embedding model: {model_name}...")
    model = SentenceTransformer(model_name)

    strategies = [
        FixedWindowChunker(chunk_size=250, overlap=50),
        StructuralChunker(),
        SemanticRecursiveChunker(max_chunk_size=320, min_chunk_size=120),
    ]

    query_texts = [q["query"] for q in BENCHMARK_QUERIES]
    q_embeddings = model.encode(query_texts, normalize_embeddings=True)

    raw_docs = load_all_kb_documents(Path("data/kb"))
    results = {}

    for strat in strategies:
        start_t = time.perf_counter()
        chunks = strat.chunk_documents(raw_docs)
        chunk_texts = [c["text"] for c in chunks]

        # Build index
        c_embeddings = model.encode(chunk_texts, normalize_embeddings=True)
        dim = c_embeddings.shape[1]

        # Inner Product for cosine similarity of normalized vectors
        index = faiss.IndexFlatIP(dim)
        index.add(c_embeddings.astype(np.float32))
        build_time = time.perf_counter() - start_t

        # Retrieve Top-5 for each query
        top_k = 5
        _D, I = index.search(q_embeddings.astype(np.float32), top_k)

        # Compute Recall@k and MRR
        hits_1 = 0
        hits_3 = 0
        hits_5 = 0
        reciprocal_ranks = []

        for q_idx, bench in enumerate(BENCHMARK_QUERIES):
            target = bench["target_doc_id"]
            retrieved_chunk_indices = I[q_idx]
            retrieved_doc_ids = [
                chunks[idx]["doc_id"] for idx in retrieved_chunk_indices
            ]

            # Find rank of target
            rank = None
            for r_pos, d_id in enumerate(retrieved_doc_ids, start=1):
                if d_id == target:
                    rank = r_pos
                    break

            if rank is not None:
                reciprocal_ranks.append(1.0 / rank)
                if rank == 1:
                    hits_1 += 1
                if rank <= 3:
                    hits_3 += 1
                if rank <= 5:
                    hits_5 += 1
            else:
                reciprocal_ranks.append(0.0)

        n_q = len(BENCHMARK_QUERIES)
        recall_at_1 = hits_1 / n_q
        recall_at_3 = hits_3 / n_q
        recall_at_5 = hits_5 / n_q
        mrr = float(np.mean(reciprocal_ranks))
        avg_chunk_len = float(np.mean([len(c["text"]) for c in chunks]))
        total_chunks = len(chunks)

        results[strat.name] = {
            "strategy": strat.name,
            "total_chunks": total_chunks,
            "avg_chars": round(avg_chunk_len, 1),
            "recall@1": round(recall_at_1, 3),
            "recall@3": round(recall_at_3, 3),
            "recall@5": round(recall_at_5, 3),
            "mrr": round(mrr, 3),
            "build_time_sec": round(build_time, 2),
        }
        print(
            f"[{strat.name}] Chunks: {total_chunks}, Avg Chars: {avg_chunk_len:.1f}, R@1: {recall_at_1:.2f}, R@5: {recall_at_5:.2f}, MRR: {mrr:.3f}"
        )

    return results


if __name__ == "__main__":
    import os

    res = evaluate_chunking_strategies()
    out_file = Path("docs/lab10/chunking_benchmark_results.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    print("Benchmark complete. Results saved to docs/lab10/chunking_benchmark_results.json")
    os._exit(0)
