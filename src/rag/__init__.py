"""
RAG Subsystem package exports.
"""

from src.rag.citations import extract_citations, validate_citations
from src.rag.client import (
    LLMClient,
    LLMClientProtocol,
)
from src.rag.constants import (
    DEFAULT_CANDIDATES_K,
    DEFAULT_RETRIEVAL_MODE,
    DEFAULT_TOP_K,
    ROLE_SENSITIVITY_MAP,
)
from src.rag.pipeline import RAGPipeline
from src.rag.prompt import assemble_prompt, load_prompt_template

__all__ = [
    "DEFAULT_CANDIDATES_K",
    "DEFAULT_RETRIEVAL_MODE",
    "DEFAULT_TOP_K",
    "ROLE_SENSITIVITY_MAP",
    "CLIClient",
    "HttpGeminiClient",
    "HttpOpenAIClient",
    "LLMClient",
    "LLMClientProtocol",
    "RAGPipeline",
    "assemble_prompt",
    "extract_citations",
    "load_prompt_template",
    "validate_citations",
]
