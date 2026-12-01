"""
Health check and system diagnostics endpoint.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from src.api.dependencies import get_pipeline
from src.api.schemas import HealthResponse
from src.rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health_check(pipeline: Annotated[RAGPipeline, Depends(get_pipeline)]) -> HealthResponse:
    """Verifies service readiness, corpus index, and Neo4j connectivity."""
    status_str = "healthy"
    neo4j_ok = False
    node_count = 0
    chunk_count = 0

    try:
        if pipeline.graph_extractor:
            neo4j_ok = pipeline.graph_extractor.driver is not None
            node_count = len(pipeline.graph_extractor.nodes)
    except (AttributeError, RuntimeError, OSError) as exc:
        logger.warning("Error inspecting graph extractor health: %s", exc)
        status_str = "degraded"

    try:
        if pipeline.hybrid_engine:
            chunk_count = len(pipeline.hybrid_engine.corpus)
    except (AttributeError, RuntimeError, OSError) as exc:
        logger.warning("Error inspecting corpus health: %s", exc)
        status_str = "degraded"

    return HealthResponse(
        status=status_str,
        timestamp=datetime.now(UTC).isoformat(),
        corpus_chunks_indexed=chunk_count,
        neo4j_connected=neo4j_ok,
        neo4j_nodes=node_count,
    )
