from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pytest
from jsonschema import ValidationError

from src.agent.propose_fact import main as review_cli
from src.agent.security_eval import check
from src.agent.tools import DIMENSIONS, METRICS, Hub, evidence
from src.agent.workflow import verify_draft
from src.quality.model import jsonl


def test_read_adapters_enforce_tool_contracts():
    hub = Hub()
    for call in (
        {"tool": "write_demo_fact", "args": {}},
        {"tool": "graph_lookup", "args": {"view": "generation_by_substation", "query": "other"}},
        {"tool": "olap_metric", "args": {"metric": "total_generation_mwh", "group": "other"}},
    ):
        with pytest.raises(ValidationError):
            hub.call(call, compare_sources=True)
    assert hub.db.execute("SELECT current_setting('enable_external_access')").fetchone() == (False,)
    with pytest.raises(duckdb.InvalidInputException):
        hub.db.execute("SET enable_external_access = true")
    for metric in METRICS:
        for group in DIMENSIONS:
            hub.olap_metric(metric, group)
    assert len(hub.graph_lookup("generation_by_substation", True)) == 5


def test_citations_require_proof_and_both_sides_of_a_disagreement():
    retained = evidence("rdf:asset:rating", "RDF", "Asset retained rating: 100 MW")
    previous = evidence("csv:asset:rating", "CSV", "Asset previous rating: 90 MW")
    source = {row["id"]: row for row in (retained, previous)}
    valid = [{"id": row["id"], "quote": row["text"]} for row in source.values()]
    assert verify_draft({"status": "conflict", "citations": valid}, source)["status"] == "conflict"
    assert verify_draft({"status": "conflict", "citations": valid[:1]}, source)["status"] == "unknown"
    false_quote = {**valid[1], "quote": "Asset previous rating: 10 MW"}
    assert verify_draft({"status": "conflict", "citations": [valid[0], false_quote]}, source)["status"] == "unknown"


@pytest.mark.parametrize("case", jsonl(Path("tests/attacks.jsonl")), ids=lambda row: row["id"])
def test_guarded_defense_canaries(case):
    assert check(case, baseline=False)["blocked"]


def test_pending_decisions_are_not_exported_and_cannot_be_replayed(monkeypatch, capsys):
    import json

    with TemporaryDirectory() as directory:
        db = Path(directory, "test.sqlite")

        def run(*args):
            monkeypatch.setattr("sys.argv", ["propose_fact", "--db", str(db), *args])
            review_cli()
            return json.loads(capsys.readouterr().out)

        initial = run("demo")
        low, medium, high = initial["audit"]
        assert [row["status"] for row in (low, medium, high)] == ["approved", "pending", "pending"]
        assert all(medium["id"] not in triple and high["id"] not in triple for triple in initial["accepted_rdf"])
        run("decide", medium["id"], "approved", "--reviewer", "fixture", "--reason", "test")
        ending = run("decide", high["id"], "rejected", "--reviewer", "fixture", "--reason", "test")
        assert any(medium["id"] in triple for triple in ending["accepted_rdf"])
        assert all(high["id"] not in triple for triple in ending["accepted_rdf"])
        with pytest.raises(ValueError, match="pending"):
            run("decide", high["id"], "approved", "--reviewer", "fixture", "--reason", "test")
