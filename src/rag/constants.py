"""
Configuration constants and role mappings for RAG.
"""

from typing import Final

ROLE_SENSITIVITY_MAP: Final[dict[str, list[str]]] = {
    "public": ["public"],
    "operator": ["public", "internal"],
    "admin": ["public", "internal", "restricted"],
}

DEFAULT_RETRIEVAL_MODE: Final[str] = "hybrid_rrf"
DEFAULT_TOP_K: Final[int] = 5
DEFAULT_CANDIDATES_K: Final[int] = 30
