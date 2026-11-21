"""
Pluggable LLM client subsystem with Protocol interface and injectable API keys.
Supports OpenAI-compatible HTTP endpoints, Google Gemini REST, and local CLI.
"""

import logging
import os
from datetime import timedelta
from typing import Any, Protocol, runtime_checkable

from dotenv import load_dotenv

from src.rag.llm_clients.cli import CLIClient
from src.rag.llm_clients.consts import DEFAULT_TIMEOUT
from src.rag.llm_clients.gemini import HttpGeminiClient
from src.rag.llm_clients.oai import HttpOpenAIClient

load_dotenv()

logger = logging.getLogger(__name__)


@runtime_checkable
class LLMClientProtocol(Protocol):
    """Protocol defining the interface for all pluggable LLM backends."""

    def generate(
        self, prompt: str, timeout: timedelta = DEFAULT_TIMEOUT
    ) -> dict[str, Any]:
        """
        Executes text generation.
        Returns a dict containing:
            - response: str
            - duration_seconds: float
            - input_tokens: int
            - output_tokens: int
            - total_tokens: int
            - status: str ("SUCCESS" | "ERROR" | "TIMEOUT" | "DECODE_ERROR")
            - error: str (optional)
        """
        ...


class LLMClient:
    """
    Factory namespace providing explicit typed constructors for each backend.
    All constructors return an object conforming to LLMClientProtocol.
    """

    def __init__(self) -> None:
        raise TypeError(
            "LLMClient cannot be directly instantiated. "
            "Use explicit constructors: LLMClient.openai(), LLMClient.gemini(), "
            "LLMClient.cli(), or LLMClient.from_env()."
        )

    @classmethod
    def openai(
        cls,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> HttpOpenAIClient:
        """Constructs an OpenAI-compatible HTTP client with strict parameters."""
        return HttpOpenAIClient(
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=temperature,
        )

    @classmethod
    def gemini(
        cls,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> HttpGeminiClient:
        """Constructs a Google Gemini REST client with strict parameters."""
        return HttpGeminiClient(
            api_key=api_key,
            model=model,
            temperature=temperature,
        )

    @classmethod
    def cli(
        cls,
        model: str | None = None,
        effort: str = "low",
    ) -> CLIClient:
        """Constructs a local CLI client (agy wrapper)."""
        return CLIClient(model=model, effort=effort)

    @classmethod
    def from_env(cls) -> LLMClientProtocol:
        """Constructs a client automatically based on environment variables."""
        if os.getenv("GEMINI_API_KEY"):
            return cls.gemini()
        if os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY"):
            return cls.openai()
        return cls.cli()
