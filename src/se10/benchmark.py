"""Run one offline embedding benchmark against the frozen SE 10 gold set."""

import argparse
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter

import faiss
import numpy as np
import sentence_transformers
import torch
from huggingface_hub import hf_hub_download

from src.retrieval.index import VectorIndexManager, load_corpus

MODELS = {
    "e5": (
        "intfloat/multilingual-e5-small",
        "614241f622f53c4eeff9890bdc4f31cfecc418b3",
        True,
    ),
    "multilingual-minilm": (
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
        False,
    ),
    "english-minilm": (
        "sentence-transformers/all-MiniLM-L6-v2",
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        False,
    ),
}
LANGUAGES = ("uk", "en")
TOP_K = 5
WARMUPS = 4
REPEATS = 3
SEED = 10
THREADS = 1


def load_gold(path: Path, corpus_ids: set[str]) -> list[dict]:
    gold = load_corpus(path)
    if len(gold) < 30 or len({row["id"] for row in gold}) != len(gold):
        raise ValueError("Expected at least 30 distinct gold query IDs")
    for row in gold:
        labels = row["relevant_chunks"]
        if not labels or len(set(labels)) != len(labels) or set(labels) - corpus_ids:
            raise ValueError(f"Empty, duplicate, or unknown gold labels: {row['id']}")
    for lang in LANGUAGES:
        queries = [row[lang].strip() for row in gold]
        if not all(queries) or len(set(queries)) != len(queries):
            raise ValueError(f"Empty or duplicate query text: {lang}")
    return gold


def summarize(rows: list[dict]) -> dict:
    latencies = [ms for row in rows for ms in row["latency_ms"]]
    return {
        "query_count": len(rows),
        "recall_at_5": mean(row["recall_at_5"] for row in rows),
        "mrr": mean(row["reciprocal_rank"] for row in rows),
        "latency_median_ms": median(latencies),
        "latency_p95_ms": float(np.percentile(latencies, 95)),
    }


def run(model_key: str, corpus_path: Path, gold_path: Path) -> dict:
    model_id, revision, is_e5 = MODELS[model_key]
    corpus = load_corpus(corpus_path)
    corpus_ids = {chunk["id"] for chunk in corpus}
    if len(corpus_ids) != len(corpus) or len(corpus) < TOP_K:
        raise ValueError("Expected unique corpus IDs and at least five passages")
    gold = load_gold(gold_path, corpus_ids)

    torch.set_num_threads(THREADS)
    faiss.omp_set_num_threads(THREADS)
    weights = Path(
        hf_hub_download(
            repo_id=model_id,
            filename="model.safetensors",
            revision=revision,
            local_files_only=True,
        )
    )
    # On this small corpus, search at the same depth for both top-5 and MRR.
    index = VectorIndexManager(str(weights.parent), is_e5=is_e5, ef_search=len(corpus))
    build_seconds = index.add_documents(corpus)
    for row in gold[:WARMUPS]:
        index.search(row["uk"], top_k=TOP_K)

    rows = []
    for row in gold:
        for lang in LANGUAGES:
            rows.append(
                {
                    "id": row["id"],
                    "category": row["category"],
                    "language": lang,
                    "query": row[lang],
                    "latency_ms": [],
                }
            )
    rng = np.random.default_rng(SEED)
    for _ in range(REPEATS):
        for i in rng.permutation(len(rows)):
            row = rows[i]
            start = perf_counter()
            index.search(row["query"], top_k=TOP_K)
            row["latency_ms"].append((perf_counter() - start) * 1000)

    for row in rows:
        top_five, _, _ = index.search(row["query"], top_k=TOP_K)
        row["top_5"] = [chunk["id"] for chunk in top_five]

    labels_by_id = {row["id"]: row["relevant_chunks"] for row in gold}
    for row in rows:
        gold_ids = labels_by_id[row["id"]]
        full, _, _ = index.search(row["query"], top_k=len(corpus))
        ranks = {chunk["id"]: rank for rank, chunk in enumerate(full, start=1)}
        if set(ranks) != corpus_ids or list(ranks)[:TOP_K] != row["top_5"]:
            raise RuntimeError(
                f"Full ranking incomplete or inconsistent for {row['id']}"
            )
        gold_ranks = {chunk_id: ranks[chunk_id] for chunk_id in gold_ids}
        row["gold_ranks"] = gold_ranks
        row["recall_at_5"] = len(set(row["top_5"]).intersection(gold_ids)) / len(
            gold_ids
        )
        row["reciprocal_rank"] = 1 / min(gold_ranks.values())
    by_language = {
        lang: summarize([row for row in rows if row["language"] == lang])
        for lang in LANGUAGES
    }
    return {
        "model": model_id,
        "revision": revision,
        "model_weight_bytes": weights.stat().st_size,
        "environment": {
            "platform": platform.platform(),
            "device": str(index.model.device),
            "threads": THREADS,
            "torch": torch.__version__,
            "faiss": faiss.__version__,
            "sentence_transformers": sentence_transformers.__version__,
        },
        "corpus_sha256": hashlib.sha256(corpus_path.read_bytes()).hexdigest(),
        "gold_sha256": hashlib.sha256(gold_path.read_bytes()).hexdigest(),
        "corpus_size": len(corpus),
        "intents_by_category": dict(Counter(row["category"] for row in gold)),
        "index": {
            "dimension": index.dim,
            "max_sequence_length": index.model.max_seq_length,
            "M": index.M,
            "ef_construction": index.ef_construction,
            "ef_search": index.ef_search,
            "serialized_bytes": faiss.serialize_index(index.index).nbytes,
            "build_seconds": build_seconds,
        },
        "timing": {"warmups": WARMUPS, "repeats": REPEATS, "shuffle_seed": SEED},
        "overall": summarize(rows),
        "by_language": by_language,
        "en_minus_uk": {
            metric: by_language["en"][metric] - by_language["uk"][metric]
            for metric in ("recall_at_5", "mrr")
        },
        "queries": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    parser.add_argument("--gold", type=Path, default=Path("data/se10/gold.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.model, args.corpus, args.gold)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as directory:
        temporary = Path(directory) / args.output.name
        temporary.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temporary.replace(args.output)


if __name__ == "__main__":
    main()
