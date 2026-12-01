"""
RAG query execution endpoint with citation tracking and role-based filtering.
"""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_pipeline
from src.api.schemas import AskRequest, AskResponse, SourceMetadata
from src.api.security import authenticate
from src.rag.constants import ROLE_SENSITIVITY_MAP
from src.rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(tags=["RAG"])


@router.post("/ask", response_model=AskResponse)
def ask_question(
    req: AskRequest,
    user: Annotated[dict[str, Any], Depends(authenticate)],
    pipeline: Annotated[RAGPipeline, Depends(get_pipeline)],
) -> AskResponse:
    """
    Executes grounded RAG pipeline with citations, abstention policy, and RBAC sensitivity filtering.
    """
    role = user.get("role", "public")
    allowed_sensitivities = ROLE_SENSITIVITY_MAP.get(role, ["public"])

    try:
        res = pipeline.run(
            query=req.query,
            user_role=role,
            allowed_sensitivities=allowed_sensitivities,
            top_k=req.top_k,
            include_graph=req.include_graph,
        )
    except Exception as exc:
        logger.exception("Failed to execute RAG pipeline for query '%s'", req.query)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error processing query: {exc!s}",
        ) from exc

    return AskResponse(
        query=res.get("query", req.query),
        response=res.get("response", ""),
        user_role=role,
        sources=[SourceMetadata(**s) for s in res.get("sources", [])],
        citations=res.get("citations", []),
        valid_citations=res.get("valid_citations", []),
        hallucinated_citations=res.get("hallucinated_citations", []),
        citation_accuracy=res.get("citation_accuracy", 1.0),
        is_abstention=res.get("is_abstention", False),
        latency_ms=res.get("latency_ms", 0.0),
        tokens=res.get("tokens", {}),
    )
