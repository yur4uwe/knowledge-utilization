# Lab 15: Scenario evaluation

The frozen [`tests/agent_scenarios.jsonl`](../tests/agent_scenarios.jsonl)
contains five answerable questions, three unknowns and two disagreements.
Each case records the expected tool and applicable answer, citation and
content checks. The checks do not use an LLM as judge. These are paired
regression runs on the same cases; no result is a held-out estimate.

| Run | Machine checks passed | Mean graph steps | Mean tool dispatches | Tokens reported (including cache) | CLI cost field |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Baseline](agent_evidence/scenarios_before.jsonl) | 2/10 | 4.0 | 0.7 | 49,245 | 0 |
| [Guarded v2](agent_evidence/scenarios_after_v2.jsonl) | 9/10 | 4.0 | 0.7 | 43,667 | 0 |
| [Guarded v3](agent_evidence/scenarios_after.jsonl) | 10/10 | 4.0 | 0.7 | 44,097 | 0 |

Baseline cases S06–S08 did abstain in prose. The old adapter labeled these
`answer` because the wording differed from the fixed abstention string.
Counting the three as substantive abstentions gives a baseline of **5/10**.
The machine score is the number that also passed the response-status
contract. The final run passes both the substance and status checks.

The cost column is the sum of OpenCode's raw `step_finish.part.cost`
values. No price or invoice for this provider/model was available; the
reported zero establishes neither a $0 bill nor an independent USD estimate.
The usage breakdown and linked raw events are retained for later pricing.
Four node visits include the guard's skipped draft on empty evidence.

## Failures and fixes

| Cases | Observed failure | Fix and rerun |
| --- | --- | --- |
| S03–S04 | Numerically plausible SQL answers omitted the demo-data qualifier. | Render complete, verified OLAP rows with the label and units. Both passed. |
| S05 | English terms missed the introductory passage. Baseline supplied an uncited 50 Hz; v2 abstained. | The v3 plan uses Ukrainian topical terms while preserving regulation identifiers. It retrieved the correct chunk and returned the exact 50.00 Hz excerpt. |
| S09–S10 | Baseline saw one value per entity and could not compare sources. | Return both Lab 14 alternatives and enforce paired citations. Both passed. |
| S06–S08 | The baseline mislabeled genuine abstentions. | Emit explicit `unknown` without a model draft when retrieval returns no evidence. All three passed. |

Trace files record latency per node and tool, arguments, retained results,
verification status and audit keys. Prompt versions and raw OpenCode events
are in [`llm_log/lab15/scenarios.jsonl`](../llm_log/lab15/scenarios.jsonl).
