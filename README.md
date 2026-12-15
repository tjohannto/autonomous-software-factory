# Autonomous Software Factory (Enterprise Edition)

A modular, evolvable Software Factory enabling software engineers to build and operate standardized multi-agent teams. Domain experts and product owners ("Vibe Coders") drive software development via **Spec-Driven Development (SDD)**, voice/text memos, and deterministic quality gates — hardened by **agile Scrum story-slicing**, **Interface Skeletons**, **Red-Green TDD validation**, **cost-efficient LLM routing**, and **enterprise multi-agent governance** (inspired by **NovaSmart Enterprise AI Governance**).

---

## 🎯 Vision & Core Principles

1. **Scrum Slicing Instead of Giant Specs:**
   * Never implement epics in a single prompt. The **Interview Agent** automatically breaks down large ideas into bite-sized user stories (max. 1–3 REQs per story).
2. **Interface Skeletons & Contract Handshake:**
   * Before parallel execution begins, the **Scrum Master Agent** establishes empty function/class signatures and types. This prevents naming and import mismatches between Coder and SDET.
3. **Red-Green TDD Certification (Anti-Fake Test Guard):**
   * The **QA Gatekeeper** tests the SDET's test suite against the empty skeleton *first*. Tests **must fail (RED)** to prove they are not tautologies (`assert True == True`). Only then are they run against the Coder's implementation to turn **pass (GREEN)**.
4. **Hermetic Dependencies & Anti-Greenfield Guard:**
   * No arbitrary runtime package installations. Strict diff inspection rejects PRs if existing functions are duplicated or undeclared dependencies are introduced.
5. **Economic Efficiency via LLM-Model Proxy:**
   * Three-tier routing (Tier 1: Heavyweight, Tier 2: Workhorse, Tier 3: Fast/Utility). Always starts with the most economical model and escalates only when edge cases fail.
   * **Finite retry budget:** every task type has one escalation ladder (e.g. code: Tier 2 ×2 → Tier 1 ×2) in [`retry-budget.example.json`](.agents/skills/software-factory/proxy/templates/retry-budget.example.json). Coders cap their own fix cycles per attempt, a repeated identical failure escalates early, and an exhausted budget stops the work package for a human decision.
6. **Vibe Coder Preview Gate (Human-in-the-Loop Release):**
   * Staging changes (`dev`) are presented as an interactive preview or CLI demo to the human Vibe Coder before any promotion to Production (`main`).

---

## 🏛️ Autonomous Factory Workflow

```text
               [ Vibe Coder (Voice / Text) ]
                            │
                            ▼
                    [ Interview Agent ]  ◄── (Epic Decomposer: Slices User Stories)
                            │
                            ▼ generates
                    [ specs/01-story.md ]
                            │
                            ▼
                  [ Scrum Master Agent ] ◄── (1. Defines Interface Skeleton, 2. Locks Dependencies)
                            │
                ┌───────────┴───────────┐
                ▼ (Reads Skeleton)      ▼ (Reads Skeleton)
        [ Coding Agent ]        [ Test Engineer Agent ]
        (Implements Code)       (Writes Test Suite against Skeleton)
                │                       │
                │                       ▼ Stage 1: RED Verification
                │              [ QA Gatekeeper Agent ]
                │              (Proves tests FAIL on empty skeleton!)
                │                       │
                └───────────┬───────────┘ Stage 2: GREEN Verification
                            ▼
                 [ QA Gatekeeper Agent ] ◄── (All tests turn green; Anti-Duplication & Secret check)
                            │
                            ▼ [PASS]
                 [ Security Gatekeeper ] ◄── (Evidence-based security review + ISMS policy mapping)
                            │
                            ▼ [PASS]
                 [ Pull Request to dev ]
                            │ Squash & Merge
                     [ dev / Staging ]
                            │
                            ▼ Vibe Preview Gate (Interactive Demo / URL)
                    [ Interview Agent ]  ◄── (Asks Human: "Does UX feel right?")
                            │
                            ▼ [HUMAN APPROVAL: "Ship it!"]
                  [ Release to main ]
```

---

## 🚀 How to Use: Integrating into Existing Repositories

You can integrate this Software Factory into any existing repository in two ways: **manually** or **via an AI-driven bootstrap prompt**.

