# Lab 14 model audit

- `calls.jsonl`: 64 generation calls and 31 faithfulness judging calls. Each
  run is keyed by request content and prompt version. The `/after` suffix
  identifies an independent request for the cleaned run.
- `expert.jsonl`: four difficult non-duplicate decisions, a review of six
  proposed corrections, and a separate review of 30 local-source records.
  The final accuracy review used numbered rows (`accuracy-review-v2`) to
  avoid the identifier transcription errors in v1. The structured digest is
  `quality/evidence/expert/expert_review.json`.
- Model: `openai/gpt-5.6-luna#none`, headless OpenCode v2.4.2. The hosted
  interface does not expose a temperature or model seed; both are `null` in the
  log. Seed 14 belongs to the data sampling, not generation.
- Records retain timestamps, exact prompts, raw events, parsed outputs, retry
  status, and a human-decision field. Human review is pending; repository
  evidence and reproducible checks are recorded in `claims/lab14.csv`,
  `quality/conflicts.md`, and `quality/evidence/accuracy/accuracy_*.csv`.
