FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
RUN pip install --no-cache-dir uv==0.12.12
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY reco reco
COPY agent agent
COPY quality/model.py quality/model.py
COPY semantic semantic
COPY kb kb
COPY data/lab14/cleaned data/lab14/cleaned
COPY data/lab16/catalog.json data/lab16/interactions.jsonl data/lab16/
COPY data/parquet data/parquet
COPY data/parquet_manifest.json data/parquet_manifest.json
COPY docs/reco_evidence/frozen.json docs/reco_evidence/frozen.json
COPY docs/reco_evidence/explanations.jsonl docs/reco_evidence/explanations.jsonl

CMD ["uvicorn", "reco.api:app", "--host", "0.0.0.0", "--port", "8000"]