---

### Option A: Manual Integration (Step-by-Step)

Follow these steps to equip any existing codebase with the factory:

#### Step 1: Install a Pinned Factory Release (Manifest + Sync)
The factory is distributed as tagged releases (`vX.Y.Z`). Instead of copying `.agents/`, declare which release and which asset groups your repository uses in a manifest, then let the sync script install them:

1. Copy [`templates/factory-manifest.example.json`](.agents/skills/software-factory/templates/factory-manifest.example.json) to `.factory.json` in your repository root. Set `source` to this repository's https URL and `version` to the release you want.
2. Choose a mode per asset group:

   | Mode | Sync behavior |
   | --- | --- |
   | `managed` | The factory owns the group. A local change to a shipped file, or a file the factory does not ship, is a conflict. |
   | `extended` | Shipped files are updated; your own additional files in the group are kept. A local change to a shipped file is still a conflict. |
   | `local` | Never touched by sync (default for groups not listed). |

   Groups: `core` (SKILL.md, security, proxy docs/logic), `prompts`, `templates`, `scripts`, `proxy-templates`, `stacks` (domain extensions and example stacks), `workflows` (spec-validation and factory-gates CI), `lean-review`.
3. Put project-specific additions into a `local/` folder inside a group (e.g. `.agents/skills/software-factory/prompts/local/`) and list files you deliberately changed in `protected_paths`. Sync never touches either.
4. Install the pinned release once from a checkout of this repository (later updates use the sync workflow below):
   ```bash
   python3 /path/to/autonomous-software-factory/.agents/skills/software-factory/scripts/sync_factory.py --to v1.0.0 --repo /path/to/your-repo
   ```

**Updating to a new release:** copy [`templates/workflows/factory-sync.example.yml`](.agents/skills/software-factory/templates/workflows/factory-sync.example.yml) to `.github/workflows/factory-sync.yml` and run it with the target tag. It does a three-way update (installed release → your files → target release) and opens a pull request. If any managed file was changed locally, it fails **before** writing anything and lists the conflicts; resolve them (move changes to `local/`, protect the path, or revert) and run it again. Use `--dry-run` locally to preview the plan.

Validate the manifest at any time with `python3 .agents/skills/software-factory/scripts/factory_manifest.py .factory.json`.

#### Step 2: Initialize Governance Directories & Branches
Ensure your repository has integration branches and operational folders:
```bash
cd /path/to/your-repo

# Create required factory directories
mkdir -p specs tasks logs

# Ensure dev and main branches exist
git checkout -b dev
git push -u origin dev
```

#### Step 3: Pick or Create Your Tech-Stack Profile
The bundled stack profiles are **anonymized examples** (placeholder app and package names). Use them as a starting point:
* If your project is an **Angular 21 + Play 3** app, activate:  
  `.agents/skills/software-factory/extensions/domain-webapp/stacks/example-angular-play-spa/`
* If your project is an **Apache Wicket 9 + Java 17** app, activate:  
  `.agents/skills/software-factory/extensions/domain-webapp/stacks/example-wicket-java-admin/`
* **For a new stack:** Set the `stacks` asset group to `extended` (or `local`) in `.factory.json`, duplicate one of the stack folders, rename it, and adjust `STACK.md` with your build commands (e.g. `npm test`, `pytest`, `cargo test`) and existing utility paths for "Reuse-First".

#### Step 4: Run Your First Story
Start by calling the **Interview Agent** with your feature idea or voice transcript.

---

### Option B: Prompt-Driven Integration (Zero-Touch AI Bootstrap)

Open your AI assistant (Antigravity, Cursor, GitHub Copilot, or Claude Code) inside your existing repository and paste the following bootstrap prompt:

````markdown
You are now adopting the "Autonomous Software Factory" architecture into this repository.

Follow these bootstrapping steps:
1. **Analyze Tech Stack:**
   - Detect the languages, frameworks, package managers, and build tools in this workspace.
   - Locate the test runners and the exact verification commands (e.g., `npm test`, `pytest`, `mvn test`).
2. **Catalog Reusable Modules (Anti-Greenfield Guard):**
   - Identify existing shared utilities, base components, database access layers, and API clients.
   - List them explicitly as mandatory "Reuse-First" modules.
