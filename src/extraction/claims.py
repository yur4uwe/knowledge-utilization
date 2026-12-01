"""Register the held-out LLM claims in the Hub's existing claim ledger."""

import csv
import re
import subprocess
from pathlib import Path

from src.extraction.corpus import read_jsonl
from src.extraction.extract_llm import selected_document_attempts


LEDGER = Path("docs/verification/claims/lab13.csv")
CLAIM_ID = re.compile(r"lab13-\d+")


def cli(*args):
    return subprocess.check_output(["./docs/verification/claim.bash", *args], text=True).strip()


def scoped_candidates():
    for doc in read_jsonl("docs/llm_log/lab13/llm-test.jsonl"):
        selected = selected_document_attempts(doc)
        for row in (row for call in selected for row in call["accepted"]):
            location = f"{doc['doc_id']}:{row['subject']['start']}:{row['object']['start']}"
            yield (
                f"{row['subject']['text']} — {row['relation']} → {row['object']['text']} [{location}]",
                row["source"], "pending",
                f"{doc['doc_id']} [{row['evidence_start']},{row['evidence_end']}): "
                "exact quote, vocabulary and offsets valid; semantic decision pending.",
            )
        rejected = (row for call in selected for row in call["rejected"])
        for index, row in enumerate(rejected, 1):
            proposal = row["proposal"]
            label = str(proposal) if isinstance(proposal, dict) else repr(proposal)
            yield (
                f"Rejected proposal {doc['doc_id']}/{index}: {' '.join(label.split())}",
                doc["source"], "rejected", " ".join(row["reason"].split()),
            )


def main():
    candidates = list(scoped_candidates())
    if LEDGER.exists():
        cli("use", "lab13")
    else:
        cli("init", "lab13")
    with LEDGER.open(encoding="utf-8") as file:
        existing = {row["claim"]: row for row in csv.DictReader(file)}
    for claim, source, status, comment in candidates:
        previous = existing.get(claim)
        if previous and previous["source"]:
            continue
        if previous:
            claim_id = previous["id"]
        else:
            level = "V2" if status == "pending" else "V1"
            created = cli("new", "fact", claim, "--level", level, "--status", status)
            claim_id = CLAIM_ID.search(created)[0]
        cli("update", claim_id, "--source", source, "--comment", comment)
        existing[claim] = {"id": claim_id, "source": source}
    print(cli("stats"))


if __name__ == "__main__":
    main()
