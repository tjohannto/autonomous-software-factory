# Spec: Retry Budget Synchronized With Model Routing

## 1. Goal
Agents, especially the Coding Agent, may retry a failed task, but today the limits are scattered and inconsistent (contract: 3 retries per gate; QA and Security: a shared 3; proxy: "Tier 2, one retry, then Tier 1" with no upper bound; no limit on a coder's own test-and-fix cycles). One budget per task type, expressed as a tier escalation ladder, makes retries finite and keeps them in step with the "which model for which task" routing.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A single budget file `proxy/templates/retry-budget.example.json`: per task type an escalation ladder (`tier` + `attempts`), an inner-loop cap for producing agents, a no-progress rule, an optional cost cap and the exhausted action.
  * A stdlib-only decision function `proxy/retry_budget.py` that validates the budget file and returns the next step (tier and attempt number, or `BLOCKED` with a stop reason) from the attempt history of one work package.
  * Optional, backward-compatible log fields in `model-eval-schema.json` for attempt, budget, previous tier and stop reason.
  * Aligning the proxy doc, the collaboration contract §7 and the Coding, QA, Security and Scrum Master prompts with the budget file.
* **Out of Scope:**
  * An orchestrator or runtime that calls models (the factory stays prompt-based; the function is a reference for adapters and tests).
  * Changing which tier a task type starts on beyond what the existing routing and proxy doc already say.
  * Retries for gate roles themselves (QA verdict, Security review): they judge, they do not retry.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `proxy/PROXY_ARCHITECTURE.md` (tiers, Tier L rules, dynamic escalation), `proxy/templates/routing-local.example.yaml` (Tier L routing and `escalate_to`), `proxy/templates/model-eval-schema.json` (task types, log fields).
  * `docs/agent-collaboration-contract.md` §4 (handoff envelope with attempt number) and §7 (default of three rework retries; local budgets must define counting and escalation).
  * `tests/test_model_eval_schema.py` (existing consistency tests for the proxy templates).
* **Refactoring existing components:**
  * No code refactoring. Prompts and docs replace their hard-coded "3" with a reference to the budget file; the contract default stays 3 rework retries for code tasks.

## 4. Requirements
* **REQ-1:** Every producing task type in the eval schema has exactly one escalation ladder in the budget file. Ladders only move up in capability (L → 3 → 2 → 1), Tier L appears at most once, first and with one attempt, Tier L ladders match `routing-local.example.yaml`, gate tasks never appear, and code tasks allow 1 first attempt plus the contract default of 3 rework retries.
* **REQ-2:** For one work package, the decision function returns the next tier and attempt number while budget remains; moves to the next ladder step when a step's attempts are used up or the same failure repeats (no progress); and returns `BLOCKED` with stop reason `BUDGET_EXHAUSTED`, `NO_PROGRESS`, `COST_CAP` or `STOP_CONDITION` otherwise. QA and Security failures draw from the same budget.
* **REQ-3:** Producing agents cap their own test-and-fix cycles within one attempt (`inner_loop.max_iterations_per_attempt`) and hand off with a report instead of looping; the attempt counter is owned by the Scrum Master and shown as "Attempt X of N" in gate reports.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] A test validates the shipped budget file against all ladder rules and fails on a downward step, a second or non-first Tier L step, a gate task, an unknown task type or a missing producing task type.
  - [ ] `CODE_GEN` and `BUGFIX` have 4 attempts in total (Tier 2 ×2, then Tier 1 ×2).
* **For REQ-2:**
  - [ ] Tests cover: first attempt, staying on a tier, escalating after its attempts, early escalation on a repeated failure, `NO_PROGRESS` on the top step, `BUDGET_EXHAUSTED`, `COST_CAP` and an immediate `STOP_CONDITION`.
* **For REQ-3:**
  - [ ] The Coding Agent and Test Engineer prompts state the inner-loop cap and the hand-off behavior; QA, Security and Scrum Master prompts and contract §7 refer to the budget file instead of a hard-coded number.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/proxy/retry_budget.py --check .agents/skills/software-factory/proxy/templates/retry-budget.example.json`
* **Expected Result:** All regression tests and new tests pass; the budget check exits 0.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** No — the change adds a repository-owned config file, a pure decision function over it and prompt/doc text; it reads no untrusted input, touches no auth, secrets or personal data and adds no dependency.
* **Data handled:** none
* **Abuse cases (as testable ACs):**
  - [ ] A malformed budget file is rejected with a clear message and exit code 1, without a traceback.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (not security-relevant)