3. **Install Factory Assets:**
   - Create `.factory.json` from `templates/factory-manifest.example.json` (pinned release `vX.Y.Z`, `stacks` as `extended` or `local`) and install the assets with `scripts/sync_factory.py --to vX.Y.Z` from a checkout of the factory repository. Do not copy `.agents/` by hand.
   - Create a dedicated stack profile under `.agents/skills/software-factory/extensions/domain-webapp/stacks/<detected-stack>/`:
     - `STACK.md`: Set commands, paths, and package manager constraints.
     - `prompts/`: Tailor coder and SDET prompts to match local conventions.
     - `templates/kickoff-<stack>-template.md`: Interface skeleton template.
4. **Git Hygiene & Verification:**
   - Check if `dev` branch exists; create it if missing.
   - Create `specs/`, `tasks/`, and `logs/` directories.
5. **Report Readiness:**
   - Print a summary of the detected stack, verification commands, and reusable modules.
   - Signal: `[FACTORY_READY] The Autonomous Software Factory is active. Tell me what feature to build!`
````

---

### Releasing the Factory (Maintainers)

1. Promote `dev` to `main` through the usual human-approved release PR.
2. Tag the release commit on `main` with SemVer and push the tag (a human step, never automated):
   * **MAJOR:** incompatible changes for consumers, e.g. manifest format, asset group names or paths, renamed status signals or spec template sections.
   * **MINOR:** new rules, prompts, templates or scripts that consumers can adopt without changes.
   * **PATCH:** fixes and wording changes without new obligations.
3. Write release notes listing changed asset groups and anything consumers must do (e.g. new spec header fields).

---

### Daily Feature Lifecycle (How You Work With It)

Once installed, your day-to-day workflow looks like this:

1. **Ideation:** Tell the Interview Agent: *"I want to add CSV export to the customer dashboard."*
2. **Intake Decision:** The Interview Agent proposes *Proceed*, *Defer* or *Do not pursue* with a reason; you decide. Nothing is written to the repo before *Proceed*.
3. **Scrum Slicing & Acceptance:** The Interview Agent asks 1–2 clarifying questions, writes `specs/02-csv-export.md` and asks you to accept that spec version; your acceptance is recorded in the spec header.
4. **Task Packaging:** The Scrum Master checks the recorded acceptance, then defines the Interface Skeleton in `tasks/kickoff-csv-export.md`.
5. **Autonomous Parallel Work:**
   * The **Coding Agent** implements the feature on `feat/02-csv-export` using existing export utils.
   * The **Test Engineer (SDET)** writes independent tests covering edge cases.
6. **Automated QA Gate:** 
   * QA verifies **Red-Green TDD** (tests fail on empty stubs first, then pass on implementation).
   * QA inspects git diff for duplicate code and secret leaks.
7. **Preview & Release:** 
   * QA squash-merges into `dev`.
   * The Interview Agent presents an interactive preview / CLI demo to you.
   * You say: *"Looks great, ship it!"* $\rightarrow$ Release PR merges into `main`.

---

## 🌐 The "Web App" Domain Overlay & Real-World Stack Examples

The Software Factory is organized in three distinct architectural layers to eliminate copy-paste configuration drift:

```text
[ Layer 0: Core Factory ] (SDD, Scrum Master, Red-Green TDD, Git Governance, LLM Cost Proxy)
         ▲
         │ inherits & extends
[ Layer 1: domain-webapp ] (Contract-First OpenAPI, Frontend/Backend Role Decoupling)
         ▲
         │ specializes for concrete frameworks
[ Layer 2: Concrete Tech-Stack Profiles (examples) ]
         ├── example-angular-play-spa  (Angular 21 + Play Framework 3 + Jest)
         └── example-wicket-java-admin (Apache Wicket 9.x + Java 17 + Tomcat + WicketTester)
```

### Example Stack Profile 1: `example-angular-play-spa` (Modern Reactive SPA + Microservices)
* **Location:** `.agents/skills/software-factory/extensions/domain-webapp/stacks/example-angular-play-spa/`
* **Architecture:** Angular 21 (Standalone components, Signals, Bootstrap 5) + Play Framework 3 (Java 17 / Scala 3, sbt).
* **Test Tooling:** Jest in `/ui` (`npm test -- --watchAll=false`) and JUnit 5 via `sbt test`.
* **Domain Guard:** Enforces reuse of `shared-export-utils.ts` (adaptive font scaling, base64 stripping, error re-throwing) and billboard.js patch management.

