"""
Document source retrieval endpoint with RBAC sensitivity enforcement.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_pipeline
from src.api.schemas import SourceDetailResponse
from src.api.security import authenticate
from src.rag.constants import ROLE_SENSITIVITY_MAP
from src.rag.pipeline import RAGPipeline

router = APIRouter(tags=["Sources"])


@router.get("/sources/{source_id}", response_model=SourceDetailResponse)
def get_source(
    source_id: str,
    user: Annotated[dict[str, Any], Depends(authenticate)],
    pipeline: Annotated[RAGPipeline, Depends(get_pipeline)],
) -> SourceDetailResponse:
    """
    Retrieves full source chunk content and metadata with RBAC permission check.
    """
    chunk_store = getattr(pipeline.hybrid_engine, "chunk_by_id", {})
    chunk = chunk_store.get(source_id)

    if not chunk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source chunk '{source_id}' not found in the indexed corpus.",
        )

    chunk_sensitivity = chunk.get("sensitivity", "public").lower()
    user_role = user.get("role", "public")
    allowed = ROLE_SENSITIVITY_MAP.get(user_role, ["public"])

    if chunk_sensitivity not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Access denied: chunk '{source_id}' has sensitivity '{chunk_sensitivity}', "
                f"which exceeds the permissions for role '{user_role}'."
            ),
        )

    return SourceDetailResponse(
        id=chunk["id"],
        doc_id=chunk.get("doc_id"),
        title=chunk.get("title"),
        section=chunk.get("section"),
        sensitivity=chunk_sensitivity,
        date=chunk.get("date"),
        source_url=chunk.get("source_url"),
        text=chunk.get("text"),
    )
