# Spec: Mandatory, blocking security-scope declaration

## 1. Goal
Today a spec can leave the `Security-relevant` line missing or as a template placeholder, and the security review can then be skipped silently. Applicability must be declared explicitly with a reason; a missing or contradictory declaration blocks the handoff instead of implying an exemption.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:** Process and prompt rules for the `Security-relevant` line in spec Section 7: its format, who fills it, who blocks on it, and how a `No` relates to the gates' own trigger check.
* **Out of Scope:** The deterministic spec validator script and the PR gate-evidence checker (separate stories), CI workflows, `README.md`, PR templates, existing specs.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `templates/spec-template.md` (Section 7), `security/SECURE_CODING.md` (Section 1 triggers), prompts `interview-agent.md`, `scrum-master-agent.md`, `security-agent.md`, `qa-agent.md`, `docs/agent-collaboration-contract.md`.
* **Refactoring existing components:**
  * No — small additions in the existing style; the trigger list in `SECURE_CODING.md` stays the single source of triggers.

## 4. Requirements
* **REQ-1:** Spec Section 7 contains exactly one line `* **Security-relevant:** Yes — <trigger>` or `* **Security-relevant:** No — <reason>` (em dash `—` or ` - `); a reason is mandatory in both cases. The Interview Agent fills it and asks the human when unsure instead of defaulting to `No`.
* **REQ-2:** A missing, placeholder (`[...]`), reason-less or content-contradicting line blocks planning: the Scrum Master does not package the story (no READY) and returns it to PLAN.
* **REQ-3:** `No` never exempts a change from the gates' own trigger check: if QA or the Security Gatekeeper sees a trigger in the diff while the spec says `No`, they report the conflict and block.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] The spec template shows the exact line format and states that it is mandatory, needs a reason for `Yes` and `No`, and that a missing or placeholder line blocks planning.
  - [ ] The Interview Agent prompt requires a reason and a question to the human when relevance is unclear.
* **For REQ-2:**
  - [ ] The Scrum Master prompt refuses READY / `KICKOFF_READY` for a missing, placeholder or contradicting line and returns the story to PLAN.
* **For REQ-3:**
  - [ ] The QA and Security Gatekeeper prompts report a `No`-vs-diff conflict as blocking.
  - [ ] `SECURE_CODING.md` and the collaboration contract describe the same rule.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v`
* **Expected Result:** All tests pass (no code changes); manual cross-read confirms the changed docs agree with each other.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** No — documentation and prompt change only; no code, input handling, data, dependency or CI change, and it only tightens the security gate.
* **Data handled:** none
* **Abuse cases (as testable ACs):**
  - [ ] A spec with `No` whose diff adds a trigger is still blocked by the gates (covered by REQ-3 wording).
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (story not security-relevant; no policy lookup needed)