### Example Stack Profile 2: `example-wicket-java-admin` (Server-Rendered Java Enterprise)
* **Location:** `.agents/skills/software-factory/extensions/domain-webapp/stacks/example-wicket-java-admin/`
* **Architecture:** Apache Wicket 9.22.0 + Java 17 LTS + Apache Maven (WAR packaging to Apache Tomcat).
* **Test Tooling:** `WicketTester` + JUnit under `src/test/java/` (`mvn clean install -P test`).
* **Domain Guard:** 1:1 pairing of Java classes and HTML markup with synchronized `wicket:id` bindings; mandatory `IModel<T>` state detachment to prevent session leaks; parameterized SQL Server DAOs.

---

## 🤖 Using GitHub Copilot on this Factory Repo

This section is about contributing to **this factory repository itself** with the GitHub Copilot coding agent. It is separate from using the factory in your *target* repositories (see "How to Use" above). The factory roles described in this README are prompts and templates — this repository does not ship an autonomous multi-agent runtime.

For the platform-neutral target process for Epic and dependent Work Package handoffs, gates, and approvals, see the [Agent Collaboration Contract](docs/agent-collaboration-contract.md).

### Repository files

| File | Purpose |
| :--- | :--- |
| `.github/copilot-instructions.md` | Repository instructions for Copilot: purpose, doc locations, test command, `dev`-only PRs. |
| `.github/ISSUE_TEMPLATE/factory-change.yml` | Issue form: problem/goal, scope, acceptance criteria, context, verification. |
| `.github/pull_request_template.md` | PR checklist: summary, linked issue, verification evidence, doc updates. |
| `.github/workflows/tests.yml` | Runs `python3 -m unittest discover -s tests -v` with Python 3.12 on PRs targeting `dev` and pushes to `dev` (read-only token). |

### Prerequisites (maintainer / admin settings)

These files do **not** by themselves make Copilot available, and nothing here merges pull requests automatically. A maintainer must ensure:

1. **Copilot plan with coding agent access** — a paid Copilot plan (Pro, Pro+, Business or Enterprise). For Business/Enterprise, an organization/enterprise admin must enable the Copilot coding agent policy; it is off by default there.
2. **Repository not opted out** — the coding agent must be allowed for this repository (repository/organization Copilot settings).
3. **`dev` branch protection (recommended)** — in repository settings, protect `dev` and `main` (require PRs and human review); on `dev`, also require the `unittest` status check from the existing workflow. These are GitHub settings, not files in this repo.
4. **Workflow approval** — by default GitHub requires a user with write access to approve before Actions workflows run on Copilot-authored PRs; use the "Approve and run workflows" button on the PR.

Exact menu names and defaults may change; see the GitHub Docs for the Copilot coding agent for the current settings.

### Issue → Agent → PR flow

1. **Define the "what":** open an issue with the *Factory repository change* form (goal, scope, acceptance criteria, verification). Leave the "how" to the agent.
2. **Assign Copilot:** assign the issue to Copilot (or start a task from the Agents panel) and select **`dev` as the base branch**. If `dev` is not the repository's default branch, Copilot otherwise starts from the default branch — check the base before starting.
3. **Agent works:** Copilot creates its own branch from `dev`, follows `.github/copilot-instructions.md`, runs the test suite and opens a (draft) PR targeting `dev`.
4. **Review:** approve the CI run if prompted, review the diff and the PR template evidence, and request changes via PR comments mentioning `@copilot`.
5. **Merge (human):** a maintainer merges into `dev`. Promotion from `dev` to `main` remains a separate, human-approved release step. Never target `main` directly.

---

## 🛡️ Secure Coding & Security Review

Security is handled in two places, both described in [`security/SECURE_CODING.md`](.agents/skills/software-factory/security/SECURE_CODING.md):

