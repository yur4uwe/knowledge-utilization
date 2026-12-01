# Knowledge Repositories and Knowledge Utilization (Domain Knowledge Hub)

## Domain Overview

- **Economy Sector:** Energy
- **Thematic Area:** Energy System Management
- **Aim:** Gathering data on energy resources and flows
- **Short Description:** Modeling energy systems for resource planning, balancing, and optimization.

---

## Repository Architecture and Workflow

This repository serves as the central **Domain Knowledge Hub**, accumulating knowledge engineering assets, data pipelines, and validation systems across assignments.

### Git Branching Model
- `main`: Stable mainline branch containing verified and merged Hub infrastructure and baseline assets.
- `labXX`: Assignment-specific branches (e.g. `lab08`, `lab09`) created from `main`. Specific lab deliverables and evaluation criteria are developed and validated within their respective branches before being merged into main.

Lab branch cannot be deleted as it represents the definitive version of the assignment.

### Standard Directory Structure

- `src/`: Python implementation, including the API, agent, recommender, and data pipelines.
- `data/`: Reference documents, benchmark inputs, and generated datasets.
- `infra/`: Docker Compose, SQL, graph imports, queries, and validation schemas.
- `docs/labNN/`: Lab design notes, evaluation summaries, and supporting evidence.
- `docs/reports/`, `docs/instructions/`: Local course materials ignored by Git.
- `scripts/`, `tests/`: Project commands and automated checks.
- `docs/verification/claims/`: Claims verification matrix (`claims.csv`) tracking extracted or generated statements across verification levels (V1–V4).
- `docs/llm_log/`: Verifiable audit logs for GenAI interactions (model, temperature, seed, prompt, output, human decisions).

---

## Python Environment Management with `uv`

