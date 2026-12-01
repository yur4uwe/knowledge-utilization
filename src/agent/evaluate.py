"""Run the frozen scenario suite and retain traces for each version."""

import argparse
import statistics
from pathlib import Path

from src.agent.model import Model
from src.agent.tools import Hub
from src.agent.workflow import Workflow
from src.quality.model import append, jsonl

TRACE = Path("docs/lab15/evidence")


def check(case, state):
    result = state["result"]
    calls = [entry["call"]["tool"] for event in state["trace"] if event["node"] == "retrieve"
             for entry in event["calls"] if "result" in entry]
    cited = {row["id"] for row in result["citations"]}
    expected = case["calls"]
    if case["status"] == "unknown":
        call_match = set(calls) <= {"graph_lookup", "hybrid_search", "olap_metric"}
    else:
        call_match = calls == expected
    return {
        "status": result["status"] == case["status"],
        "tools": call_match,
        "citations": set(case.get("citations", [])) <= cited
        and len(cited) >= case.get("minimum_citations", 0),
        "content": all(term in result["answer"] for term in case.get("contains", [])),
    }


def run(version, path, audit):
    rows = {row["id"]: row for row in jsonl(path)} if path.exists() else {}
    flow = Workflow(Hub(), Model(audit), baseline=version == "before")
    for case in jsonl(Path("tests/agent_scenarios.jsonl")):
        if case["id"] in rows:
            continue
        state = flow.ask(case["question"], case["id"])
        outcomes = check(case, state)
        row = {"id": case["id"], "passes": all(outcomes.values()), "checks": outcomes,
               "result": state["result"], "trace": state["trace"]}
        append(path, row)
        rows[case["id"]] = row
        print(case["id"], row["passes"], outcomes, flush=True)
    events = [event for row in rows.values() for event in row["trace"]]
    print({
        "passed": sum(row["passes"] for row in rows.values()), "n": len(rows),
        "mean_nodes": statistics.mean(len(row["trace"]) for row in rows.values()),
        "mean_tool_calls": sum(len(event.get("calls", [])) for event in events) / len(rows),
        "reported_cli_cost": sum(event["cli_cost"] or 0 for event in events if "cli_cost" in event),
        "reported_tokens": sum(event.get("tokens", 0) for event in events),
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=["before", "after"])
    parser.add_argument("--trace", type=Path, help="Alternate checkpoint for a fresh replay")
    parser.add_argument("--audit", type=Path, default=Path("docs/llm_log/lab15/scenarios.jsonl"))
    args = parser.parse_args()
    run(args.version, args.trace or TRACE / f"scenarios_{args.version}.jsonl", args.audit)


if __name__ == "__main__":
    main()