* **(a) While building:** the spec marks security-relevant stories and adds abuse-case ACs (Section 7); the Scrum Master packages applicable requirements and guide topics (IDs + short rules) into the kick-off; the Coding Agent follows them; the Test Engineer writes abuse-case tests.
* **(b) In PR review:** after QA GREEN, the [Security Gatekeeper](.agents/skills/software-factory/prompts/security-agent.md) reviews the diff with code evidence, checks the kick-off guidance was implemented, maps findings to policy and blocks the merge on unresolved findings.
* **Policy source (optional):** an MCP server such as `secure-coding-isms` (Bertelsmann ISMS + Arvato Systems Secure Coding Guide). Only IDs/keywords are sent — never code. Without it, artifacts say `Policy guidance: NOT CHECKED`.
* **Credentials:** never in the repo — use a keychain-backed `headersHelper`, an env placeholder, a VS Code input prompt or a CI secret.
* Results are guidance, **not a compliance approval**; risk acceptance stays a human decision.
* **Security scope is declared, never implied:** every spec's Section 7 states `Security-relevant: Yes — <trigger>` or `No — <reason>`. A missing, placeholder or contradictory declaration returns the story to PLAN, and a `No` never exempts a diff from the QA / Security Gatekeeper trigger check.

## 🚦 Deterministic Gate Checks (CI)

Two stdlib-only scripts back the prompt-based gates with checks that run on every PR to `dev`. They verify that evidence exists; they never stand in for a role having run or for a human approval (see `docs/agent-collaboration-contract.md` §6).

* **Spec validation** ([`spec-validation.yml`](.github/workflows/spec-validation.yml)): `.agents/skills/software-factory/scripts/validate_spec.py` checks added or changed specs against the structure of `templates/spec-template.md` — file name `NN-slug.md`, `# Spec:` title, all numbered sections, at least one acceptance-criteria checklist item, no leftover template placeholders, and exactly one valid `Security-relevant` line. Specs 01–02 predate the template and are not re-checked. Manual use: `python3 .agents/skills/software-factory/scripts/validate_spec.py specs/03-*.md`.
* **Gate evidence** ([`factory-gates.yml`](.github/workflows/factory-gates.yml)): `.agents/skills/software-factory/scripts/check_pr_evidence.py` reads the PR body. For PRs that change `src/` or a dependency manifest, or reference a spec, it requires an existing `specs/*.md`, real RED and GREEN test evidence, a Security Gatekeeper verdict (`PASS`, `BLOCKED` fails, `NOT CHECKED (<reason>)` fails for security-relevant specs) and declared new dependencies. The markers are in `templates/pr-template.md`. Other PRs are skipped.

## 🔍 Execution Trace & Retrospective

* **Execution trace** ([`execution-trace-schema.json`](.agents/skills/software-factory/templates/execution-trace-schema.json)): one JSON Lines entry per handoff, gate verdict or human decision in `logs/trace/<wp_id>.jsonl` — role, state transition, exact artifact versions, model and tier, attempt X of N, status and failure category, linked to `model-eval.jsonl` by `task_id`. Process metadata only: no code, prompts, model output, secrets or personal data beyond a pseudonymous handle. `scripts/check_trace.py --budget proxy/templates/retry-budget.example.json logs/trace/*.jsonl` reports gaps (state reached without its roles, GREEN without RED, FINALIZE without human acceptance, attempts beyond the budget). Contract §4.
* **Retrospective** ([`factory_retrospective.py`](.agents/skills/software-factory/scripts/factory_retrospective.py)): turns `model-eval.jsonl` (and traces, if present) into a Markdown report per task type and tier — first-time pass rate, average attempts, escalation rate, stop reasons, cost per solved work package, failure categories — plus suggestions against the retry-budget ladders for a human to decide. To run it weekly, copy [`templates/workflows/factory-retrospective.example.yml`](.agents/skills/software-factory/templates/workflows/factory-retrospective.example.yml) to `.github/workflows/`; it updates one labelled report issue with `contents: read` and `issues: write` only.

## 🏠 Optional: Local LLM Tier

The factory can optionally use a local model (e.g. via Ollama on `127.0.0.1:11434`) as a free **Tier L** in front of Tier 3. This is a routing option, not a runtime: the repository ships only concept, config template and log schema.

