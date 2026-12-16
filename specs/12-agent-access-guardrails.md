# Spec: Host-Enforced Agent Access Rules and a Shared AGENTS.md

* **Spec version:** v1
* **Human acceptance:** pending

## 1. Goal
In consumer repositories the factory tells agents in prose not to read secrets or sensitive data, and its rules reach each host through a different file (`SKILL.md`, `.github/copilot-instructions.md`), so they drift and nothing enforces them. The factory should ship host-enforced deny rules for Claude Code, one shared `AGENTS.md` that every host reads, and a check that both are in place, so a rule no longer depends on an agent choosing to follow it.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * Templates in `templates/agent-access/` (already part of the `templates` asset group):
    * `claude-settings.example.json`: a `permissions.deny` baseline for Claude Code covering local env files (`.env`, `.env.local`, `.env.*.local`, `.vscode/local.env`), private keys and certificates (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`), and database dumps (`*.sql`, `*.sql.*`, `*.dump`, `*.bz2` in data folders), plus a clearly marked, empty list for project-specific sensitive paths (legacy imports, `Data/`, real-data fixtures). It never denies `.env.example`.
    * `AGENTS.md`: a factory block between `<!-- factory:begin -->` and `<!-- factory:end -->` (factory version, roles, gates, git rules, data rules, where the prompts live) and a project block below it that the factory never touches.
    * `CLAUDE.md` containing only `@AGENTS.md`, and a short `copilot-instructions.example.md` that points to `AGENTS.md` and adds only Copilot-specific notes.
  * A stdlib-only checker `scripts/check_agent_access.py` for consumer repositories.
  * `sync_factory.py` keeps the factory block of the consumer's `AGENTS.md` up to date with the same fail-closed three-way rule as for files, leaving everything outside the markers unchanged.
  * README "How to Use" (Option A step and Option B prompt) and `SKILL.md` updated; a Copilot section states what the factory cannot enforce there (see REQ-2).
* **Out of Scope:**
  * Using these files in the factory repository itself (follow-up dogfooding story).
  * Changing GitHub or Copilot organisation settings, or reading them through the API.
  * Sandboxing or network isolation of agents; deny rules are a guard rail, not a sandbox.
  * Path-scoped Copilot instructions (`.github/instructions/*.instructions.md` with `applyTo`) generated from `STACK.md` (separate story).
  * Block-level sync for any file other than `AGENTS.md`.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `scripts/factory_manifest.py` (`ASSET_GROUPS`, `load_manifest`, `is_protected`, `is_local_path`) and `scripts/sync_factory.py` (`plan_group`, plan-then-write, conflict reporting, symlink and path checks).
  * `scripts/check_pr_evidence.py` and `scripts/validate_spec.py` (CLI style, exit codes 0/1/2, never echoing input text).
  * `.github/copilot-instructions.md` and `SKILL.md` as sources for the factory block's content; `security/SECURE_CODING.md` for the data rules.
  * Pattern reference only (no content copied): the hackathon repository aok_hackathon_riga_2026 uses `AGENTS.md` as the single rule file with `CLAUDE.md` = `@AGENTS.md`, a marker-delimited project block, and a `.claude/settings.json` deny list for dumps, data folders, env files and keys.
* **Refactoring existing components:**
  * Yes, backward-compatible: `sync_factory.py` gains one more planned item type (the `AGENTS.md` block). It is synced only when the consumer's manifest lists the new asset group `agents-md` (default `local`, so existing manifests behave exactly as before). Existing sync tests must pass unchanged.

## 4. Requirements
* **REQ-1:** The factory ships the templates listed in scope. The deny baseline is valid Claude Code settings JSON, uses only `Read(...)` and `Edit(...)` rules, covers every category named in scope and does not block `.env.example`, `README.md`, specs or source files. The `AGENTS.md` template contains exactly one factory block with both markers on their own lines, names the factory version, and keeps the project block outside the markers.
* **REQ-2:** `check_agent_access.py [--repo DIR]` reports, without echoing file contents: a missing `.claude/settings.json`; missing baseline deny rules (by category); `defaultMode` set to `bypassPermissions` in a committed project settings file; a missing `AGENTS.md`, a missing, duplicated, nested or unterminated factory block; and a `CLAUDE.md` that does not import `AGENTS.md`. It exits 0 when all checks pass, 1 on any finding, 2 on usage errors. Its output and the README say plainly that Copilot has no repository-level equivalent of the deny list, so Copilot relies on content exclusion set by an admin and on the instructions; whether content exclusion applies to Copilot agent mode and Copilot CLI is unverified and must be checked before anyone relies on it.
* **REQ-3:** With `agents-md` set to `managed` or `extended`, the sync replaces the consumer's factory block with the target release's block only if the consumer's block equals the installed release's block (or `AGENTS.md` does not exist yet, in which case the template is installed). A locally changed block, missing or broken markers, or a symlinked `AGENTS.md` is a conflict: the run writes nothing, exits 1 and names the problem. Text outside the markers is never changed.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] A test loads `claude-settings.example.json`, checks it is a JSON object with `permissions.deny` as a list of `Read(...)`/`Edit(...)` strings, and checks one sample path per category is matched while `.env.example`, `README.md`, `specs/01-task-extractor.md` and `src/task_extractor/cli.py` are not (using `fnmatch`-style matching as documented in the template).
  - [ ] A test checks the `AGENTS.md` template has exactly one begin and one end marker, in order, each on its own line, and a project section after the end marker.
* **For REQ-2:**
  - [ ] Tests on temporary directories: a repository set up from the templates passes with exit 0; each finding listed in REQ-2 is produced by one crafted case with exit 1.
  - [ ] A settings file containing a secret-looking value (e.g. an `env` entry with a token) yields findings that never print that value.
* **For REQ-3:**
  - [ ] Tests on temporary git repositories: an unchanged block is updated and the project block stays byte-identical; a missing `AGENTS.md` is created from the template; a locally edited block, a second begin marker and a missing end marker are conflicts with exit 1 and no file changed anywhere in the consumer repository.
  - [ ] An existing manifest without `agents-md` leaves `AGENTS.md` untouched, and all existing sync tests pass unchanged.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/scripts/validate_spec.py specs/12-agent-access-guardrails.md`
* **Expected Result:** All regression and new tests pass; the spec validates. Manual check (recorded in the PR): in a throwaway repository set up from the templates, Claude Code refuses to read `.env` and a `*.pem` file through its file tools, and `check_agent_access.py` passes.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — defines which files agents may read or edit (secrets, keys, dumps) and lets the sync write into a file in the consumer repository.
* **Data handled:** internal (settings and instruction files); the protected files themselves may hold secrets or personal data and must never be read by the checker beyond what REQ-2 needs.
* **Abuse cases (as testable ACs):**
  - [ ] The checker parses `.claude/settings.json` but reports only rule names and categories, never other values from it or from `AGENTS.md` (CWE-532).
  - [ ] Marker text inside a fenced code block or an HTML comment in the project section, a second begin marker, or markers in reverse order are treated as broken markers (conflict), never as a block to overwrite, so project text cannot be replaced by a crafted marker (CWE-20).
  - [ ] A symlinked `AGENTS.md`, `CLAUDE.md` or `.claude/settings.json`, or one resolving outside the repository, is rejected by both checker and sync (CWE-59, CWE-22).
  - [ ] The README and the checker output state the limits honestly: deny rules restrict Claude Code's file tools and are not a sandbox, and the Copilot gap from REQ-2 is named; no document claims the files are protected from every tool.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (to be filled by the Scrum Master via `secure-coding-isms` before packaging).
