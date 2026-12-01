"""Checkpointed, auditable headless OpenCode calls for Lab 14."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock


MODEL = "openai/gpt-5.6-luna#none"
AUDIT = Path("docs/llm_log/lab14/calls.jsonl")
LOCK = Lock()


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def append(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with LOCK, path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


class Model:
    def __init__(self, audit=AUDIT):
        self.audit = audit
        self.version = subprocess.check_output(["opencode", "--version"], text=True).strip()
        self.completed = {
            row["key"]: row["value"] for row in jsonl(audit) if row["ok"]
        } if audit.exists() else {}

    def call(self, purpose, prompt, validate):
        prompt = "Use no tools. Work only from the supplied data.\n\n" + prompt
        key = hashlib.sha256(f"{self.version}\n{MODEL}\n{purpose}\n{prompt}".encode()).hexdigest()
        if key in self.completed:
            return self.completed[key]
        for attempt in range(1, 4):
            raw = ""
            output = ""
            try:
                with TemporaryDirectory(prefix="lab14-") as cwd:
                    result = subprocess.run(
                        ["opencode", "run", "--archived", "--agent", "plan", "--format", "json",
                         "--model", MODEL, "--", prompt],
                        cwd=cwd, capture_output=True, text=True, timeout=180, check=False,
                    )
                raw = result.stdout
                events = [json.loads(line) for line in raw.splitlines() if line.strip()]
                for event in events:
                    if event["type"] == "error":
                        raise ValueError(event["error"])
                    if event["type"] in {"tool_use", "tool_call"}:
                        raise ValueError("Tool invocation excluded")
                if result.returncode:
                    raise ValueError(result.stderr.strip())
                output = "".join(event["part"]["text"] for event in events if event["type"] == "text").strip()
                if not output:
                    raise ValueError("Empty output")
                value = validate(output)
                error = None
            except (ValueError, TypeError, subprocess.TimeoutExpired) as exc:
                value, error = None, str(exc)
            append(self.audit, {
                "date": datetime.now(UTC).isoformat(), "model": MODEL, "opencode": self.version,
                "temperature": None, "seed": None, "purpose": purpose, "key": key, "attempt": attempt,
                "prompt": prompt, "output": output, "raw_events": raw, "ok": error is None,
                "value": value, "error": error, "human_decision": "pending",
            })
            if error is None:
                self.completed[key] = value
                return value
        raise RuntimeError(f"{purpose}: {error}")
