"""
Dependency injection for FastAPI endpoints.
"""

from src.rag.pipeline import RAGPipeline

_pipeline_instance: RAGPipeline | None = None


def get_pipeline() -> RAGPipeline:
    """Provides a lazy-loaded singleton instance of the RAGPipeline."""
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = RAGPipeline()
    return _pipeline_instance
