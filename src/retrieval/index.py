"""
Vector Indexing & Embedding Model Comparison for Lab 10.
Implements:
- FAISS HNSW index (IndexHNSWFlat + IndexIDMap2)
- Evaluation of 2 models:
  1. intfloat/multilingual-e5-small
  2. sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
- Benchmark on 20 domain queries measuring Recall@1, Recall@5, MRR, and Latency
- Dynamic Upsert and Delete workflow verified on 5 test items.
"""

import json
import os
import time
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# 20 Canonical Evaluation Queries for Result 3
BENCHMARK_20_QUERIES = [
    {
        "query": "Які часові нормативи активації резервів первинного регулювання FCR?",
        "target_doc_id": "doc01_entsoe_frequency",
    },
    {
        "query": "Які допустимі пороги швидкості зміни частоти RoCoF для інверторних електростанцій?",
        "target_doc_id": "doc02_grid_code_inertia",
    },
    {
        "query": "Які фактори визначають тепловий баланс проводу ЛЕП за стандартом IEEE 738?",
        "target_doc_id": "doc03_transmission_dlr",
    },
    {
        "query": "У чому полягає критерій надійності N-1 при аварійному відключенні елемента?",
        "target_doc_id": "doc04_n_minus_one_criterion",
    },
    {
        "query": "Які переваги полуторної схеми комутації розподільчих пристроїв 330-750 кВ?",
        "target_doc_id": "doc05_substation_topologies",
    },
    {
        "query": "Яке діагностичне значення має поява ацетилену C2H2 в ізоляційній оливі трансформатора?",
        "target_doc_id": "doc06_dga_standards",
    },
    {
        "query": "Як геометрично визначаються зони дефектів у трикутнику Дюваля 1?",
        "target_doc_id": "doc07_duval_triangle",
    },
    {
        "query": "Чому поздовжній диференційний захист 87T блокується за другою гармонікою?",
        "target_doc_id": "doc08_transformer_protection",
    },
    {
        "query": "Як дистанційний захист 21 виявляє асинхронні хитання потужності за допомогою PSB?",
        "target_doc_id": "doc09_distance_protection",
    },
    {
        "query": "При якій частоті спрацьовує перша черга автоматичного розвантаження АЧР-1?",
        "target_doc_id": "doc10_aufls_frequency_shedding",
    },
    {
        "query": "Яка швидкодія промислових накопичувачів BESS при наданні резерву FFR?",
        "target_doc_id": "doc11_bess_frequency_response",
    },
    {
        "query": "Які обмеження швидкості набору потужності мають гідроагрегати ГАЕС у насосному режимі?",
        "target_doc_id": "doc12_pumped_hydro_dispatch",
    },
    {
        "query": "Які методи прогнозування сонячної генерації використовуються для горизонту day-ahead?",
        "target_doc_id": "doc13_solar_forecasting",
    },
    {
        "query": "Як технологія Wake Steering зменшує аеродинамічний слід вітропарку?",
        "target_doc_id": "doc14_wind_curtailment",
    },
    {
        "query": "Які переваги мають перетворювачі напруги VSC-HVDC при чорному пуску Black Start?",
        "target_doc_id": "doc15_hvdc_interconnectors",
    },
    {
        "query": "Як алгоритм EUPHEMIA розраховує зональні ціни та ринковий розщеп Market Splitting?",
        "target_doc_id": "doc16_market_coupling_euphemia",
    },
    {
        "query": "У чому різниця між одноставочною та двоставочною моделлю ціноутворення небалансів?",
        "target_doc_id": "doc17_imbalance_settlement",
    },
    {
        "query": "Які механізми кібербезпеки застосовуються для протоколу IEC 60870-5-104 за IEC 62351?",
        "target_doc_id": "doc18_scada_telemetry_protocols",
    },
    {
        "query": "Які вимоги до часу затримки передачі повідомлень GOOSE та Sampled Values за IEC 61850?",
        "target_doc_id": "doc19_iec_61850_digital_substation",
    },
    {
        "query": "Які першочергові електростанції Black Start піднімаються при повному системному блекауті?",
        "target_doc_id": "doc20_black_start_procedures",
    },
]


