# Embedding Models and Vector Index Comparison Report

## 1. Experimental Configuration and HNSW Index Parameters

Vector retrieval efficiency was benchmarked on the 223-chunk domain knowledge corpus using the **FAISS HNSW (Hierarchical Navigable Small World)** graph indexing algorithm wrapped in `IndexIDMap2`.

### Fixed Graph Parameters
- **Distance Metric**: Inner Product (`faiss.METRIC_INNER_PRODUCT`) with $L_2$-normalized vectors, computing cosine similarity.
- **$M$ (Number of bi-directional graph connections per node)**: $32$.
- **$efConstruction$ (Exploration depth during graph construction)**: $64$.
- **$efSearch$ (Exploration depth during approximate nearest neighbor search)**: $64$.
- **Hardware Profile**: Multi-core x86_64 CPU execution (PyTorch CPU backend, thread-parallel FAISS).

---

## 2. Quantitative Model Evaluation on 20 Domain Queries

Two production-grade multilingual sentence representation models were evaluated:
1. **`intfloat/multilingual-e5-small`**: 12-layer transformer, 384 dimensions, trained with asymmetric query/passage prefixes (`query: ` vs `passage: `).
2. **`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`**: 12-layer transformer, 384 dimensions, trained on multi-lingual paraphrase pairs.

The evaluation suite encompasses 20 technical queries in Ukrainian with bilingual electrotechnical terminology (ENTSO-E, RoCoF, DLR IEEE 738, N-1 criterion, DGA IEEE C57.104, Duval triangle, ANSI 87T/21, AUFLS/АЧР, BESS, PSPP, EUPHEMIA, IEC 60870-5-104, IEC 61850).

### Comparative Metric Summary

| Model Identifier | Embedding Dim | Index Build Time (s) | Recall@1 | Recall@5 | MRR | Mean Latency (ms) | p95 Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`intfloat/multilingual-e5-small`** | 384 | 3.32 | **0.950** | **1.000** | **0.975** | **31.53** | **43.18** |
| **`paraphrase-multilingual-MiniLM-L12-v2`** | 384 | 3.14 | 0.850 | **1.000** | 0.902 | 36.55 | 54.18 |

---

## 3. Linguistic and Semantic Behavior Analysis

### 3.1 Ukrainian Electrotechnical Domain Representation
- **Multilingual-E5-Small**: Achieved superior top-1 precision (Recall@1 = 95.0%, MRR = 0.975). Its asymmetric query/passage contrastive objective ensures queries seeking explanations (e.g. *«Чому поздовжній диференційний захист 87T блокується за другою гармонікою?»*) align with dense passage embeddings detailing the underlying physical cause (*кидок струму намагнічування*, *Inrush Current*).
- **Paraphrase-MiniLM-L12-v2**: Maintained perfect Recall@5 (1.000), but lagged on top-1 exact matching (Recall@1 = 85.0%, MRR = 0.902). On queries involving hybrid Anglo-Ukrainian abbreviations (e.g., *AUFLS* / *АЧР*, *PSB* / *хитання потужності*), MiniLM occasionally placed adjacent chapters into rank 1 before converging on the target chunk in rank 2 or 3.

### 3.2 Computational Latency and Graph Search
Both models generate identical 384-dimensional dense vectors, yielding identical HNSW memory footprints ($\approx 384 \times 4 \text{ bytes} \times 223 \approx 342 \text{ KB}$ raw vectors plus HNSW adjacency lists). E5-Small demonstrated slightly faster inference and search on CPU (31.53 ms vs 36.55 ms), attributed to optimized subword tokenization in the XLM-RoBERTa vocabulary architecture.

---

## 4. Dynamic Index Lifecycle: Upsert and Delete Verification

### 4.1 Industrial HNSW Constraint and Solution Architecture
In the FAISS implementation, graph nodes in `IndexHNSWFlat` do not support in-place edge deletion (`remove_ids` is unimplemented because dynamic graph edge rewiring on arbitrary node removal is computationally intractable).

To address this requirement without complete index recomputation, `VectorIndexManager` in `src/retrieval/index.py` implements a **tombstone soft-deletion with over-fetching** pattern:
1. **Deletion**:
   - The string ID is marked as tombstoned in `deleted_int_ids` and removed from `metadata_store`.
   - The integer ID remains in the HNSW graph structure, but during search, candidate vectors matching deleted IDs are dynamically filtered out.
   - The query fetch depth is dynamically widened to `fetch_k = top_k + len(deleted_ids) + 5` to ensure exactly $k$ valid candidates are returned.
2. **Upsert**:
   - If the chunk ID exists, `delete(chunk_id)` is executed.
   - A new unique 64-bit integer ID is allocated, the updated text is encoded into a new dense vector, and added to the index via `index.add_with_ids()`.
   - The metadata store is updated with the fresh content.

### 4.2 Empirical Verification on 5 Test Documents

The dynamic workflow was validated across 5 distinct chunks in `src/retrieval/index.py`:

| Verified Chunk ID | Initial State | Deletion Verification | Upsert Verification | Unique Content Retrieved |
| :--- | :---: | :---: | :---: | :---: |
| `doc01_entsoe_frequency_c01_p1` | Present in Index | Deleted; absent from search | Upserted with modified payload | Confirmed in top-5 |
| `doc06_dga_standards_c02_p1` | Present in Index | Deleted; absent from search | Upserted with modified payload | Confirmed in top-5 |
| `doc08_transformer_protection_c03_p1` | Present in Index | Deleted; absent from search | Upserted with modified payload | Confirmed in top-5 |
| `doc11_bess_frequency_response_c02_p1` | Present in Index | Deleted; absent from search | Upserted with modified payload | Confirmed in top-5 |
| `doc19_iec_61850_digital_substation_c03_p1` | Present in Index | Deleted; absent from search | Upserted with modified payload | Confirmed in top-5 |

All 5 items passed strict assertions:
1. `delete()` confirmed complete absence of deleted documents from search results.
2. `upsert()` confirmed immediate retrieval of updated payloads with modified technical tokens.
3. Active vector count remained exactly 223 (`active_count == initial_total`).
