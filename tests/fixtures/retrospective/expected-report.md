# Factory retrospective

Window: 2026-12-01 to 2026-12-08 (UTC, end exclusive). Log entries in window: 22; skipped lines: 7; outside window: 1.

> Suggestions are for human review only. This report changes nothing; tier routing and the retry budget stay a human decision.

## Work packages per task type

| Task type | Work packages | First-time pass | Avg attempts | Escalation rate | Solved | Cost per solved WP (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CODE_GEN | 5 | 20% | 2.8 | 80% | 3 | 3.47 |
| BUGFIX | 2 | 50% | 1.5 | 0% | 2 | 0.55 |
| PR_FORMAT | 5 | 100% | 1.0 | 0% | 5 | 0.00 |

Cost per solved work package counts the cost of all work packages of the task type, solved or not.

## Calls per task type and tier

| Task type | Tier | Calls | Work packages | Solved on this tier | Cost (USD) |
| --- | --- | ---: | ---: | ---: | ---: |
| CODE_GEN | 1 | 6 | 4 | 2 | 7.20 |
| CODE_GEN | 2 | 8 | 5 | 1 | 3.20 |
| BUGFIX | 2 | 3 | 2 | 2 | 1.10 |
| PR_FORMAT | L | 5 | 5 | 5 | 0.00 |

## Stop reasons

| Task type | BUDGET_EXHAUSTED | NO_PROGRESS | COST_CAP | STOP_CONDITION |
| --- | ---: | ---: | ---: | ---: |
| CODE_GEN | 1 | 1 | 0 | 0 |

## Failure categories (execution traces)

Trace files: 2; invalid entries ignored: 1.

| Failure category | Count |
| --- | ---: |
| TEST_FAILURE | 2 |
| CODE_DUPLICATION | 1 |
| SECURITY_ALERT | 1 |

## Suggestions

- Suggestion: CODE_GEN: 4/5 work packages (80%) left the first ladder step (`task_types.CODE_GEN[0]`: tier 2, 2 attempts). Consider starting on tier 1.
- Suggestion: CODE_GEN: 2/5 work packages (40%) stopped with BUDGET_EXHAUSTED or NO_PROGRESS. Review spec quality and handoffs before enlarging `task_types.CODE_GEN` (4 attempts).
- Suggestion: PR_FORMAT: the budget was never exhausted; at most 1 of 3 attempts used. `task_types.PR_FORMAT` could shrink to 1 attempt. The last step `task_types.PR_FORMAT[2]` (tier 2) was never reached.

## Skipped log lines

| Reason | Lines |
| --- | ---: |
| blank line | 1 |
| invalid tier | 1 |
| invalid timestamp | 1 |
| malformed JSON | 1 |
| missing task_id | 1 |
| not a JSON object | 1 |
| unknown task_type | 1 |