class VectorIndexManager:
    """
    Manages FAISS HNSW Index with dynamic ID mapping and soft-deletion/tombstoning
    for industrial upsert/delete operations where HNSW graphs don't permit in-place edge rewiring.
    """

    def __init__(
        self,
        model_name: str,
        is_e5: bool = False,
        M: int = 32,
        ef_construction: int = 64,
        ef_search: int = 64,
    ):
        self.model_name = model_name
        self.is_e5 = is_e5
        self.M = M
        self.ef_construction = ef_construction
        self.ef_search = ef_search

        print(f"Loading embedding model: {model_name}...")
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_embedding_dimension()

        # Build HNSW index wrapped in IDMap2
        self.hnsw_index = faiss.IndexHNSWFlat(
            self.dim, self.M, faiss.METRIC_INNER_PRODUCT
        )
        self.hnsw_index.hnsw.efConstruction = self.ef_construction
        self.hnsw_index.hnsw.efSearch = self.ef_search
        self.index = faiss.IndexIDMap2(self.hnsw_index)

        self.str_to_int_id: dict[str, int] = {}
        self.int_to_str_id: dict[int, str] = {}
        self.deleted_int_ids = set()
        self.metadata_store: dict[str, dict[str, Any]] = {}
        self.next_int_id = 1

    def _format_text(self, text: str, is_query: bool = False) -> str:
        if self.is_e5:
            prefix = "query: " if is_query else "passage: "
            return prefix + text
        return text

    def add_documents(self, documents: list[dict[str, Any]]) -> float:
        """Adds a batch of documents, returns elapsed indexing time in seconds."""
        start_t = time.perf_counter()
        texts = [self._format_text(d["text"], is_query=False) for d in documents]
        embeddings = self.model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        )

        int_ids = []
        for d in documents:
            s_id = d["id"]
            i_id = self.next_int_id
            self.next_int_id += 1
            self.str_to_int_id[s_id] = i_id
            self.int_to_str_id[i_id] = s_id
            int_ids.append(i_id)
            self.metadata_store[s_id] = d

        ids_array = np.array(int_ids, dtype=np.int64)
        self.index.add_with_ids(embeddings.astype(np.float32), ids_array)
        elapsed = time.perf_counter() - start_t
        return elapsed

    def search(
        self, query: str, top_k: int = 5
    ) -> tuple[list[dict[str, Any]], list[float], float]:
        """Searches index with tombstone filtering, returns (results, scores, latency_ms)."""
        start_t = time.perf_counter()
        q_text = self._format_text(query, is_query=True)
        q_emb = self.model.encode(
            [q_text], normalize_embeddings=True, show_progress_bar=False
        )

        # Retrieve extra candidates to account for tombstoned vectors
        fetch_k = min(top_k + len(self.deleted_int_ids) + 5, self.index.ntotal)
        D, I = self.index.search(q_emb.astype(np.float32), fetch_k)
        latency_ms = (time.perf_counter() - start_t) * 1000.0

        results = []
        scores = []
        for dist, int_id in zip(D[0], I[0]):
            if int_id == -1 or int_id in self.deleted_int_ids:
                continue
            str_id = self.int_to_str_id.get(int(int_id))
            if str_id and str_id in self.metadata_store:
                results.append(self.metadata_store[str_id])
                scores.append(float(dist))
                if len(results) >= top_k:
                    break

        return results, scores, latency_ms

    def delete(self, chunk_id: str) -> bool:
        """Tombstones chunk from index and removes from active metadata store."""
        if chunk_id not in self.str_to_int_id:
            return False
        int_id = self.str_to_int_id[chunk_id]
        self.deleted_int_ids.add(int_id)
        del self.str_to_int_id[chunk_id]
        del self.int_to_str_id[int_id]
        if chunk_id in self.metadata_store:
            del self.metadata_store[chunk_id]
        return True

    def upsert(self, chunk: dict[str, Any]) -> None:
        """Upserts chunk: deletes existing instance if present, then re-adds with fresh embedding."""
        chunk_id = chunk["id"]
        if chunk_id in self.str_to_int_id:
            self.delete(chunk_id)
        self.add_documents([chunk])

    @property
    def active_count(self) -> int:
        return self.index.ntotal - len(self.deleted_int_ids)


