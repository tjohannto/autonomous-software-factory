# Spec: PR Gate Evidence Check

## 1. Goal
The factory's REVIEW gates (RED/GREEN TDD certification, Security Gatekeeper verdict, hermetic dependencies) exist only as prompt instructions, so a factory PR can reach `dev` with the evidence missing or left as template text. A deterministic CI check makes missing evidence visible and fails the PR before merge.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A stdlib-only script `.agents/skills/software-factory/scripts/check_pr_evidence.py` that checks a PR body (plus the list of changed files) for the required gate evidence.
  * Machine-readable but human-readable marker lines in the factory PR template `templates/pr-template.md`.
  * A workflow `.github/workflows/factory-gates.yml` that runs the script on pull requests to `dev`.
* **Out of Scope:**
  * Verifying that the evidence is *true* (re-running RED against the skeleton, reading `security_review.md`). The check proves that evidence is declared, not that a role ran (contract §5–6).
  * Spec content validation (separate story: spec validator) and making the security-scope declaration mandatory in specs (separate story).
  * Changes to `README.md`, `.github/workflows/tests.yml`, the spec template and agent prompts.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `templates/pr-template.md` — the existing sections (Spec Reference, Red-Green TDD, Security Review) receive the markers; no new sections.
  * `prompts/qa-agent.md` (RED/GREEN, hermetic dependency guard), `prompts/security-agent.md` (verdicts), `docs/agent-collaboration-contract.md` §5–6 (automation may check evidence, never replace a role or human approval).
  * `.agents/skills/lean-review/scripts/lean-precheck.py` — precedent for a stdlib-only deterministic check script in a skill's `scripts/` folder.
  * `.github/workflows/tests.yml` — precedent for workflow layout and minimal permissions.
* **Refactoring existing components:**
  * No. `pr-template.md` gains marker lines; the existing checkboxes stay. `.github/pull_request_template.md` gains one optional, comment-guided section (see REQ-1).

## 4. Requirements
* **REQ-1 (Which PRs are checked):** A PR is checked when it changes a code path (default prefix `src/`, configurable with `--code-prefix`) or a dependency manifest, or when its body references a spec (`**Spec File:**` marker). All other PRs (docs, prompts, templates, tests only) are skipped with exit code 0 and a "skipped" message. This repository's own PRs follow the same rule, so its PR template carries an optional evidence section for PRs that change `src/`.
* **REQ-2 (Evidence checks):** For a checked PR the script fails (exit 1) and names every missing item when:
  * the `**Spec File:**` marker is missing, is a placeholder, is not a path `specs/<name>.md`, or the file does not exist in the checked-out repository;
  * the `**RED evidence:**` or `**GREEN evidence:**` marker is missing or a placeholder; RED evidence must mention a failure (`fail`/`error`), GREEN evidence a pass (`pass`/`OK`/`0 failures`);
  * the `**Gate verdict:**` marker is not exactly one of `PASS`, `BLOCKED`, `NOT CHECKED (<reason>)`; `BLOCKED` fails; `NOT CHECKED (…)` fails if the referenced spec declares `Security-relevant: Yes`;
  * a dependency manifest changed (`requirements*.txt`, `pyproject.toml`, `package.json`, `pom.xml`, `build.sbt`, `build.gradle*`, matched on file name) and the `**New dependencies:**` marker is missing, a placeholder, or a bare `None` without a reason.
* **REQ-3 (CI):** `.github/workflows/factory-gates.yml` runs the script on `pull_request` events to `dev` (opened, edited, synchronize, reopened, ready_for_review) with `contents: read` only, passing the PR body through an environment variable and the changed files via `git diff`.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] A PR changing only `README.md` with an empty body exits 0 and prints that it was skipped.
  - [ ] A PR changing `src/…` or a manifest, or whose body references a spec, is checked.
* **For REQ-2:**
  - [ ] A body filled from `pr-template.md` with real evidence and an existing spec exits 0.
  - [ ] Each failure type (missing/placeholder/non-existent spec, missing/placeholder RED, missing/placeholder GREEN, invalid verdict, `BLOCKED`, `NOT CHECKED` on a security-relevant spec, undeclared dependency) exits 1 with a message naming the item.
  - [ ] The unfilled `pr-template.md` itself fails (template placeholders are not evidence).
* **For REQ-3:**
  - [ ] The workflow uses `pull_request` (not `pull_request_target`), `permissions: contents: read`, and never interpolates `github.event.pull_request.body` into a `run:` script.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v`
* **Expected Result:** All existing tests and the new `tests/test_check_pr_evidence.py` pass; no new dependencies.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — processes untrusted input (attacker-controllable PR body and file names) inside a CI workflow (script injection, CWE-78 / OWASP CICD-SEC-4 class).
* **Data handled:** none beyond public PR metadata (body text, changed file names).
* **Abuse cases (as testable ACs):**
  - [ ] The PR body is passed to the script via an environment variable / stdin, never via `${{ }}` inside `run:`; the workflow runs on `pull_request` with read-only `contents` permission and does not persist checkout credentials.
  - [ ] A spec path with `..` or outside `specs/` (e.g. `specs/../README.md`) is rejected and not read.
  - [ ] The script does not echo PR body text to stdout (avoids GitHub Actions workflow-command injection such as `::stop-commands::`); only validated spec paths and fixed messages are printed.
  - [ ] A PR body that claims evidence does not bypass the human-approval gates: the check only reports presence of evidence and never sets an approval state.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy data date 2026-07-29 (`get_data_last_update`). Guide lookups: Policy guidance: NOT CHECKED (policy MCP server disconnected during guide search).
