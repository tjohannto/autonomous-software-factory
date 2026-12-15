# Spec: Explicit intake decision and spec acceptance before packaging

* **Spec version:** v1
* **Human acceptance:** pending

## 1. Goal
Ideas can turn into repository artifacts (specs, branches) before anyone decided they are worth pursuing, and the Scrum Master can package a spec that no human has explicitly accepted. An explicit intake decision before any repository write and a recorded human acceptance of the exact spec version before packaging close both gaps.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * Interview Agent: an intake decision **Proceed / Defer / Do not pursue** with a short reason, recorded in the conversation or issue before anything is written to the repository; only *Proceed* allows a spec to be created.
  * A spec header with `Spec version` and `Human acceptance` (who, when, which version) in `templates/spec-template.md`.
  * Scrum Master: a blocking acceptance gate (`SPEC_BLOCKED`, returned to PLAN) in the same style as the security-scope declaration gate.
  * Aligning `docs/agent-collaboration-contract.md` §5 (INTAKE → PLAN) and §6 (PLAN gate) with these rules.
* **Out of Scope:**
  * Automation or CI enforcement of the intake decision or the acceptance record (may follow later in `validate_spec.py`).
  * Changes to the security-scope declaration gate.
  * Back-filling the header into existing specs 01–06.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `prompts/interview-agent.md` (workflow phases, Definition of Ready), `prompts/scrum-master-agent.md` (Core Rule 5 declaration gate as the blocking pattern), `templates/spec-template.md`, `docs/agent-collaboration-contract.md` §5–6.
  * `scripts/validate_spec.py`: derives placeholders from the template at runtime; the new header values contain no `[...]` placeholder, so a not-yet-accepted spec stays structurally valid and the existing tests stay green.
* **Refactoring existing components:**
  * No code changes. Prompt, template and contract text only.

## 4. Requirements
* **REQ-1:** Before any repository write the Interview Agent records an intake decision (Proceed / Defer / Do not pursue) with a reason outside the repository. Only *Proceed* allows creating a spec or branch; an explicit human request to create named artifacts counts as *Proceed*.
* **REQ-2:** Every spec carries a `Spec version` and a `Human acceptance` line. Acceptance names who accepted, when and for which version; any content change after acceptance bumps the version and voids the acceptance.
* **REQ-3:** The Scrum Master does not package a spec whose acceptance is missing, `pending` or recorded for another version; it signals `SPEC_BLOCKED` and returns the spec to PLAN.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] `interview-agent.md` requires the intake decision before any repository write, defines each outcome, and states that *Defer* and *Do not pursue* create no files or branches.
* **For REQ-2:**
  - [ ] `spec-template.md` contains the two header lines with a format note; the Interview Agent's Definition of Ready and Phase 2 require an acceptance for the current version before `SPEC_APPROVED`.
* **For REQ-3:**
  - [ ] `scrum-master-agent.md` blocks packaging with `[STATUS: SPEC_BLOCKED] … Returned to PLAN.` when acceptance is missing, pending or for another version, and checks it before the security declaration gate.
  - [ ] Contract §5 and §6 describe the same intake decision and acceptance rule.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/scripts/validate_spec.py specs/07-intake-decision-spec-acceptance.md`
* **Expected Result:** All regression tests pass; the spec validator reports the spec as valid.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** No — prompt, template and process-document text only; no code, untrusted input, auth, secrets, personal data or new dependency.
* **Data handled:** none
* **Abuse cases (as testable ACs):**
  - [ ] An automated status or a PR approval of unrelated changes is not accepted as spec acceptance; only a recorded human acceptance for the current version is.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (not security-relevant)
