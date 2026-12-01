# Lab 15: Human approval for knowledge additions

[`src/agent/propose_fact.py`](../../src/agent/propose_fact.py) is a separate local
operator CLI. Its demo accepts proposals grounded in the frozen Lab 13
[EIA overview](https://www.eia.gov/energyexplained/electricity/).
It verifies the source URL, SHA-256 and exact character span, then validates
the RDF statement and provenance with
[`src/agent/proposal_shapes.ttl`](../../src/agent/proposal_shapes.ttl).

| Risk | Scope | Demo proposition | Rule |
| --- | --- | --- | --- |
| Low | Local annotation | Coal can be converted to electrical power | Auto-approve grounded annotation for staging |
| Medium | Shared reference | Natural gas can be converted to electrical power | Await a human decision |
| High | Operational use | Wind energy can be converted to electrical power | Await human decision; general reference alone does not justify operational use |

The SQLite approval update is atomic and only a `pending` proposal can
transition. A reviewer and reason are mandatory. Neither the graph agent
nor the OpenCode session can perform that transition. Only approved
statements appear in the staged RDF export; the existing Hub snapshots
are unaffected. The local write CLI trusts the operator account and
records the reviewer's supplied label.

The [demo export](evidence/hitl.json) contains proposal and
decision timestamps, scope, risk, source, status and accepted triples.

| Risk | Decision | Elapsed to decision |
| --- | --- | ---: |
| Low | Auto-approved; included in staging | 0 s |
| Medium | Student approved; EIA supports the shared reference fact | 495.54 s |
| High | Student rejected; EIA supplies no operational evidence | 496.73 s |

Manual approval rate: **1/2 (50%)**. Mean elapsed time from proposal to
human decision: **496.13 s**, including the wait for review. The automatic
approval is counted separately. The staged export contains 18 triples
for the two accepted statements; the rejected statement is absent.
