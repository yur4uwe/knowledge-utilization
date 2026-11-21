"""
OpenAI-compatible HTTP REST client.
"""

import logging
import os
import time
from datetime import timedelta
from typing import Any

import requests

from src.rag.llm_clients.consts import DEFAULT_TIMEOUT, to_seconds

logger = logging.getLogger(__name__)


class HttpOpenAIClient:
    """
    OpenAI-compatible HTTP REST client.
    Works with OpenAI, OpenRouter, Groq, DeepSeek, vLLM, and Ollama.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
    ):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY") or ""
        self.base_url = (base_url or os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.getenv("LLM_MODEL") or "gpt-4o-mini"
        self.temperature = temperature

    def generate(
        self, prompt: str, timeout: timedelta = DEFAULT_TIMEOUT
    ) -> dict[str, Any]:
        timeout_sec = to_seconds(timeout)
        start_time = time.perf_counter()

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }

        url = f"{self.base_url}/chat/completions"
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout_sec)
            elapsed_sec = time.perf_counter() - start_time

            if resp.status_code != 200:
                err_msg = f"HTTP {resp.status_code}: {resp.text}"
                logger.error("OpenAI API call failed: %s", err_msg)
                return {
                    "response": f"Помилка генерації LLM: {err_msg}",
                    "duration_seconds": elapsed_sec,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                    "status": "ERROR",
                    "error": err_msg,
                }

            data = resp.json()
            choice = data.get("choices", [{}])[0]
            content = choice.get("message", {}).get("content", "").strip()
            usage = data.get("usage", {})

            return {
                "response": content,
                "duration_seconds": elapsed_sec,
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "status": "SUCCESS",
            }
        except requests.Timeout as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.error("OpenAI request timed out after %s seconds", timeout_sec)
            return {
                "response": f"Помилка генерації LLM: тайм-аут перевищено ({timeout_sec} с)",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "TIMEOUT",
                "error": str(exc),
            }
        except requests.RequestException as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.exception("OpenAI network request failed")
            return {
                "response": f"Помилка мережевого запиту до LLM: {exc!s}",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "ERROR",
                "error": str(exc),
            }
