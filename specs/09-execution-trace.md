# Spec: Execution Trace per Work Package

* **Spec version:** v1
* **Human acceptance:** accepted by tjohannto, 2026-12-15, for v1

## 1. Goal
Contract §5 says a status change alone is not proof that a role ran, yet nothing records which role ran on which work package, with which model and tier, on which artifact versions and with what outcome. A small, append-only trace per work package, plus a deterministic checker that finds gaps in it, makes the handoff chain auditable without adding a runtime.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A trace record format (JSON Lines, one line per handoff or decision) documented as `templates/execution-trace-schema.json`: role, state transition (`INTAKE` … `FINALIZE`/`BLOCKED`), input and output artifact versions, model and tier, attempt X of N, status signal and failure category, timestamp, and human decisions (handle, decision, time). Records link to `model-eval.jsonl` by `task_id`. Consumer repositories keep one file per work package, e.g. `logs/trace/<wp_id>.jsonl`.
  * A stdlib-only checker `scripts/check_trace.py` that validates trace files against the schema and reports gaps: a state reached without the roles it requires, GREEN without a prior RED, FINALIZE without human acceptance, attempts beyond the retry budget, and broken state continuity.
  * The Scrum Master (owner), Coding, Test Engineer, QA and Security prompts say when and what to append; contract §4 references the trace.
* **Out of Scope:**
  * A runtime or orchestrator writing the trace automatically.
  * Prompts, code, diffs or model output in the trace.
  * Making `check_pr_evidence.py` or CI read the trace (possible follow-up).

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `proxy/retry_budget.py` (`load_budget`, `ladder_for`, `GATE_TASKS`) for the attempt bound; `proxy/templates/model-eval-schema.json` (task types, tiers, `task_id`).
  * `docs/agent-collaboration-contract.md` §4 (handoff envelope), §5 (states and transitions), §6 (spec acceptance), §7 (retries).
  * Status signals already used by the prompts (`KICKOFF_READY`, `TESTS_READY`, `IMPLEMENTATION_READY`, `VERIFIED`, `QA_FAILED`, `SECURITY_VERIFIED`, `SECURITY_FAILED`, `HUMAN_DECISION_REQUIRED`, `SPEC_BLOCKED`) and QA failure categories.
  * Exit-code and output conventions of `scripts/validate_spec.py` and `scripts/check_pr_evidence.py`.
* **Refactoring existing components:**
  * No. The checker derives allowed fields and enums from the schema file, so schema and checker cannot drift. Prompts gain one short trace instruction each.

## 4. Requirements
* **REQ-1:** A documented, versioned trace schema whose records carry only allow-listed fields: identifiers, role, `from_state`/`to_state`, artifact IDs and versions, model, tier, task type, attempt and budget, TDD phase, status signal, failure category, stop reason, timestamp and an optional human decision with a handle.
* **REQ-2:** The checker reports, per file and line, schema violations and these gaps: reaching `READY` without a Scrum Master entry and a human spec acceptance; reaching `REVIEW` without Coding and Test Engineer entries; reaching `ACCEPTED` without a QA `VERIFIED` entry (and without `SECURITY_VERIFIED` when the work package is declared security-relevant); `GREEN` without an earlier `RED` for the same `task_id`; `FINALIZE` without a human `ACCEPT`; an attempt above `max_attempts` or above the task type's retry budget; a `from_state` that does not continue the previous state, or a transition the contract does not allow.
* **REQ-3:** No secrets, code or personal data beyond a handle are stored: unknown or denylisted fields (e.g. `code`, `diff`, `prompt`, `output`, `password`, `token`, `secret`, `api_key`, `email`) are rejected, handles must be plain pseudonymous handles (no `@`, no spaces), string values are length-limited and must not contain e-mail addresses, and the checker never echoes field values.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] `templates/execution-trace-schema.json` exists, is valid JSON, sets `additionalProperties: false` and shares task types and tiers with `model-eval-schema.json` (tested).
* **For REQ-2:**
  - [ ] The checker exits 0 on a complete fixture trace and 1 on a broken fixture trace, naming each gap with file and line.
  - [ ] Unit tests cover each gap rule on its own, including the security-relevant variant and the budget bound with `--budget`.
  - [ ] Empty files, blank lines and malformed JSON lines are reported as errors without a traceback.
* **For REQ-3:**
  - [ ] Tests show that a denylisted field, an unknown field, a handle with `@`, an e-mail address in a value and an over-long value are rejected, and that the rejected value does not appear in the checker output.
  - [ ] Scrum Master, Coding, Test Engineer, QA and Security prompts and contract §4 state when and what to append and the data rule.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v`, `python3 .agents/skills/software-factory/scripts/check_trace.py --budget .agents/skills/software-factory/proxy/templates/retry-budget.example.json tests/fixtures/trace/complete.jsonl` (exit 0) and the same on `tests/fixtures/trace/broken.jsonl` (exit 1)
* **Expected Result:** All regression and new tests pass; the complete trace is accepted, the broken trace is rejected with every planted gap reported.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — defines an audit record that names human decision makers (personal data: handle) and a checker that parses untrusted files and must not leak their content.
* **Data handled:** internal (process metadata); personal data limited to a pseudonymous handle per human decision
* **Abuse cases (as testable ACs):**
  - [ ] A record carrying source code, a prompt, model output, a secret-like field or an e-mail address is rejected (data minimisation).
  - [ ] A malformed, binary or huge line produces an error message with file and line but no traceback and no echo of its content (CWE-117, CWE-779).
  - [ ] A trace that claims `ACCEPTED` or `FINALIZE` without the required gate or human entries fails, so a status line alone cannot pass as proof.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy data date 2026-07-29 (`secure-coding-isms`). ISREQ-08.05.23 (Log Content); guide `coding/logging` (ISCC-08.05.23.01–03; CWE-117, CWE-779: no PII such as usernames or e-mail, prefer reference IDs; structured records; ISO 8601 UTC timestamps; sanitise before logging). Residual risk: a handle may still identify a person; the trace documents that teams should use a pseudonymous handle or reference ID and define retention. The trace is not tamper-proof; it is evidence in the repository's history, not a dedicated audit log platform.
