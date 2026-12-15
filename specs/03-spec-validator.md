# Spec: Deterministic Spec Validator

## 1. Goal
Factory specs are currently checked only by prompt-based review, so structural gaps (missing sections, leftover template placeholders, no security-scope declaration) slip through. A deterministic validator lets authors and CI catch these gaps before a spec reaches the human approval gate.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A stdlib-only CLI `.agents/skills/software-factory/scripts/validate_spec.py` that checks one or more spec files against the structure of `templates/spec-template.md`.
  * A CI workflow that runs the validator on specs added or changed in a pull request to `dev`.
* **Out of Scope:**
  * Judging content quality (whether requirements are sensible, criteria testable, scope small enough) — this stays with the Scrum Master, QA Gatekeeper and the human Product Owner.
  * Editing or migrating existing specs `specs/01-*` and `specs/02-*`; they predate the current template and are not validated by CI unless changed.
  * Changes to the spec template, agent prompts, or `README.md`.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `.agents/skills/software-factory/templates/spec-template.md` — single source of the required sections and placeholders (parsed at runtime, not duplicated in code).
  * `.agents/skills/lean-review/scripts/lean-precheck.py` — precedent for a stdlib script under a skill's `scripts/` folder.
  * `.github/workflows/tests.yml` — conventions for workflow permissions and pinned action major versions.
* **Refactoring existing components:**
  * No — new script, new tests, new workflow; nothing existing changes.

## 4. Requirements
* **REQ-1:** The validator reports, per file, every violation of: file name pattern `NN-slug.md`; presence of an H1 `# Spec:` title; presence of each numbered `##` section defined by the template (matched by number and a title keyword, tolerating minor wording); at least one checklist item in the acceptance criteria section; no unreplaced template placeholder text; exactly one valid `Security-relevant` line in the security section (`Yes — <trigger>` or `No — <reason>`, em dash or ` - `, non-empty reason, no `[...]` placeholder).
* **REQ-2:** The CLI accepts one or more paths, prints clear per-file results (or JSON with `--json`) and exits `0` when all files are valid, `1` otherwise.
* **REQ-3:** CI validates only specs added or changed in the pull request (diff against the base branch), with read-only permissions.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] A spec filled in from the current template passes with no errors.
  - [ ] Each failure type (bad file name, missing title, missing section, mismatched section title, empty acceptance criteria, leftover placeholder, missing/duplicate/invalid `Security-relevant` line) produces its own named error.
  - [ ] `Security-relevant` variants `Yes — …`, `No — …`, `Yes - …` pass; empty reason, missing separator, `Maybe`, and the template placeholder fail.
* **For REQ-2:**
  - [ ] Valid input exits `0`; any invalid or unreadable file exits `1` and names the file and the failed check.
  - [ ] `--json` emits machine-readable results with the same verdicts.
* **For REQ-3:**
  - [ ] `.github/workflows/spec-validation.yml` runs on pull requests to `dev` with `contents: read` and skips cleanly when no spec changed.
  - [ ] The validator passes on this spec (`specs/03-spec-validator.md`).

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/scripts/validate_spec.py specs/03-spec-validator.md`
* **Expected Result:** All existing and new tests pass; the validator reports spec 03 as valid and exits `0`.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — untrusted input: CI reads Markdown files contributed by pull requests.
* **Data handled:** none (repository spec files only; no secrets, no personal data).
* **Abuse cases (as testable ACs):**
  - [ ] A non-UTF-8 or unreadable file is reported as a validation error with exit code `1`, without a traceback.
  - [ ] File names and content from the pull request are never interpolated into workflow shell expressions; paths are passed NUL-delimited to the validator.
  - [ ] The workflow uses the `pull_request` trigger with `contents: read` only and does not persist checkout credentials.
* **Applicable policy (filled by Scrum Master, IDs only):** guide topics `coding/input_validation/general`, `test_release/build_release/cicd_integrity`, `test_release/automated_security_testing/ci_cd_quality_gates` (secure-coding-isms data as of 2026-07-29; guidance only, not a compliance approval).
