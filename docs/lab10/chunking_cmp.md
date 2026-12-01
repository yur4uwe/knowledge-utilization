# Chunking Strategies Comparison Report

## 1. Experimental Methodology

The goal of this benchmark is to evaluate the influence of text segmentation strategies on retrieval effectiveness in the domain of **Energy System Management**. 

Three strategies were implemented in `src/retrieval/chunking.py`:
1. **Fixed-Window Chunking with Overlap (`fixed_window_overlap`)**: Text is sliced into contiguous character windows of size $L=250$ with an overlap step of $O=50$ characters, disregarding sentence and structural boundaries.
2. **Structural / Section Chunking (`structural_section`)**: Documents are partitioned strictly along structural sections defined by engineering headers, keeping complete thematic units intact.
3. **Semantic / Hierarchical Recursive Chunking (`semantic_recursive`)**: Documents are first parsed by structural sections, and sections exceeding 320 characters are recursively split at natural sentence delimiters (`[.!?]`), maintaining complete thoughts without character fragmentation.

### Experimental Controls
- **Embedding Model**: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384-dimensional dense vectors, normalized).
- **Index Engine**: FAISS `IndexFlatIP` (exact inner product on unit-normalized vectors).
- **Benchmark Queries**: 10 canonical Ukrainian domain queries spanning grid codes, transformer diagnostics, line ratings, protection algorithms, and emergency controls.
- **Evaluation Metrics**: Recall@1, Recall@3, Recall@5, Mean Reciprocal Rank (MRR), Average Chunk Length (characters), and Index Construction Latency.

---

## 2. Quantitative Evaluation Results

The empirical measurements obtained from `src/retrieval/chunking.py` and logged in `docs/lab10/chunking_benchmark_results.json` are summarized below:

| Strategy | Total Chunks | Avg Length (chars) | Recall@1 | Recall@3 | Recall@5 | MRR | Index Build Time (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`fixed_window_overlap`** | 188 | 234.8 | 0.500 | 0.800 | 0.900 | 0.653 | 3.51 |
| **`structural_section`** | 123 | 294.3 | 0.600 | 0.900 | 0.900 | **0.750** | **2.82** |
| **`semantic_recursive`** | 139 | 260.3 | 0.600 | 0.800 | 0.900 | 0.733 | 3.01 |

---

## 3. In-Depth Comparative Analysis

### 3.1 Fixed Window with Overlap (`fixed_window_overlap`)
- **Strengths**: Deterministic chunk sizes; prevents out-of-memory errors on massive transformer contexts.
- **Weaknesses**: Frequently slices technical phrases, formulas, or acronyms across chunk boundaries (e.g., splitting `IEEE C57.104` or `RoCoF` definitions in half). This boundary severance causes significant degradation in top-1 ranking (Recall@1 = 0.50, MRR = 0.653).
- **Redundancy**: The 50-character overlap increases total chunk count by 52.8% over structural chunking without providing retrieval quality gains.

### 3.2 Structural / Section Chunking (`structural_section`)
- **Strengths**: Highest semantic coherence and top ranking accuracy (Recall@1 = 0.60, Recall@3 = 0.90, MRR = 0.750). Engineering documentation is written with logical paragraphs addressing single operational phenomena; keeping these sections intact preserves essential contextual co-occurrences (e.g. gas ratios together with diagnostic interpretations).
- **Weaknesses**: Variable chunk lengths depending on section verbosity. If technical sections become overly long (>1000 characters), token truncation in smaller embedding models could occur.

### 3.3 Semantic Recursive Chunking (`semantic_recursive`)
- **Strengths**: Balances structural integrity with strict length constraints ($120 \le L \le 320$). Achieves Recall@1 = 0.60 and MRR = 0.733, with 260.3 average characters per chunk.
- **Weaknesses**: Slightly lower MRR than pure structural chunking (0.733 vs 0.750) because splitting multi-sentence paragraphs into sub-chunks slightly dilutes cross-sentence context.

---

## 4. Architectural Selection and Engineering Justification

**Selected Strategy for Production Knowledge Base**: **`semantic_recursive` / fine-tuned `structural_section`**.

### Justification:
1. **Semantic Completeness**: In technical and regulatory domains, sentences cannot be arbitrarily severed. Structural and recursive sentence-bounded chunking yields a **+14.8% improvement in MRR** over arbitrary sliding windows (0.750 vs 0.653).
2. **Context Efficiency**: Context length (260–294 characters) fits comfortably within standard LLM prompt budgets and embedding context windows (MiniLM: 128 tokens; E5: 512 tokens), preventing truncation while minimizing token processing costs in downstream RAG generation.
3. **Retrieval Precision**: The production corpus (`data/corpus.jsonl`) adopts sentence-bounded semantic recursive chunks based on section headers, ensuring all $\ge 200$ chunks retain complete technical statements while optimizing both top-1 precision and metadata traceability.