* **Suitable:** low-risk, easily checked tasks (commit-message drafts, log/test-output summaries, spec formatting, boilerplate, context condensing for the Scrum Master).
* **Never local (hard rule):** QA gatekeeper verdict, secret and duplicate checks, Red/Green certification, security review.
* **Escalation:** at most one local attempt; if schema/tests/lint fail, the task goes to Tier 3 or 2.
* **Working hypothesis:** just start with `qwen3-coder:30b`, collect experience via the log fields, swap the model if needed.
* **Config:** `.agents/skills/software-factory/proxy/templates/routing-local.example.yaml` (localhost only, no credentials).
* **Concept & logging:** [`PROXY_ARCHITECTURE.md`](.agents/skills/software-factory/proxy/PROXY_ARCHITECTURE.md), `model-eval-schema.json` (optional fields `runtime`, `local_latency_ms`, `escalated_from_local`, `estimated_tokens_saved`).

## 🧹 Lean Review (Anti-Bloat Check)

The QA Gatekeeper's Step 3 includes a lean check against bloat typical of AI-generated code (re-implemented helpers, pass-through layers, dead code, unrequested docs/tests, scope creep):

* **Deterministic:** `.agents/skills/lean-review/scripts/lean-precheck.py` (stdlib only), advisory by default, blocking via `lean_gate: strict` in the profile.
* **LLM:** the `lean-review` skill in diff mode; findings are advisory, never the sole gate verdict, and never run on Tier L.
* **Profile:** the target repo's `.github/lean-profile.md`, else the "Lean Profile" section of the active `STACK.md`.

Both files are byte-identical copies of the standalone **Lean Reviewer** pack, which stays the source of truth for the checks catalogue. Update them by re-copying from the pack (`.github/skills/lean-review/SKILL.md`, `scripts/lean-precheck.py`), never by editing here. Manual use: `/lean-review diff dev` or `python3 .agents/skills/lean-review/scripts/lean-precheck.py --base dev`.

## 📁 Repository Structure

