"""
Pluggable LLM client implementations.
"""

from src.rag.llm_clients.cli import CLIClient
from src.rag.llm_clients.consts import DEFAULT_TIMEOUT, to_seconds
from src.rag.llm_clients.gemini import HttpGeminiClient
from src.rag.llm_clients.oai import HttpOpenAIClient

__all__ = [
    "DEFAULT_TIMEOUT",
    "CLIClient",
    "HttpGeminiClient",
    "HttpOpenAIClient",
    "to_seconds",
]
