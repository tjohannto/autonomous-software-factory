# Spec: Weekly Retrospective from Model-Eval Logs

* **Spec version:** v1
* **Human acceptance:** accepted by tjohannto, 2026-12-15, for v1

## 1. Goal
Every model call is logged to `logs/model-eval.jsonl`, including the retry-budget fields, but nobody evaluates it systematically. A recurring, read-only retrospective turns the log (and, if present, the execution traces from spec 09) into per-task-type and per-tier metrics and clearly marked improvement suggestions for tier routing and the retry budget, so humans can decide on changes with evidence.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A stdlib-only script `scripts/factory_retrospective.py` that reads `model-eval.jsonl` for a time window and writes a Markdown report: per task type and tier the first-time pass rate, average attempts, escalation rate, `stop_reason` distribution and cost per solved work package; plus, when trace files are given, the most frequent failure categories.
  * Suggestions derived from the metrics and the retry budget file, each marked as a suggestion and naming the concrete ladder entry (e.g. `task_types.CODE_GEN[0]`).
  * A workflow template `templates/workflows/factory-retrospective.example.yml` for consumer repositories: weekly `schedule` and `workflow_dispatch`, `contents: read` and `issues: write` only, updating one labelled report issue instead of creating one per run.
* **Out of Scope:**
  * Changing `retry-budget.example.json` or routing automatically (humans decide).
  * New telemetry beyond the existing eval schema; failure categories come only from optional trace files (spec 09).
  * Parsing free-text PR bodies or QA comments.
  * Running the workflow in the factory repository itself (it has no eval log); it ships as a template like `factory-sync.example.yml`.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `proxy/templates/model-eval-schema.json` (fields, task types, tiers, `stop_reason`), `proxy/retry_budget.py` (`load_budget`, `STOP_REASONS`), `proxy/templates/retry-budget.example.json`.
  * `scripts/check_trace.py` and `templates/execution-trace-schema.json` (spec 09) for reading trace failure categories.
  * `proxy/PROXY_ARCHITECTURE.md` (flywheel, efficiency score) and `templates/workflows/factory-sync.example.yml` (template conventions, pinned actions, least privilege).
* **Refactoring existing components:**
  * No. The script imports the budget loader and the trace reader instead of re-implementing them.

## 4. Requirements
* **REQ-1:** The script reads the eval log robustly: empty files, blank lines, malformed JSON, non-object lines, unknown task types and older entries without the retry-budget fields never crash it; skipped lines are counted by reason in the report, and older entries fall back to `qa_result.attempts_needed`.
* **REQ-2:** For a given window (`--since`/`--until` or `--days`), the report lists per task type and per tier the metrics named in scope, groups calls into work packages by `task_id`, and lists failure categories when `--trace-dir` is given.
* **REQ-3:** With `--budget`, the report adds suggestions against the ladder, each above a minimum sample size and labelled as a suggestion for human review: start on a higher tier when most work packages escalate beyond the first step; shrink a step or a ladder whose budget is never used up; review task types with frequent `BUDGET_EXHAUSTED` or `NO_PROGRESS`.
* **REQ-4:** The workflow template runs weekly and on demand with `contents: read` and `issues: write` only and updates a single open report issue found by label, creating it only if none exists.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] Tests feed empty, malformed, non-object and old-format lines; the script exits 0 and reports the skipped counts.
  - [ ] A missing log file exits 1 with a clear message and no traceback.
* **For REQ-2:**
  - [ ] A golden-file test runs the script on a fixture log, fixture traces and the shipped budget for a fixed window and compares the output byte for byte with `tests/fixtures/retrospective/expected-report.md`.
* **For REQ-3:**
  - [ ] Tests show each suggestion rule firing on a crafted log, naming the ladder entry, and staying silent below the minimum sample size.
* **For REQ-4:**
  - [ ] A test checks the template for `schedule`, `workflow_dispatch`, exactly the permissions `contents: read` and `issues: write`, and an update-or-create step keyed on one label.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/scripts/factory_retrospective.py --log tests/fixtures/retrospective/model-eval.jsonl --trace-dir tests/fixtures/retrospective/trace --budget .agents/skills/software-factory/proxy/templates/retry-budget.example.json --since 2026-12-01 --until 2026-12-08`
* **Expected Result:** All regression and new tests pass; the command prints the expected report and exits 0.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — adds a CI workflow template with `issues: write` on `GITHUB_TOKEN` and publishes data derived from log files into an issue.
* **Data handled:** internal (model names, task types, costs, task IDs); no personal data
* **Abuse cases (as testable ACs):**
  - [ ] Log or trace values outside the schema enums (e.g. Markdown, HTML or `@mentions` in `task_type` or `stop_reason`) never appear verbatim in the report; they are counted as skipped or `other` (CWE-117).
  - [ ] Free-text fields such as `model_used` and `task_id` are not printed in the report.
  - [ ] The workflow template grants no permission beyond `contents: read` and `issues: write`, checks out without persisted credentials and passes no untrusted value through `${{ }}` into a shell.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy data date 2026-07-29 (`secure-coding-isms`). ISCC-08.04.24.03 (`test_release/build_release/cicd_integrity`: least privilege for CI, pipeline definitions versioned and reviewed); guide `coding/logging` (CWE-117 output neutralisation, CWE-779). Residual risk: actions are pinned by major tag like the factory's other workflows, not by SHA; the report is visible to everyone who can read the consumer repository's issues.
