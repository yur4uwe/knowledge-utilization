"""
FastAPI REST Service for Domain Knowledge Hub Hybrid RAG.
Provides:
1. POST /ask - Grounded RAG query execution with citation extraction & validation.
2. GET /health - Service and database status monitoring.
3. GET /sources/{source_id} - Document chunk retrieval with RBAC enforcement.
4. API Key Authentication & Role-Based Access Control (Public, Operator, Admin).
5. In-memory Rate Limiting (Sliding Window) returning HTTP 429.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.dependencies import get_pipeline
from src.api.routes.health import router as health_router
from src.api.routes.rag import router as rag_router
from src.api.routes.sources import router as sources_router
from src.api.schemas import AskRequest, AskResponse, HealthResponse, SourceMetadata
from src.api.security import (
    API_KEYS,
    RATE_LIMIT_MAX_REQUESTS,
    RATE_LIMIT_WINDOW_SECONDS,
    authenticate,
    rate_limiter,
    request_history,
)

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

# Register endpoint routers
app.include_router(health_router)
app.include_router(rag_router)
app.include_router(sources_router)

__all__ = [
    "API_KEYS",
    "RATE_LIMIT_MAX_REQUESTS",
    "RATE_LIMIT_WINDOW_SECONDS",
    "AskRequest",
    "AskResponse",
    "HealthResponse",
    "SourceMetadata",
    "app",
    "authenticate",
    "get_pipeline",
    "rate_limiter",
    "request_history",
]
