# Lab 16 model audit

| Journal | Prompt version | Inputs | Verification outcome |
|---|---|---|---|
| [`paraphrases.jsonl`](paraphrases.jsonl) | `lab16-path-v1` | Five public paths with document ID, concept and topic; two allowable renderings per path | Five accepted, zero fallbacks; exact path checks in [`explanations.jsonl`](../../lab16/evidence/explanations.jsonl) |
| [`whitepaper.jsonl`](whitepaper.jsonl) | `lab16-risk-draft-v1` | Public regulatory identifiers and a synthetic course-demo description | Draft checked against Commission Article 6 and Annex III, NIST AI RMF and local artifacts; the whitepaper distinguishes implemented controls from proposed operational safeguards |

Both runs used OpenCode v2.4.2 and `openai/gpt-5.6-luna#none`. The CLI
does not expose generation temperature or seed; fields are `null`.
The seed 16 in the report is for dataset generation and bootstrapping.
Each call retains its full prompt, raw events, parsed output, usage,
timestamp and pending human decision. No non-public documents, user
identities, secrets, or real interaction data were sent.

OpenCode also assisted with the plan, implementation and report. The lab
report records how repository checks and execution evidence were used to
verify the work. The 20-claim register is maintained with [`claim.bash`](../../verification/claim.bash);
19 verified, one rejected with reason. The author approved the corrected
reference-search mappings recorded in [the design notes](../../lab16/reco_design.md) (`lab16-20`, V3).
That review concerns the catalog links; it does not record decisions on
the hosted paraphrases.
