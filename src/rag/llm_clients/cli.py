"""
CLI client wrapper around agy for offline generation.
"""

import json
import logging
import subprocess
import time
from datetime import timedelta
from typing import Any

from src.rag.llm_clients.consts import DEFAULT_TIMEOUT, to_seconds

logger = logging.getLogger(__name__)


class CLIClient:
    """Wrapper around the local agy CLI for offline generation and evaluation."""

    def __init__(self, model: str | None = None, effort: str = "low"):
        self.model = model
        self.effort = effort

    def generate(
        self, prompt: str, timeout: timedelta = DEFAULT_TIMEOUT
    ) -> dict[str, Any]:
        timeout_sec = to_seconds(timeout)
        start_time = time.perf_counter()
        cmd = ["agy", "--effort", self.effort, "--output-format", "json", "-p", prompt]
        if self.model:
            cmd.extend(["--model", self.model])

        try:
            res = subprocess.run(
                cmd, capture_output=True, text=True, check=True, timeout=timeout_sec
            )
            raw = json.loads(res.stdout) if res.stdout else {}
            elapsed_sec = raw.get("duration_seconds", time.perf_counter() - start_time)
            usage = raw.get("usage", {})

            return {
                "response": raw.get("response", "").strip(),
                "duration_seconds": elapsed_sec,
                "input_tokens": usage.get("input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "status": "SUCCESS",
            }
        except subprocess.TimeoutExpired as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.error("CLI generation timed out after %s seconds", timeout_sec)
            return {
                "response": f"Помилка генерації LLM: тайм-аут перевищено ({timeout_sec} с)",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "TIMEOUT",
                "error": str(exc),
            }
        except subprocess.CalledProcessError as exc:
            elapsed_sec = time.perf_counter() - start_time
            err_msg = exc.stderr.strip() if exc.stderr else str(exc)
            logger.error("CLI process failed with code %s: %s", exc.returncode, err_msg)
            return {
                "response": f"Помилка генерації LLM: {err_msg}",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "ERROR",
                "error": err_msg,
            }
        except json.JSONDecodeError as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.error("Failed to parse JSON output from CLI: %s", exc)
            return {
                "response": "Помилка форматування відповіді моделі",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "DECODE_ERROR",
                "error": str(exc),
            }
        except Exception as exc:
            elapsed_sec = time.perf_counter() - start_time
            logger.exception("Unexpected error during CLI generation")
            return {
                "response": f"Помилка генерації LLM: {exc!s}",
                "duration_seconds": elapsed_sec,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "status": "ERROR",
                "error": str(exc),
            }
