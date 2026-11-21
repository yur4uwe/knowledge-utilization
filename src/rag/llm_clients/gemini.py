"""
Google Gemini REST client for Google AI Studio.
"""

import logging
import os
import time
from datetime import timedelta
from typing import Any

import requests

from src.rag.llm_clients.consts import DEFAULT_TIMEOUT, to_seconds

logger = logging.getLogger(__name__)


class HttpGeminiClient:
    """Native Google Gemini REST client for Google AI Studio."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
    ):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or ""
        self.model = model or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
        self.temperature = temperature

    def generate(
        self, prompt: str, timeout: timedelta = DEFAULT_TIMEOUT
    ) -> dict[str, Any]:
        timeout_sec = to_seconds(timeout)
        start_time = time.perf_counter()

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": self.temperature},
        }

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout_sec)
            elapsed_sec = time.perf_counter() - start_time

            if resp.status_code != 200:
                err_msg = f"HTTP {resp.status_code}: {resp.text}"
                logger.error("Gemini API call failed: %s", err_msg)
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
            candidates = data.get("candidates", [])
            first_candidate = candidates[0] if candidates else {}
            parts = first_candidate.get("content", {}).get("parts", [])
            text_response = parts[0].get("text", "").strip() if parts else ""

            meta = data.get("usageMetadata", {})
            in_tok = meta.get("promptTokenCount", 0)
            out_tok = meta.get("candidatesTokenCount", 0)

            return {
                "response": text_response,
                "duration_seconds": elapsed_sec,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "total_tokens": in_tok + out_tok,
                "status": "SUCCESS",
            }
        except requests.Timeout as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.error("Gemini request timed out after %s seconds", timeout_sec)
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
            logger.exception("Gemini network request failed")
            return {
                "response": f"Помилка мережевого запиту до LLM: {exc!s}",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "ERROR",
                "error": str(exc),
            }