The project uses [`uv`](https://docs.astral.sh/uv/)

### Prerequisites
- Python `>= 3.12`
- `uv` installed (regrettably, via `curl -LsSf https://astral.sh/uv/install.sh | sh` or system package manager)

### Quickstart

1. **Clone the repository and enter the directory:**
```bash
git clone https://github.com/yur4uwe/knowledge-utilization kms
cd kms
```

2. **Synchronize environment and install dependencies:**
`uv` automatically manages the virtual environment in `.venv/` and installs all locked dependencies:
```bash
uv sync
```

3. **Run scripts and tools:**
Execute scripts directly inside the managed environment without manual activation:
```bash
uv run python <script_path.py>
uv run pytest
```

4. **Adding new dependencies:**
To add runtime or development dependencies:
```bash
# Add runtime package
uv add <package_name>

# Add development package
uv add --dev <package_name>
```

5. **Updating dependencies:**
```bash
uv lock --upgrade
uv sync
```

---

## Claims Management

CLI tool for managing claims in the `docs/verification/claims/claims.csv` file. Please refer to `docs/verification/claim.bash --help` for further documentation and usage.
Claims must ONLY be managed via the CLI tool.

---

## Environment and Secrets Management

Configuration parameters and API credentials must be managed via local environment variables.

1. **Set up local environment file:**
```bash
cp .env.example .env
```
2. **Configure local values in `.env`:**
   Populate necessary endpoints (e.g., SPARQL triplestore endpoints, database connections) and LLM API keys.

> **Security Notice:** `.env` is ignored by version control. Never commit API keys, passwords, or sensitive infrastructure credentials to the repository.

---

## LLM-as-an-Expert Protocol

When utilizing LLM assistants for drafts, schema design, or queries:
1. **Audit Logs:** Log all prompt/response sessions into `docs/llm_log/` including model identifier, temperature, and random seed.
2. **Claims Verification:** Record candidate assertions in `docs/verification/claims/claims.csv` specifying:
   - Claim text and type (fact, rule, hypothesis).
   - Source provenance.
   - Verification level (V1: citation check, V2: schema/syntax execution, V3: expert review, V4: benchmark metric).
   - Validation status (`verified`, `rejected`, `pending`).

---

## Lab 09: Knowledge Graph in Neo4j (Execution Pipeline)

All pipeline stages are implemented as standalone Python scripts in `src/` and `tests/`:

### 1. Launch Neo4j 5.x Container (Docker / Rancher Desktop)
```bash
docker run -d --name neo4j-lab09 \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/password123 \
  -e NEO4J_PLUGINS='["graph-data-science", "apoc"]' \
  -e NEO4J_dbms_security_procedures_unrestricted=gds.*,apoc.* \
  -e NEO4J_dbms_security_procedures_allowlist=gds.*,apoc.* \
  -e NEO4J_server_directories_import=/import \
  -v $(pwd)/data:/import:ro \
  neo4j:5
```

### 2. Pipeline Scripts in Repository
| Script Path | Description | Output Artifacts |
| :--- | :--- | :--- |
| `src/graph/generate_data.py` | Extracts all 26 entities from `data/kb.ttl` and supplements with Ukrainian grid topology | `data/nodes.csv`, `data/relationships.csv` |
| `src/graph/run_import.py` | Applies constraints & indexes, imports data idempotently via `MERGE`, tests violation | Database state, constraint validation test |
| `src/graph/run_queries.py` | Executes all 10 Cypher queries (CQ1–CQ8 + 2 Impact Analysis queries) | `docs/lab09/cypher_execution_results.json` |
| `src/graph/run_gds.py` | Runs GDS PageRank & Louvain, writes properties to nodes, profiles queries | `docs/lab09/gds_profile_data.json` |
| `src/graph/verify_graph.py` | Health check utility: verifies connection, counts, constraints, indexes, GDS properties | CLI verification report |
| `tests/eval_t2c.py` | Evaluates Text-to-Cypher pipeline with read-only, schema, and limit guardrails | `docs/lab09/t2c_eval_summary.json` |

### 3. Execution Commands
```bash
# Generate normalized CSV datasets from ontology:
uv run python src/graph/generate_data.py

# Import into Neo4j and verify constraints & idempotency:
uv run python src/graph/run_import.py

# Execute analytical Cypher queries to competency questions:
uv run python src/graph/run_queries.py

# Execute Graph Data Science algorithms (PageRank, Louvain) & profiling:
uv run python src/graph/run_gds.py

# Run health check and graph integrity verification:
uv run python src/graph/verify_graph.py

# Run Text-to-Cypher test suite:
uv run pytest tests/eval_t2c.py -v
```

---

## Lab 10: Vector Storage and Semantic Search

Reproducing Lab 10 deliverables from scratch:

```bash
# 1. Synchronize dependencies (FAISS, SentenceTransformers, Rank-BM25, PyTorch CPU)
uv sync

# 2. Generate and normalize domain corpus (>= 200 chunks, 30 documents)
uv run python src/retrieval/corpus.py

# 3. Benchmark chunking strategies (Fixed window, Structural, Semantic Recursive)
uv run python src/retrieval/chunking.py

# 4. Benchmark FAISS HNSW vector indexing, embeddings (E5 vs MiniLM), and verify dynamic upsert/delete
uv run python src/retrieval/index.py

# 5. Execute hybrid search (BM25 + Dense + RRF k=60), metadata pre-filtering, and case studies
uv run python src/retrieval/hybrid.py

# 6. Evaluate gold standard (40 queries across 4 categories), calculate Cohen's Kappa and IR metrics
uv run python src/evaluation/evaluate_gold.py

# 7. Compile report to OpenDocument format (.odt)
./docs/reports/build.sh docs/reports/labs/lw10.md docs/reports/output/lw10.odt --overwrite
```

---

## Lab 12: OLAP Cube Based on Taxonomy

Reproducing Lab 12 deliverables from scratch:

```bash
# 1. Synchronize dependencies (DuckDB, PyArrow, Pandas, Matplotlib, SqlGlot, PyYAML)
uv sync

# 2. Run ELT pipeline (Star Schema creation, ENTSO-E ingestion, DQ checks, Parquet export)
uv run python src/etl/load.py

# 3. Execute and verify all 9 OLAP queries (ROLLUP, CUBE, slice, dice, pivot, window, pandas cross-verification)
uv run python tests/verify_olap.py

# 4. Compile Semantic Layer metrics and verify multi-path query consistency
uv run python src/semantic/compiler.py --verify

# 5. Run guarded Text-to-SQL benchmark evaluation (AST, LIMIT, timeout, error analysis)
uv run python tests/t2sql_runner.py

# 6. Generate analytical dashboard visualisations and HTML interface
uv run python src/evaluation/generate_dashboard.py

# 7. Compile report to OpenDocument format (.odt)
./docs/reports/build.sh docs/reports/labs/lw12.md docs/reports/output/lw12.odt --overwrite
```

## Lab 13: Knowledge Extraction from Text

Use branch `lab13`, Python ≥3.12, `uv`, and OpenCode v2.4.2 (headless `opencode run`).
The frozen English EIA/DOE corpus and document split (seed `13`) are in
[`data/lab13/`](data/lab13), alongside the reference, agreement labels, and
RDF graph. Model and rule outputs are in `data/lab13/predictions/`.
Use the existing OpenAI provider in OpenCode with `gpt-5.6-luna#none` (reasoning
disabled). Only public EIA/DOE snapshots are sent to the provider. Four numbered
sentences share each request; the validator resolves evidence to the exact source
and records offsets. `--resume` reuses completed chunks. Use a separate audit path
when changing models or chunk size. The hosted CLI does not expose seed or
temperature for these runs; `13` is the corpus split seed.

```bash
uv sync
uv pip install 'spacy==3.8.18' \
  'https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl'
opencode models

# Rebuild offsets without changing annotations or re-downloading the source text.
uv run --no-sync python -m src.extraction.reference
for split in dev test; do
  uv run --no-sync python -m src.extraction.extract_rules --split "$split" \
    --output "data/lab13/predictions/rules_${split}.jsonl"
  uv run --no-sync python -m src.extraction.extract_llm --split "$split" \
    --model 'openai/gpt-5.6-luna#none' --sentences-per-request 4 --workers 4 \
    --resume --output "data/lab13/predictions/llm_${split}.jsonl" --audit "docs/llm_log/lab13/llm-${split}.jsonl"
  uv run --no-sync python -m src.extraction.eval --split "$split" \
    --output "docs/lab13_${split}_results.json"
done
uv run --no-sync python -m src.extraction.agreement --second-model 'openai/gpt-5.6-luna#none'
uv run --no-sync python -m src.extraction.graph
uv run --no-sync python -m src.extraction.claims
./docs/verification/claim.bash stats
```

- [Schema and annotation guide](docs/lab13/extraction_schema.md)
- [Reference set and sources](docs/lab10/gold_card.md)
- [Held-out evaluation](docs/lab13/extraction_eval.md)
- [Graph and patterns](docs/lab13/patterns.md)
- [LLM audit](docs/llm_log/lab13/)

For an independent human/AI agreement measurement, first export the unlabeled
units, classify them using the guide, then score against the saved independent AI labels:

```bash
mkdir -p local
uv run --no-sync python -m src.extraction.agreement --human-template local/lab13_labels.jsonl
uv run --no-sync python -m src.extraction.agreement --human-labels local/lab13_labels.jsonl
```

Record semantic decisions with `./docs/verification/claim.bash verify` or `./docs/verification/claim.bash reject`.
Build the templated report with
`./docs/reports/build.sh docs/reports/labs/lw13.md docs/reports/output/lw13.odt`.

## Lab 14: Knowledge Quality and RAG Evaluation

Use branch `lab14`, Python ≥3.12, `uv`, and OpenCode v2.4.2. The lockfile
includes RAGAS, RapidFuzz, JSON Schema, pySHACL, and pytest. Lab 14 pins the
Labs 8–11 data at baseline commit `49e5040`, with SHA-256 hashes in
[`docs/lab14/metrics.json`](docs/lab14/metrics.json). The cleaned copy is
`data/lab14/cleaned/`. The deduplication split and accuracy sample use seed 14.

```bash
uv sync --locked
uv run --no-sync python -m src.quality.snapshot
uv run --no-sync python -m src.quality.dedup
uv run --no-sync python -m src.quality.profile --as-of 2026-11-30
uv run --no-sync python -m src.quality.gate data --output docs/lab14/evidence/gate/gate_before.json # expected exit 1
uv run --no-sync python -m src.quality.gate data/lab14/cleaned --output docs/lab14/evidence/gate/gate_after.json
uv run --no-sync pytest src/quality/tests -q -s
```

Use `--make-gold` on the deduplication command only to regenerate the frozen
pair labels from the original projection. The deduplication and retrieval
steps use the existing multilingual E5 cache; the Lab 11 retrieval engine
also loads its existing MiniLM reranker. Set `HF_HUB_OFFLINE=1` and
`TRANSFORMERS_OFFLINE=1` when using cached weights.

```bash
uv run --no-sync python -m src.quality.review
uv run --no-sync python -m src.quality.rag data docs/lab14/evidence/rag/rag_before.jsonl
uv run --no-sync python -m src.quality.rag data/lab14/cleaned docs/lab14/evidence/rag/rag_after.jsonl
./docs/verification/claim.bash use lab14
./docs/verification/claim.bash stats
```

The RAG commands checkpoint successful calls in `docs/llm_log/lab14/` and use
`openai/gpt-5.6-luna#none` for both generation and judging. The hosted
backend saw the course demo corpus, whose access classifications are
simulated. Supporting results are grouped under `docs/lab14/evidence/`.
See the [baseline profile](docs/lab14/profile_baseline.md),
[conflict decisions](docs/lab14/conflicts.md), and
[before/after report](docs/lab14/after_report.md).

## Lab 15: LangGraph agent over the Hub

Use branch `lab15`, Python ≥3.12, `uv`, LangGraph 1.2.24 and an authenticated
OpenCode v2.4.2 provider. The agent uses `openai/gpt-5.6-luna#none`;
`openai/gpt-6-luna#none` supplied the defensive test designs. Only public
course-demo prompts and synthetic cases are sent. The frozen scenario
suite runs in file order without a random split. OpenCode does not expose
generation seed or temperature here; both are recorded as unavailable.
The Lab 12 Parquet uses the original generator seed 42.

```bash
uv sync --locked
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4
uv run --no-sync python -m src.agent.workflow 'What is total demo generation in MWh?'
uv run --no-sync python -m src.agent.evaluate before
uv run --no-sync python -m src.agent.evaluate after
uv run --no-sync python -m src.agent.security_eval --design
uv run --no-sync python -m src.agent.security_eval
uv run --no-sync pytest -q

uv run --no-sync python -m src.agent.propose_fact demo
uv run --no-sync python -m src.agent.propose_fact export
./docs/verification/claim.bash stats
./docs/reports/build.sh docs/reports/labs/lw15.md docs/reports/output/lw15.odt
```

The search expects the existing Lab 10 E5 and MiniLM caches when offline.
The RDF and all six Parquet tables are tracked; no database service or live
data feed is required. Scenario commands resume by case; to start a fresh
live run, pass unused `--trace` and `--audit` paths. `propose_fact` displays
the pending IDs; a local operator records a decision with
`decide <id> approved|rejected --reviewer <label> --reason <text>`.

See the [specification](docs/lab15/agent_spec.md), [scenario results](docs/lab15/agent_eval.md),
[defensive tests](docs/lab15/agent_security.md), and [human approval](docs/lab15/hitl.md).

## Lab 16: Energy reference recommender

The `lab16` demonstrator recommends documents from the cleaned Hub snapshot,
explains their graph links, and exposes one read-only Lab 12 OLAP metric.
Interactions are synthetic (seed **16**); `public`, `internal`, and `restricted`
are course-demo classifications. The catalog date is fixed at 2026-12-01.

### Launch the demo

Use Docker Engine with Compose v2 or later (checked with Compose v5.7.0).
The graph is Neo4j Community 5.26.33; the API image uses Python 3.12 and the
repository lockfile via `uv` 0.12.12. A first build needs registry access
for the Python image and locked packages. The API reads the cached
`intfloat/multilingual-e5-small` revision
`614241f622f53c4eeff9890bdc4f31cfecc418b3` offline. The launch script
copies the three required model files from `HF_HUB_CACHE`
(default `~/.cache/huggingface/hub`) to `LAB16_MODEL_CACHE`
(default `~/.cache/hub-lab16/e5`) so container file sharing can read them.
It verifies the files against the pinned SHA-256 hashes and reuses them
on subsequent runs.

```bash
./scripts/start-demo.sh
```

Swagger UI: <http://127.0.0.1:8016/docs>. `LAB16_PORT` overrides the local
port. Public requests need no key. To enable the operator or admin role,
set a distinct `LAB16_OPERATOR_KEY` or `LAB16_ADMIN_KEY` in the local
environment and send it as `X-API-Key`. Neo4j is reachable only on the
Compose network. Model credentials are only used for the separate hosted
paraphrase run; the API uses validated replays and local explanations.

```bash
docker compose --project-directory . -f infra/docker-compose.yml exec api python -m src.reco.demo --url http://127.0.0.1:8000
docker compose --project-directory . -f infra/docker-compose.yml down
```

### Reproduce the evaluation

Use the locked `uv` environment and existing E5 cache. The catalog and
frozen outputs are tracked. Use `freeze --keep-policy` to refresh development
evidence without choosing new parameters after reviewing the test results.

```bash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
uv run --no-sync python -m src.reco.interactions
uv run --no-sync python -m src.reco.eval freeze --keep-policy
uv run --no-sync python -m src.reco.eval test
uv run --no-sync pytest -q
uv run --no-sync python -m src.reco.demo --in-process
```

The [full test run](docs/lab16/evidence/pytest_container.log) used the pinned
Python 3.12 container with both E5 and the earlier labs' cached MiniLM reranker.

To reproduce the five hosted paraphrases, use authenticated OpenCode v2.4.2
and `openai/gpt-5.6-luna#none`, then run
`uv run --no-sync python -m src.reco.explain`. Use a new `--audit` path for a
fresh live run; the default resumes successful public paths. `./docs/verification/claim.bash
use lab16` selects the claims table. The local course report uses the
existing course template; the whitepaper needs Pandoc and XeLaTeX:

```bash
./docs/reports/build.sh docs/reports/labs/lw16.md docs/reports/output/lw16.odt
pandoc docs/lab16/whitepaper.md --resource-path=docs/lab16 --pdf-engine=xelatex -o docs/lab16/whitepaper.pdf
```

- [Design](docs/lab16/reco_design.md), [evaluation](docs/lab16/reco_eval.md), and
  [cold-start results](docs/lab16/cold_start.md)
- [Seven-minute demo script](docs/lab16/demo_script.md),
  [clean-start log](docs/lab16/evidence/compose_clean.log), and
  [whitepaper](docs/lab16/whitepaper.pdf)
- [LLM audit](docs/llm_log/lab16/README.md) and [claims](docs/verification/claims/lab16.csv)
