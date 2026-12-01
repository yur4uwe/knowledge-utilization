"""Build the cleaned Lab 14 snapshot without mutating Labs 8–11."""

import json
import shutil
from pathlib import Path

from rdflib import Graph, Literal, URIRef

from src.quality.dedup import ENERGY, merge, read_csv, records, unmerge, write_csv
from src.quality.model import jsonl


BASELINE = Path("data")
CLEANED = Path("data/lab14/cleaned")
FILES = ("kb.ttl", "nodes.csv", "relationships.csv", "corpus.jsonl")


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def build():
    CLEANED.mkdir(parents=True, exist_ok=True)
    source_records = records(BASELINE)
    entities = merge(source_records)
    assert unmerge(entities) == source_records
    write_jsonl(CLEANED / "entity_provenance.jsonl", entities.values())
    graph = Graph().parse(BASELINE / "kb.ttl")
    nodes = []
    alternatives = []
    for csv_record in read_csv(BASELINE / "nodes.csv"):
        ident = csv_record["id"]
        entity = entities[ident]
        node = {key: value for key, value in csv_record.items() if key != "source"}
        node["tripTimeMS"] = ""
        if node["label"] == "ProtectionDevice" and float(node["dgaH2Ppm"]):
            node["tripTimeMS"] = str(int(float(node["dgaH2Ppm"])))
            node["dgaH2Ppm"] = "0.0"
        if node["type"] in {"RelayProtectionAction", "PrimaryFrequencyControl"}:
            node["label"] = "SystemProcess"
        rdf_record = entity["sources"].get(f"rdf:{ident}")
        if rdf_record is not None:
            subject = URIRef(rdf_record["iri"])
            if node["label"] == "Transformer":
                rated = graph.value(subject, ENERGY.hasRatedActivePowerMW)
                if isinstance(rated, Literal):
                    node["capacityMW"] = str(rated)
            if node["label"] == "PowerConsumer":
                status = graph.value(subject, ENERGY.hasOperatingStatus)
                if isinstance(status, Literal):
                    node["status"] = str(status)
        for field, old in csv_record.items():
            if node[field] != old:
                alternatives.append({
                    "id": ident, "property": field, "previous": old, "retained": node[field],
                    "previous_source": f"data/nodes.csv#{ident}",
                    "retained_source": (
                        f"data/kb.ttl#{ident}" if field in {"capacityMW", "status", "label"}
                        else "src/graph/generate_data.py"
                    ),
                })
        nodes.append(node)
    write_csv(CLEANED / "nodes.csv", nodes)
    edges = read_csv(BASELINE / "relationships.csv")
    for edge in edges:
        # The source generator assigns this timestamp by default; it is not observation evidence.
        if edge["validFrom"] == "2026-01-01T00:00:00Z":
            edge["validFrom"] = ""
    write_csv(CLEANED / "relationships.csv", edges)
    chunks = jsonl(BASELINE / "corpus.jsonl")
    for chunk in chunks:
        if chunk["id"] == "doc11_bess_frequency_response_c02_p1":
            chunk["text"] += (
                " Наведений час описує перехід самого BESS від заряду до максимального розряду. "
                "Він не встановлює загального нормативу повної активації послуги FFR."
            )
    write_jsonl(CLEANED / "corpus.jsonl", chunks)
    shutil.copyfile(BASELINE / "kb.ttl", CLEANED / "kb.ttl")
    write_jsonl(CLEANED / "alternatives.jsonl", alternatives)


if __name__ == "__main__":
    build()
