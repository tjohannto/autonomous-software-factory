---
name: software-factory
description: Domain-agnostic Software Factory based on Spec-Driven Development (SDD), Scrum Task Packaging, Red-Green TDD, LLM Cost Proxy & NovaSmart AI Governance.
---

# Software Factory (Core)

This skill provides the reusable foundation for an autonomous, cost-optimized Software Factory following **Spec-Driven Development (SDD)**, **agile Scrum packaging**, and **enterprise quality governance**.

## Roles & Agent Prompts

1. **[Interview Agent (Spec Lead & Preview Gatekeeper)](prompts/interview-agent.md):** Engages with the Vibe Coder, slices epics into actionable user stories (`specs/01-xyz.md`), and presents interactive staging previews for human sign-off before production release.
2. **[Scrum Master Agent (Task Packager & Interface Architect)](prompts/scrum-master-agent.md):** Defines **Interface Skeletons** (method signatures & types) to eliminate import mismatches, protects context windows (<3,000 tokens), and locks runtime dependencies.
3. **[Coding Agent (Implementer)](prompts/coding-agent.md):** Implements application code matching the Interface Skeleton under strict **Reuse-First** rules. Never writes own tests.
4. **[Test Engineer Agent (SDET)](prompts/test-engineer-agent.md):** Independently writes comprehensive automated test suites against acceptance criteria and edge cases.
5. **[QA Gatekeeper Agent (Runner, TDD Certifier & Compliance)](prompts/qa-agent.md):** Enforces **Red-Green TDD** (proves tests fail on empty skeletons first), validates hermetic dependencies, rejects code duplicates, screens for secrets, and runs the lean check ([`lean-review` skill](../lean-review/SKILL.md)).
6. **[Security Gatekeeper Agent (Secure Code Reviewer & Policy Mapper)](prompts/security-agent.md):** Reviews the PR diff for vulnerabilities with code evidence after QA GREEN, maps findings to internal policy (ISMS / Secure Coding Guide via an optional Policy MCP) and blocks the merge on unresolved findings. Never a compliance approval.
7. **[Git Governance & Standards](prompts/git-governance.md):** Lifecycle rules (`main` <- `dev` <- `feat/*`), Conventional Commits, and PR templates.

## Secure Coding & Policy

* **[Secure Coding & Policy Integration](security/SECURE_CODING.md):** Security by design while building (spec Section 7, `🛡️ Security Guidance` in kick-offs, abuse-case tests) and a security gate in PR review. Uses an optional Policy MCP (e.g. `secure-coding-isms`) with strict data minimization; without it, the gap is reported as `NOT CHECKED`.

## Cost & Model Optimization

* **[LLM-Model Proxy & Cost Router](proxy/PROXY_ARCHITECTURE.md):** Distributes tasks across 3 model tiers (Tier 1: Heavyweight, Tier 2: Workhorse, Tier 3: Utility, plus optional Tier L: Local for low-risk tasks, never for gate decisions) with dynamic escalation and cost/quality logging (`proxy/templates/model-eval-schema.json`).
* **[Retry Budget](proxy/templates/retry-budget.example.json):** One finite attempt budget per work package and task type, expressed as the same tier escalation ladder the router uses (e.g. code: Tier 2 ×2 → Tier 1 ×2), with a cap on agents' own fix cycles and a no-progress stop; exhausted means BLOCKED for a human. Reference logic: `proxy/retry_budget.py`.
* **[Execution Trace](templates/execution-trace-schema.json):** One append-only entry per handoff, gate verdict or human decision per work package (role, state transition, artifact versions, model/tier, attempt X of N), linked to the eval log by `task_id`; `scripts/check_trace.py` reports gaps in the handoff chain. Metadata only, never code, prompts, output or personal data beyond a handle.
* **[Retrospective](scripts/factory_retrospective.py):** Weekly report from `model-eval.jsonl` and traces (pass rates, attempts, escalations, stop reasons, cost, failure categories) with suggestions for tier routing and the retry budget; humans decide. Workflow template: `templates/workflows/factory-retrospective.example.yml`.

## Autonomous Workflow (Hardened)

```text
               [ Vibe Coder (Voice / Text) ]
                            │
                            ▼
                    [ Interview Agent ]  ◄── (Epic Decomposer: Slices Stories)
                            │
                            ▼ generates
                    [ specs/01-story.md ]
                            │
                            ▼
                  [ Scrum Master Agent ] ◄── (Defines Interface Skeleton, Locks Dependencies, Packages Security Guidance)
                            │
                ┌───────────┴───────────┐
                ▼                       ▼ (Hands off Skeleton)
        [ Coding Agent ]        [ Test Engineer Agent ]
        (App Code)              (Test Suite against Skeleton)
                │                       │
                │                       ▼ Stage 1: RED Verification
                │              [ QA Gatekeeper Agent ]
                │              (Confirms tests fail on empty skeleton!)
                │                       │
                └───────────┬───────────┘ Stage 2: GREEN Verification
                            ▼
                 [ QA Gatekeeper Agent ] (All tests turn green; Anti-Duplication & Secret check)
                            │
                            ▼ [PASS]
                 [ Security Gatekeeper ] (Evidence-based review + policy mapping)
                            │
                            ▼ [PASS]
                 [ Pull Request to dev ]
                            │ Squash & Merge
                     [ dev / Staging ]
                            │
                            ▼ Vibe Preview Gate (Interactive Demo)
                    [ Interview Agent ]  ◄── (Asks Human: "Does UX feel right?")
                            │
                            ▼ [HUMAN APPROVAL]
                  [ Release to main ]
```
