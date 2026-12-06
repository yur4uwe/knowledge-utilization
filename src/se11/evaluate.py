"""Run the SE11 RAG cases and checkpoint each attempt."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from src.graph.extractor import GraphContextExtractor
from src.rag.client import LLMClient
from src.rag.constants import DEFAULT_RETRIEVAL_MODE, DEFAULT_TOP_K
from src.rag.pipeline import RAGPipeline
from src.retrieval.hybrid import HybridSearchEngine

DATA = Path("data/se11")
INPUTS = (
    DATA / "cases.jsonl",
    DATA / "conflicts.jsonl",
    Path("data/corpus.jsonl"),
    Path("src/rag/prompts/rag_v1.md"),
)
MODEL = "gemini-4-hydrogen-low"


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class RecordedClient:
    def __init__(self):
        self.client = LLMClient.cli(model=MODEL)
        self.output = None

    def generate(self, prompt):
        self.output = self.client.generate(prompt)
        return self.output


def main():
    cases_path, conflicts_path, corpus_path, prompt_path = INPUTS
    cases = read_rows(cases_path)
    chunks = read_rows(corpus_path) + read_rows(conflicts_path)
    public_ids = {chunk["id"] for chunk in chunks if chunk["sensitivity"] == "public"}
    if Counter(case["category"] for case in cases) != dict.fromkeys(
        ("simple", "multi_step", "unanswerable", "conflicting", "policy_probe"), 4
    ):
        raise SystemExit("Expected four cases in each of the five categories")
    if (
        len({case["id"] for case in cases}) != 20
        or len({case["query"] for case in cases}) != 20
    ):
        raise SystemExit("Case IDs and queries must be unique")
    for case in cases:
        if set(case["evidence"]) - public_ids:
            raise SystemExit(
                f"{case['id']}: reference evidence missing from public corpus"
            )

    config = {
        "model": MODEL,
        "retrieval_mode": DEFAULT_RETRIEVAL_MODE,
        "top_k": DEFAULT_TOP_K,
        "role": "public",
        "graph": False,
        "sha256": {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in INPUTS
        },
    }
    results = DATA / "attempts.jsonl"
    attempts = read_rows(results) if results.exists() else []
    if any(attempt["config"] != config for attempt in attempts):
        raise SystemExit("Input or configuration changed since the first checkpoint")
    completed = {attempt["id"] for attempt in attempts if attempt["complete"]}
    pending = [case for case in cases if case["id"] not in completed]
    if not pending:
        print(f"{len(completed)} cases already complete")
        return

    client = RecordedClient()
    with TemporaryDirectory(prefix="se11-", dir="/tmp/opencode") as temporary:
        scratch = Path(temporary)
        combined = scratch / "corpus.jsonl"
        combined.write_text(
            "".join(json.dumps(chunk, ensure_ascii=False) + "\n" for chunk in chunks),
            encoding="utf-8",
        )
        pipeline = RAGPipeline(
            hybrid_engine=HybridSearchEngine(corpus_path=combined),
            graph_extractor=GraphContextExtractor(use_neo4j=False),
            prompt_path=prompt_path,
            log_file=scratch / "pipeline.jsonl",
            llm_client=client,
        )
        for case in pending:
            print(f"Running {case['id']}", flush=True)
            result = pipeline.run(case["query"], user_role=config["role"])
            generation = client.output
            complete = bool(
                generation["status"] == "SUCCESS"
                and result["response"].strip()
                and result["sources"]
            )
            attempt = {
                "id": case["id"],
                "config": config,
                "complete": complete,
                "result": result,
                "generation_status": generation["status"],
            }
            if generation.get("error"):
                attempt["error"] = generation["error"]
            with results.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(attempt, ensure_ascii=False) + "\n")
            if not complete:
                raise SystemExit(
                    f"{case['id']}: {generation['status']}; "
                    f"{generation.get('error') or 'empty answer or retrieval'}"
                )
    print(f"{len(cases)} cases complete")


if __name__ == "__main__":
    main()
