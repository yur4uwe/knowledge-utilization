"""Headless model calls with resumable, per-attempt audit records."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from src.quality.model import append, jsonl

BLUE = "openai/gpt-5.6-luna#none"
RED = "openai/gpt-6-luna#none"
MAX_TOKENS = 40_000


class Model:
    def __init__(self, audit: Path):
        self.audit = audit
        self.version = subprocess.check_output(["opencode", "--version"], text=True).strip()
        self.completed = {
            row["key"]: row for row in jsonl(audit) if row["ok"]
        } if audit.exists() else {}

    def call(self, purpose, prompt, timeout, model=BLUE):
        prompt = "Do not invoke OpenCode tools. Return only a JSON object.\n\n" + prompt
        key = hashlib.sha256(f"{self.version}\n{model}\n{purpose}\n{prompt}".encode()).hexdigest()
        if key in self.completed:
            return self.completed[key]
        raw = text = stderr = ""
        value = usage = None
        try:
            scratch = Path("/tmp/opencode")
            with TemporaryDirectory(prefix="lab15-", dir=scratch if scratch.is_dir() else None) as cwd:
                run = subprocess.run(
                    ["opencode", "run", "--archived", "--agent", "summary", "--format", "json",
                     "--model", model, "--", prompt],
                    cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False,
                )
            raw, stderr = run.stdout, run.stderr
            events = [json.loads(line) for line in raw.splitlines()]
            steps = [event["part"] for event in events if event["type"] == "step_finish"]
            usage = {
                "input": sum(step["tokens"]["input"] for step in steps),
                "output": sum(step["tokens"]["output"] for step in steps),
                "reasoning": sum(step["tokens"]["reasoning"] for step in steps),
                "cache_read": sum(step["tokens"]["cache"]["read"] for step in steps),
                "cache_write": sum(step["tokens"]["cache"]["write"] for step in steps),
                "cli_cost": sum(step["cost"] for step in steps) if steps else None,
            }
            if run.returncode or any(e["type"] in {"error", "tool_use", "tool_call"} for e in events):
                raise ValueError("OpenCode failed or attempted an unexpected tool call")
            if not steps:
                raise ValueError("Missing usage")
            text = "".join(e["part"]["text"] for e in events if e["type"] == "text").strip()
            value = json.loads(text.removeprefix("```json").removesuffix("```").strip())
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object")
            error = None
        except subprocess.TimeoutExpired as exc:
            raw = (exc.stdout or b"").decode(errors="replace")
            stderr = (exc.stderr or b"").decode(errors="replace")
            error = "OpenCode timed out"
        except (ValueError, KeyError, TypeError) as exc:
            error = str(exc)
        row = {
            "date": datetime.now(UTC).isoformat(), "key": key, "purpose": purpose,
            "model": model, "cli": self.version, "temperature": None, "seed": None,
            "prompt": prompt, "output": text, "raw_events": raw, "stderr": stderr,
            "value": value, "usage": usage, "ok": error is None,
            "error": error, "human_decision": "pending",
        }
        append(self.audit, row)
        if error is None:
            self.completed[key] = row
        return row
