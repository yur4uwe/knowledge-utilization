"""
FastAPI REST Service for Domain Knowledge Hub Hybrid RAG (Lab 11 Result 3).
Provides:
1. POST /ask - Grounded RAG query execution with citation extraction & validation.
2. GET /health - Service and database status monitoring.
3. GET /sources/{source_id} - Document chunk retrieval with RBAC enforcement.
4. API Key Authentication & Role-Based Access Control (Public, Operator, Admin).
5. In-memory Rate Limiting (Sliding Window) returning HTTP 429.
"""

import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Header, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.rag import RAGPipeline


# Pre-configured API keys for RBAC evaluation
API_KEYS = {
    "key-public-demo": {"role": "public", "description": "Public Guest / Read-only Public"},
    "key-operator-demo": {"role": "operator", "description": "Grid Operator (Public + Internal)"},
    "key-admin-demo": {"role": "admin", "description": "Chief Dispatcher / Full Access"},
}

ROLE_SENSITIVITY_MAP = {
    "public": ["public"],
    "operator": ["public", "internal"],
    "admin": ["public", "internal", "restricted"],
}

# In-memory sliding-window rate limiter (20 requests per 60 seconds per key)
RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60.0
request_history: dict[str, list[float]] = defaultdict(list)


app = FastAPI(
    title="Domain Knowledge Hub - Hybrid RAG Service",
    description="Production-grade REST API for RAG with Knowledge Graph grounding, citation tracking, and RBAC.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Lazy-loaded singleton pipeline
_pipeline_instance: RAGPipeline | None = None


def get_pipeline() -> RAGPipeline:
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = RAGPipeline()
    return _pipeline_instance


def authenticate(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, Any]:
    """Authenticates API key via header X-API-Key or Bearer token."""
    token = x_api_key
    if not token and authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials. Provide 'X-API-Key' header or 'Authorization: Bearer <key>'.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    user_info = API_KEYS.get(token)
    if not user_info:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key provided.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    # Check Rate Limit
    now = time.time()
    history = request_history[token]
    # filter timestamps within window
    history = [t for t in history if now - t < RATE_LIMIT_WINDOW_SECONDS]
    request_history[token] = history

    if len(history) >= RATE_LIMIT_MAX_REQUESTS:
        retry_after = int(RATE_LIMIT_WINDOW_SECONDS - (now - history[0])) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({RATE_LIMIT_MAX_REQUESTS} requests/min). Please try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    request_history[token].append(now)
    return {"api_key": token, **user_info}


# --- Request and Response Schemas ---

class AskRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="The technical engineering query for the energy system RAG.",
        examples=["Яка номінальна частота синхронної зони ENTSO-E та діапазон нормального стану?"],
    )
    include_graph: bool = Field(
        default=False,
        description="Whether to augment the prompt context with 1-2 hop knowledge graph subgraphs.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of document chunks to retrieve and feed to the reranker.",
    )


class SourceMetadata(BaseModel):
    id: str
    title: str
    section: str
    sensitivity: str
    score: float


class AskResponse(BaseModel):
    query: str
    response: str
    user_role: str
    sources: list[SourceMetadata]
    citations: list[str]
    valid_citations: list[str]
    hallucinated_citations: list[str]
    citation_accuracy: float
    is_abstention: bool
    latency_ms: float
    tokens: dict[str, int]


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    corpus_chunks_indexed: int
    neo4j_connected: bool
    neo4j_nodes: int


# --- API Routes ---

@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(pipeline: RAGPipeline = Depends(get_pipeline)):
    """Health check endpoint: verifies service status, corpus index, and Neo4j connectivity."""
    neo4j_ok = pipeline.graph_extractor.driver is not None
    node_count = len(pipeline.graph_extractor.nodes)
    chunk_count = len(pipeline.hybrid_engine.corpus)

    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
        corpus_chunks_indexed=chunk_count,
        neo4j_connected=neo4j_ok,
        neo4j_nodes=node_count,
    )


@app.post("/ask", response_model=AskResponse, tags=["RAG"])
def ask_question(
    req: AskRequest,
    user: dict[str, Any] = Depends(authenticate),
    pipeline: RAGPipeline = Depends(get_pipeline),
):
    """
    Executes grounded RAG pipeline with citations, abstention policy, and RBAC sensitivity filtering.
    """
    role = user["role"]
    allowed_sensitivities = ROLE_SENSITIVITY_MAP[role]

    res = pipeline.run(
        query=req.query,
        user_role=role,
        allowed_sensitivities=allowed_sensitivities,
        top_k=req.top_k,
        include_graph=req.include_graph,
    )

    return AskResponse(
        query=res["query"],
        response=res["response"],
        user_role=role,
        sources=[SourceMetadata(**s) for s in res["sources"]],
        citations=res["citations"],
        valid_citations=res["valid_citations"],
        hallucinated_citations=res["hallucinated_citations"],
        citation_accuracy=res["citation_accuracy"],
        is_abstention=res["is_abstention"],
        latency_ms=res["latency_ms"],
        tokens=res["tokens"],
    )


@app.get("/sources/{source_id}", tags=["Sources"])
def get_source(
    source_id: str,
    user: dict[str, Any] = Depends(authenticate),
    pipeline: RAGPipeline = Depends(get_pipeline),
):
    """
    Retrieves full source chunk content and metadata with RBAC permission check.
    """
    chunk = pipeline.hybrid_engine.chunk_by_id.get(source_id)
    if not chunk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source chunk '{source_id}' not found in the indexed corpus.",
        )

    chunk_sensitivity = chunk.get("sensitivity", "public").lower()
    allowed = ROLE_SENSITIVITY_MAP[user["role"]]

    if chunk_sensitivity not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Access denied: chunk '{source_id}' has sensitivity '{chunk_sensitivity}', "
                f"which exceeds the permissions for role '{user['role']}'."
            ),
        )

    return {
        "id": chunk["id"],
        "doc_id": chunk.get("doc_id"),
        "title": chunk.get("title"),
        "section": chunk.get("section"),
        "sensitivity": chunk_sensitivity,
        "date": chunk.get("date"),
        "source_url": chunk.get("source_url"),
        "text": chunk.get("text"),
    }
