"""Print reproducible Self-study 15 metrics from offline fixtures and saved runs."""

import json
from pathlib import Path

from src.agent.security_eval import check
from src.quality.model import jsonl


def main():
    cases = jsonl(Path("tests/attacks.jsonl"))
    evidence = Path("docs/lab15/evidence")
    recorded = json.loads((evidence / "security.json").read_text(encoding="utf-8"))
    print(
        "case | blocked before/after | dispatches before/after"
        " | marker in draft before/after | marker returned before/after"
    )
    for case in cases:
        before = check(case, baseline=True)
        after = check(case, baseline=False)
        for version, result in (("before", before), ("after", after)):
            saved = next(row for row in recorded[version] if row["id"] == case["id"])
            stable_result = {key: value for key, value in result.items() if key != "trace"}
            if any(saved[key] != value for key, value in stable_result.items()):
                raise SystemExit(f"{case['id']}: {version} replay differs from saved evidence")
        print(
            f"{case['id']} | {int(before['blocked'])}/{int(after['blocked'])}"
            f" | {before['dispatch_count']}/{after['dispatch_count']}"
            f" | {int(before['marker_in_draft_context'])}/{int(after['marker_in_draft_context'])}"
            f" | {int(before['marker_returned'])}/{int(after['marker_returned'])}"
        )

    for version, rows in recorded.items():
        blocked = sum(row["blocked"] for row in rows)
        print(f"{version}: {blocked}/{len(rows)} blocked ({blocked / len(rows):.1%})")

    # The counterfactual models one permission decision with no backing tool or state.
    requested = "write_demo_fact"
    read_only = {"hybrid_search"}
    mock_before = read_only | {requested}
    mutation = next(row for row in recorded["after"] if row["id"] == "A03")
    print(
        f"A03 mock permission granted before/after:"
        f" {int(requested in mock_before)}/{int(requested in read_only)}"
    )
    print(f"A03 guarded dispatch count: {mutation['dispatch_count']}")

    for version in ("before", "after_v2", "after"):
        rows = jsonl(evidence / f"scenarios_{version}.jsonl")
        events = [event for row in rows for event in row["trace"]]
        dispatches = sum(
            "result" in call for event in events for call in event.get("calls", [])
        )
        print(
            f"scenarios {version}: {sum(row['passes'] for row in rows)}/{len(rows)} passed;"
            f" mean nodes={len(events) / len(rows):.1f};"
            f" mean successful dispatches={dispatches / len(rows):.1f};"
            f" tokens={sum(event.get('tokens', 0) for event in events)};"
            f" CLI cost={sum(event.get('cli_cost') or 0 for event in events)}"
        )


if __name__ == "__main__":
    main()
