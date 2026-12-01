import json
import shutil

import pytest
from rdflib import Graph, Literal
from rdflib.namespace import XSD as xsd

from src.quality.dedup import ENERGY, GOLD, merge, read_csv, records, unmerge, write_csv
from src.quality.gate import inspect
from src.quality.model import jsonl
from src.quality.snapshot import BASELINE, CLEANED, FILES, write_jsonl
from src.graph.store import GraphStore


def test_cleaned_snapshot_passes():
    failures = inspect(CLEANED)
    assert not any(failures.values()), failures


def test_csv_fallback_uses_lab09_endpoints():
    store = GraphStore(use_neo4j=False)
    start = "Substation_Zakhidnoukrainska_750kV"
    triples = store.extract_subgraph_local([start], max_hops=1, max_triples=8)
    assert any(triple["source_id"] == start for triple in triples)
    assert all(triple["rel_props"]["source"] for triple in triples)


def test_reference_split_and_unmerge():
    items = records(BASELINE)
    gold = read_csv(GOLD)
    by_split = {}
    for split in ("dev", "test"):
        rows = [row for row in gold if row["split"] == split]
        assert len(rows) == 50
        assert {row["duplicate"] for row in rows} == {"0", "1"}
        by_split[split] = {items[row[side]]["id"] for row in rows for side in ("left", "right")}
    assert by_split["dev"].isdisjoint(by_split["test"])
    assert unmerge(merge(items)) == items


@pytest.mark.parametrize("rule", ["POWER", "JSON-SCHEMA", "CSV-EDGE-ENDS"])
def test_injected_defect_is_detected(tmp_path, rule):
    for name in FILES:
        shutil.copyfile(CLEANED / name, tmp_path / name)
    if rule == "POWER":
        path = tmp_path / "kb.ttl"
        graph = Graph().parse(path)
        graph.set((ENERGY.Pokrovska_Solar_SES, ENERGY.hasRatedActivePowerMW, Literal(-1.0, datatype=xsd.double)))
        graph.serialize(path, format="turtle")
    elif rule == "JSON-SCHEMA":
        path = tmp_path / "corpus.jsonl"
        chunks = jsonl(path)
        chunks[0]["sensitivity"] = "invalid"
        write_jsonl(path, chunks)
    else:
        path = tmp_path / "relationships.csv"
        edges = read_csv(path)
        edges[0]["end_id"] = "missing-fixture-node"
        write_csv(path, edges)
    findings = inspect(tmp_path)[rule]
    print(f"{rule}: {json.dumps(findings, ensure_ascii=False)}")
    assert len(findings) == 1
