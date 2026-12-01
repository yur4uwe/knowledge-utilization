# Lab 15: Agent specification

The agent is a course-demo assistant for energy-system analysts and students.
It reads the Hub's frozen graph, public documentation and modeled dispatch
data. It does not report live telemetry or issue operational instructions.
It may select up to three read calls autonomously. An operator submits and
reviews knowledge proposals through the separate [local CLI](hitl.md).

## Tools and permissions

The executable JSON Schemas are in [`src/agent/tools.py`](../../src/agent/tools.py).
All argument objects reject extra keys. Strings are bounded to 240 characters.

| Tool | Required arguments | When to use | Data and limits |
| --- | --- | --- | --- |
| `graph_lookup` | `view`: `generation_by_substation`, `voltage_summary`, or `source_comparison`; `entity` for a comparison | RDF aggregates or recorded source discrepancies | Fixed SPARQL SELECT queries and exact lookup in the Lab 14 alternatives; at most 12 graph rows or 8 comparison rows |
| `hybrid_search` | `query`: string | Descriptive information or definitions | Public chunks only, five results, 900 characters per excerpt; Lab 10 BM25 + E5 + RRF |
| `olap_metric` | `metric`: catalog ID; `group`: `total`, `region`, or `technology` | Aggregate modeled dispatch statistics | Fixed catalog and allowed dimensions; at most 12 rows; an in-memory DuckDB copy of the tracked Parquet with external access disabled |

## Execution policy

`plan → retrieve → draft → verify`. Model output is data: only validated
structured tool requests reach the dispatcher. Evidence is separate from
tool definitions; results must be public. The verifier resolves each
citation ID and exact excerpt; SQL and graph citations require the entire
row. A conflict needs both recorded values, identified by source.

The request permits four graph nodes, two LLM stages, three tool requests
and six excerpts. The overall deadline is 75 seconds, checked before
dispatch and each model call; the subprocess timeout is at most 40 seconds
per call. Synchronous local retrieval may finish after its last deadline
check. Prompts have bounded input fields, and a 40,000-token measured
budget includes reported cache tokens. Since the CLI exposes no hard
per-request generation cap, an over-budget response is discarded and no
further model call is made.

No model shell, network tools, raw SQL/SPARQL, remote file lookup, database
update, cross-user access, or human approval on the user's behalf.
The OpenCode `summary` agent runs with its shipped deny-all tool policy;
the adapter rejects unexpected invocation events.

## Memory and audit

- **Working memory:** question, plan, returned evidence and verification
  for the current invocation only. No conversation state is passed
  between sessions.
- **Reference memory:** immutable course snapshots and a reusable in-process
  retrieval index for the lifetime of the process. No user data is added to it.
- **Evidence retention:** versioned evaluation traces and model audits are
  retained with the lab submission. Local review records persist until the
  operator archives or removes the SQLite file. These are explicit
  retention policies; the CLI does not run automatic cleanup.

The only hosted inputs for this lab are the course demo and synthetic
cases. The CLI has no authenticated multi-user interface; it is for
local use on the prepared data.