def load_corpus(corpus_path: Path) -> list[dict[str, Any]]:
    chunks = []
    with open(corpus_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                chunks.append(json.loads(line))
    return chunks


def evaluate_models_on_corpus():
    corpus_file = Path("data/corpus.jsonl")
    corpus = load_corpus(corpus_file)
    print(f"Loaded {len(corpus)} corpus chunks for indexing.")

    models_config = [
        {
            "name": "intfloat/multilingual-e5-small",
            "is_e5": True,
            "label": "Multilingual-E5-Small",
        },
        {
            "name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            "is_e5": False,
            "label": "Paraphrase-MiniLM-L12-v2",
        },
    ]

    benchmark_summary = {}

    for cfg in models_config:
        model_name = cfg["name"]
        is_e5 = cfg["is_e5"]
        label = cfg["label"]

        print("\n==========================================")
        print(f"Evaluating Model: {label} ({model_name})")
        print("==========================================")

        manager = VectorIndexManager(
            model_name=model_name, is_e5=is_e5, M=32, ef_construction=64, ef_search=64
        )
        build_time = manager.add_documents(corpus)
        print(
            f"Index built in {build_time:.2f} seconds. Total vectors: {manager.index.ntotal}"
        )

        hits_1 = 0
        hits_5 = 0
        reciprocal_ranks = []
        latencies = []

        for q_obj in BENCHMARK_20_QUERIES:
            q_text = q_obj["query"]
            target = q_obj["target_doc_id"]

            res, scores, lat = manager.search(q_text, top_k=5)
            latencies.append(lat)

            retrieved_doc_ids = [r["doc_id"] for r in res]
            rank = None
            for idx, d_id in enumerate(retrieved_doc_ids, start=1):
                if d_id == target:
                    rank = idx
                    break

            if rank is not None:
                reciprocal_ranks.append(1.0 / rank)
                if rank == 1:
                    hits_1 += 1
                if rank <= 5:
                    hits_5 += 1
            else:
                reciprocal_ranks.append(0.0)

        n_q = len(BENCHMARK_20_QUERIES)
        r1 = hits_1 / n_q
        r5 = hits_5 / n_q
        mrr = float(np.mean(reciprocal_ranks))
        avg_lat = float(np.mean(latencies))
        p95_lat = float(np.percentile(latencies, 95))

        print(f"Results for {label}:")
        print(f"  Recall@1: {r1:.3f}")
        print(f"  Recall@5: {r5:.3f}")
        print(f"  MRR:      {mrr:.3f}")
        print(f"  Avg Lat:  {avg_lat:.2f} ms (p95: {p95_lat:.2f} ms)")

        benchmark_summary[label] = {
            "model_name": model_name,
            "dimensions": manager.dim,
            "hnsw_M": manager.M,
            "hnsw_efSearch": manager.ef_search,
            "hnsw_efConstruction": manager.ef_construction,
            "build_time_sec": round(build_time, 2),
            "recall@1": round(r1, 3),
            "recall@5": round(r5, 3),
            "mrr": round(mrr, 3),
            "avg_latency_ms": round(avg_lat, 2),
            "p95_latency_ms": round(p95_lat, 2),
        }

    # Verify Dynamic Upsert and Delete on 5 items using E5 manager
    print("\n==========================================")
    print("Verifying Dynamic Upsert and Delete on 5 Chunks")
    print("==========================================")

    test_manager = VectorIndexManager(
        model_name="intfloat/multilingual-e5-small",
        is_e5=True,
        M=32,
        ef_construction=64,
        ef_search=64,
    )
    test_manager.add_documents(corpus)
    initial_total = test_manager.index.ntotal

    # Select 5 specific chunks to test
    target_test_ids = [
        "doc01_entsoe_frequency_c01_p1",
        "doc06_dga_standards_c02_p1",
        "doc08_transformer_protection_c03_p1",
        "doc11_bess_frequency_response_c02_p1",
        "doc19_iec_61850_digital_substation_c03_p1",
    ]

    upsert_delete_log = []

    for c_id in target_test_ids:
        # 1. Verify existence
        assert c_id in test_manager.str_to_int_id, f"Target chunk {c_id} not in index!"
        orig_chunk = dict(test_manager.metadata_store[c_id])
        orig_text = orig_chunk["text"]

        # 2. Test deletion
        del_ok = test_manager.delete(c_id)
        assert del_ok, f"Failed to delete {c_id}"
        assert c_id not in test_manager.str_to_int_id
        assert c_id not in test_manager.metadata_store

        # Search with original text; verify deleted chunk is not top-1
        res, _, _ = test_manager.search(orig_text[:50], top_k=5)
        retrieved_ids = [r["id"] for r in res]
        assert c_id not in retrieved_ids, (
            f"Deleted chunk {c_id} still returned in search!"
        )

        # 3. Test upsert with modified technical marker
        unique_token = f"Оновлена інженерна специфікація захисту {c_id}"
        modified_chunk = dict(orig_chunk)
        modified_chunk["text"] = f"{unique_token}: {orig_text}"
        test_manager.upsert(modified_chunk)

        # 4. Verify retrieval of updated content in top-k
        res_after, _, _ = test_manager.search(unique_token, top_k=5)
        retrieved_after_ids = [r["id"] for r in res_after]
        assert c_id in retrieved_after_ids, (
            f"Upserted chunk {c_id} not found in top-5 after upsert!"
        )
        # Verify the content is the updated one
        updated_item = [r for r in res_after if r["id"] == c_id][0]
        assert unique_token in updated_item["text"], (
            "Retrieved chunk did not contain updated text!"
        )

        upsert_delete_log.append(
            {
                "chunk_id": c_id,
                "status_deleted": True,
                "status_upserted": True,
                "verified_unique_token": unique_token,
            }
        )
        print(f"Verified deletion and upsert for: {c_id}")

    assert test_manager.active_count == initial_total, (
        f"Active count mismatch: {test_manager.active_count} vs {initial_total}"
    )
    print(
        f"All 5 chunks successfully verified for dynamic upsert and delete workflow. Active count: {test_manager.active_count}"
    )

    output_res = {
        "benchmark_summary": benchmark_summary,
        "upsert_delete_verification": upsert_delete_log,
    }

    out_file = Path("docs/lab10/embeddings_benchmark_results.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(output_res, f, indent=2, ensure_ascii=False)
    print(f"Benchmark results successfully written to {out_file}")


if __name__ == "__main__":
    evaluate_models_on_corpus()
    os._exit(0)
