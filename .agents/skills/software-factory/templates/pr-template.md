## 📝 Summary
Concise summary of changes (2–3 clear sentences).

<!-- Lines of the form `* **Marker:** value` are checked by `scripts/check_pr_evidence.py` in CI. Replace the [bracketed] text; keep the marker names. -->

## 🎯 Spec Reference
* **Spec File:** `specs/[story-name].md`
* **Status:** Approved by Interview Agent (DoR fulfilled)

## 📐 Interface Skeleton & Contracts
- [x] **Skeleton Followed:** Coding Agent and Test Engineer implemented strictly against the pre-agreed signatures.
- [x] **No Naming Mismatches:** Function/method names and type definitions are 100% aligned.

## 🧪 Red-Green TDD & QA Certification
- [x] **Stage 1 (RED Verified):** Test suite was proven valid by failing on empty/stubbed skeleton (no tautological tests).
- [x] **Stage 2 (GREEN Verified):** All tests passed against implementation (Exit Code 0).
- [x] **Test Report:** `[X]` tests executed, `0` failures.
- [x] **Regression Guard:** All existing regression test suites continue to pass.
* **RED evidence:** [command, skeleton commit, failing result — e.g. `python3 -m unittest discover -s tests` @ abc123 → FAILED (errors=4)]
* **GREEN evidence:** [command, implementation commit, passing result — e.g. `python3 -m unittest discover -s tests` @ def456 → Ran 12 tests, OK]

## ♻️ Code Reuse & Maintainability
- [x] **Reuse-First Verified:** Existing modules, utilities, and components reused.
- [x] **Anti-Greenfield Guard:** No redundant helper functions created.

## 🔒 Security & Hermetic Runtime
- [x] **Hermetic Dependencies:** No undeclared or unpinned third-party packages introduced.
* **New dependencies:** [None — reason / `package==version` — purpose, approved in kick-off] *(required when a dependency manifest changes)*
- [x] **Secret Screening:** No API keys, credentials, or insecure patterns in diff.
- [x] **Scope Guard:** All "Out of Scope" items strictly respected.

## 🛡️ Security Review (Security Gatekeeper)
* **Security-relevant story:** [Yes / No — spec Section 7]
* **Gate verdict:** [PASS / BLOCKED / NOT CHECKED (reason)] — Security Gatekeeper status: [SECURITY_VERIFIED / SECURITY_FAILED / HUMAN_DECISION_REQUIRED] — report: `security_review.md`
  *(PASS = SECURITY_VERIFIED; BLOCKED = SECURITY_FAILED, or HUMAN_DECISION_REQUIRED without a recorded human decision; NOT CHECKED (reason) = Gatekeeper not run — not allowed for security-relevant specs.)*
* **Policy data date:** [date — or "Policy guidance: NOT CHECKED (reason)"]
- [ ] **Guidance implemented:** All `🛡️ Security Guidance` rules and abuse-case ACs implemented and tested.
- [ ] **Open findings:** None ≥ Medium, or human risk decision recorded: [link]
* *Policy references are guidance, not a compliance approval.*

## 🎨 Vibe Preview (Staging Verification)
* **Preview Command / URL:** `[e.g., python3 -m src.task_extractor.cli sample.md --json]`
* **Vibe Coder UX Sign-off:** [ ] Pending / [x] Approved for Production Release
