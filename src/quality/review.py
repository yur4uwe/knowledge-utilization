"""Ask the Lab 14 LLM expert to assess disputed candidate matches and corrections."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rdflib import Graph

from src.quality.dedup import read_csv, records
from src.quality.model import Model, jsonl
from src.quality.profile import accuracy_sample, projection_fields
from src.quality.rag import judge_value
from src.quality.snapshot import BASELINE
from src.retrieval.corpus import clean_text


def review_accuracy(model):
    graph = Graph().parse(BASELINE / "kb.ttl")
    nodes = {row["id"]: row for row in read_csv(BASELINE / "nodes.csv")}
    chunks = {row["id"]: row for row in jsonl(BASELINE / "corpus.jsonl")}
    inputs = []
    for kind, ident, evidence in accuracy_sample():
        if kind == "graph":
            values = {field: {"reference": reference, "projection": projection}
                      for field, reference, projection in projection_fields(nodes[ident], graph)}
        else:
            values = {
                "text": {"reference": clean_text(Path(evidence).read_text(encoding="utf-8")),
                         "projection": chunks[ident]["text"]},
            }
        inputs.append({"id": ident, "kind": kind, "source": evidence, "values": values})
    batches = [inputs[index:index + 5] for index in range(0, len(inputs), 5)]

    def assess(batch):
        # Numbered rows avoid transcription errors in long transliterated IDs.
        original_ids = {str(number): row["id"] for number, row in enumerate(batch, start=1)}
        numbered = [{**row, "id": number} for number, row in zip(original_ids, batch)]

        def validate(output):
            rows = judge_value(output)
            if len(rows) != len(batch) or {row["claim"] for row in rows} != original_ids.keys():
                raise ValueError("Expected one verdict per supplied row number")
            return rows

        verdicts = model.call(
            f"accuracy-review-v2/{batch[0]['id']}",
            "Independently check the projection against the supplied local reference. "
            "Judge fidelity only, never whether the reference reflects the real world. "
            "For graph records, all supplied fields must match; compare numeric strings by value, "
            "and treat null or empty as missing. For corpus rows, check that the projected "
            "text is an excerpt of the reference, ignoring whitespace wrapping. "
            'Return JSON [{"claim":"1","supported":true,"reason":"..."}]. '
            "The `claim` field is the row's ID, a string from 1 through 5. "
            "Return one verdict per numbered row.\n" + json.dumps(numbered, ensure_ascii=False),
            validate,
        )
        return [{**row, "claim": original_ids[row["claim"]]} for row in verdicts]

    with ThreadPoolExecutor(max_workers=3) as pool:
        return [row for batch in pool.map(assess, batches) for row in batch]


def main():
    model = Model(Path("docs/llm_log/lab14/expert.jsonl"))
    items = records(BASELINE)
    pairs = read_csv(Path("data/lab14/pairs_gold.csv"))
    selected = []
    for split in ("dev", "test"):
        negative = [row for row in pairs if row["split"] == split and row["duplicate"] == "0"]
        selected.extend(negative[:2])
    evidence = [
        {side: {key: items[row[side]][key] for key in ("id", "name", "type", "voltageKV")}
         for side in ("left", "right")} for row in selected
    ]
    corrections = [
        "The RDF source records 1000 MW on each of the two transformer IDs; the CSV export drops those values to 0. Copy the RDF values as projection fidelity, without claiming real-world nameplate accuracy.",
        "RDF distinguishes separate operating status values for two consumers; the CSV generator substitutes CONNECTED for both. Preserve the RDF status values.",
        "The generator populates dgaH2Ppm with an integer trip time for protection rows. Move it to tripTimeMS; retain genuine transformer DGA readings.",
        "The generator assigns one default timestamp for all rows without a supplied date, whereas the mapping document defines validFrom as a telemetry capture date. Treat those defaults as unknown, preserving separately any supplied dates.",
        "The imported RDF action and frequency-control process are labelled ProtectionDevice. Use SystemProcess in the projection, leaving hardware rows unchanged.",
        "The BESS corpus section's charge-to-discharge timing is equipment response and does not establish a universal procurement deadline for FFR.",
    ]
    instruction = 'Return only JSON [{"claim":"...","supported":true,"reason":"..."}].'
    requests = {
        "pair-judge-v1": "For each pair decide whether it describes the same physical asset. Consider site, unit, and endpoints. "
        "Use claim to identify the pair; supported means same asset. " + instruction + "\n"
        + json.dumps(evidence, ensure_ascii=False),
        "correction-review-v1": "Assess whether each proposed correction follows from the supplied comparison of evidence. "
        "Flag assumptions, unverified measurements, and cases that need owner review. "
        + instruction + "\n" + json.dumps(corrections, ensure_ascii=False),
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(zip(requests, pool.map(lambda key: model.call(key, requests[key], judge_value), requests)))
    results["accuracy-review-v2"] = review_accuracy(model)
    output = Path("docs/lab14/evidence/expert/expert_review.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