```text
.
├── README.md                                          # System documentation
├── docs/
│   └── agent-collaboration-contract.md                 # Platform-neutral Epic / work-package process contract
├── .github/
│   ├── copilot-instructions.md                        # Copilot coding-agent instructions for this repo
│   ├── ISSUE_TEMPLATE/factory-change.yml              # Issue form for factory-repo changes
│   ├── pull_request_template.md                       # PR template (summary, issue, evidence, docs)
│   └── workflows/
│       ├── tests.yml                                  # CI: Python 3.12 unittest suite for PRs/pushes to dev
│       ├── spec-validation.yml                        # CI: validates added/changed specs
│       └── factory-gates.yml                          # CI: checks PR gate evidence (RED/GREEN, security, deps)
├── .factory.json                                      # (consumer repos only) pinned factory release & asset modes
├── specs/                                             # Historic user stories (specs/01-xyz.md)
├── logs/                                              # Evaluation & token cost logs (model-eval.jsonl), traces (trace/<wp_id>.jsonl)
├── src/                                               # Production application code
├── tests/                                             # Independent test suites (incl. model-eval schema check)
└── .agents/
    └── skills/
        ├── lean-review/                               # Vendored Lean Reviewer pack (do not edit here)
        │   ├── SKILL.md                               # Checks catalogue R/D/P/X/C/T/S, diff/scan modes
        │   └── scripts/lean-precheck.py               # Deterministic diff signals (QA Step 3)
        └── software-factory/
            ├── SKILL.md                               # Base skill definition
            ├── scripts/
            │   ├── validate_spec.py                   # Deterministic spec structure validator
            │   ├── check_pr_evidence.py               # Deterministic PR gate-evidence check
            │   ├── check_trace.py                     # Execution trace validator & handoff gap check
            │   ├── factory_retrospective.py           # Retrospective report from model-eval logs & traces
            │   ├── factory_manifest.py                # Consumer manifest (.factory.json) validator & asset groups
            │   └── sync_factory.py                    # Fail-closed three-way sync of factory assets to a release
            ├── security/
            │   └── SECURE_CODING.md                   # Secure coding & policy (MCP) integration for build and review
            ├── templates/
            │   ├── spec-template.md                   # Lean spec template with "Code Reuse First"
            │   ├── pr-template.md                     # Audited PR template (TDD, Skeletons, Previews)
            │   ├── factory-manifest.example.json      # Example consumer manifest
            │   ├── execution-trace-schema.json        # Trace entry per handoff (roles, versions, attempts, decisions)
            │   └── workflows/
            │       ├── factory-sync.example.yml       # Example consumer workflow: sync & open a PR
            │       └── factory-retrospective.example.yml # Example consumer workflow: weekly report issue
            ├── prompts/
            │   ├── interview-agent.md                 # PO, Epic Decomposer & Vibe Preview Gatekeeper
            │   ├── scrum-master-agent.md              # Interface Architect & Context Optimizer
            │   ├── coding-agent.md                    # Implementer (App code with mandatory reuse)
            │   ├── test-engineer-agent.md             # Independent SDET (Test suites & edge cases)
            │   ├── qa-agent.md                        # QA Gatekeeper (Runner, TDD Certifier, Reuse Guard)
            │   ├── security-agent.md                  # Security Gatekeeper (PR security review & policy mapping)
            │   └── git-governance.md                  # Lifecycle, Conventional Commits & Release Rules
            ├── proxy/                                 # 💰 LLM PROXY & COST CONTROLLING
            │   ├── PROXY_ARCHITECTURE.md              # 3-Tier routing (+ optional Tier L), escalation & retry budget
            │   ├── retry_budget.py                    # Retry budget check & next-step reference logic
            │   └── templates/
            │       ├── model-eval-schema.json         # JSON schema for token costs & QA tracking
            │       ├── retry-budget.example.json      # Escalation ladder & attempt budget per task type
            │       └── routing-local.example.yaml     # Optional local-LLM (Tier L) routing template
            └── extensions/                            # 🚀 MODULAR DOMAIN OVERLAYS (Layer 1)
                └── domain-webapp/
                    ├── EXTENSION.md                   # WebApp architecture & Contract-First doc
                    ├── templates/
                    │   └── api-contract.yaml          # OpenAPI 3.0 Contract Standard
                    ├── prompts/
                    │   ├── frontend-agent.md          # Generic UI, a11y, State, Mock APIs
                    │   └── backend-agent.md           # Generic API Compliance, Security, DB Migrations
                    └── stacks/                        # ⚡ EXAMPLE TECH-STACK PROFILES (Layer 2)
                        ├── example-angular-play-spa/  # Angular 21 + Play Framework 3 BI Stack
                        │   ├── STACK.md               # Tooling, paths, commands & reuse rules
                        │   ├── templates/
                        │   │   └── kickoff-spa-template.md
                        │   └── prompts/
                        │       ├── frontend-agent-angular.md
                        │       ├── test-engineer-spa.md
                        │       └── backend-agent-play.md
                        └── example-wicket-java-admin/ # Apache Wicket 9.x + Java 17 + Tomcat Stack
                            ├── STACK.md               # Wicket patterns, Maven profiles & SQL Server
                            ├── templates/
                            │   └── kickoff-admin-template.md
                            └── prompts/
                                ├── wicket-engineer-agent.md
                                └── test-engineer-admin.md
```

---

## 🚦 Roles & Responsibilities

| Role | Primary Responsibility | Cardinal Rule |
| :--- | :--- | :--- |
| **Interview Agent** | Product Owner, Epic Decomposer, Preview Gatekeeper | Slices stories to max. 1–3 REQs; obtains human sign-off on staging preview before `main` release. |
| **Scrum Master Agent** | Interface Architect & Context Optimizer | **Publishes Interface Skeletons** before parallel execution; locks dependencies; keeps context <3k tokens. |
| **LLM Proxy & Router** | Cost & Quality Optimization | Start at cheapest tier (Workhorse/Local); escalate along the task type's ladder within a finite retry budget. |
| **Coding Agent** | Application code implementation | **Follow Skeleton & Reuse First:** Search workspace before creating files; never write own tests. |
| **Test Engineer Agent** | Test suite, AC coverage, edge cases | **Target Skeleton Signatures:** Never write app code; test objectively against the spec. |
| **QA Gatekeeper** | TDD Certifier, Test Runner, Anti-Duplication Guard | **Red-Green TDD:** Confirm tests fail on stubs first, then pass on implementation; verify zero duplicates. |
| **Security Gatekeeper** | PR security review & policy mapping | **Evidence-based:** Report only findings with code evidence; send policy server IDs/keywords only; never a compliance approval. |
