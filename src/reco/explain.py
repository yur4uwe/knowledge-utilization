"""Validate five hosted paraphrases of public recommendation paths."""

import argparse
import json
from pathlib import Path

from src.agent.model import Model
from src.quality.model import append
from src.reco.catalog import AS_OF, EVIDENCE, Catalog
from src.reco.recommend import Recommender, paraphrases


AUDIT = Path("docs/llm_log/lab16/paraphrases.jsonl")
PROMPT_VERSION = "lab16-path-v1"


def explain(model, item):
    path = item["path"]
    allowed = paraphrases(path)
    prompt = (
        "Paraphrase the graph path in Ukrainian. Return {\"explanation\": \"...\"}. "
        "Use one of the two allowed realizations exactly. Do not add entities, relationships, "
        "instructions, or claims about why the document was ranked.\n"
        f"Graph path: {json.dumps(path, ensure_ascii=False)}\n"
        f"Allowed realizations: {json.dumps(allowed, ensure_ascii=False)}"
    )
    call = model.call(PROMPT_VERSION, prompt, timeout=45)
    value = call["value"] if call["ok"] else None
    accepted = value is not None and value.keys() == {"explanation"} and value["explanation"] in allowed
    return {
        "document": item["id"], "path": path, "audit_id": call["key"],
        "accepted": accepted, "source": "hosted" if accepted else "local_template",
        "explanation": value["explanation"] if accepted else allowed[0],
        "validation": "exact_path_realization" if accepted else call["error"] or "paraphrase_outside_path",
        "human_decision": "pending",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=AUDIT)
    args = parser.parse_args()
    catalog = Catalog()
    recommender = Recommender(catalog)
    selected = {}
    for topic in catalog.topics:
        for item in recommender.recommend("", topic, "public", AS_OF, 2)["items"]:
            selected.setdefault(item["id"], item)
    items = list(selected.values())[:5]
    if len(items) != 5 or any(catalog.documents[item["id"]].sensitivity != "public" for item in items):
        raise ValueError("Expected five different public recommendations")
    model = Model(args.audit)
    rows = [explain(model, item) for item in items]
    output = EVIDENCE / "explanations.jsonl"
    output.write_text("", encoding="utf-8")
    for row in rows:
        append(output, row)
    print(f"Hosted path-grounding: {sum(row['accepted'] for row in rows)}/{len(rows)}.")


if __name__ == "__main__":
    main()
