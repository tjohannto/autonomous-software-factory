# Spec: Factory MCP Server for Deterministic Gates

* **Spec version:** v1
* **Human acceptance:** pending

## 1. Goal
The factory's deterministic checks (spec validation, PR evidence, execution traces, retry budget, retrospective, manifest) exist only as CLI scripts, so every agent host has to know their paths, flags and exit codes and guess how to call them. A small local MCP server makes the same checks callable as typed tools from Copilot Chat (VS Code), Copilot CLI and Claude Code alike, without any model call, so agents run the gates instead of improvising them.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * A stdlib-only MCP server `scripts/factory_mcp.py` (Python 3.9+, JSON-RPC 2.0 over stdio, one message per line) with `initialize`, `ping`, `tools/list` and `tools/call`; protocol messages on stdout, diagnostics on stderr only.
  * Six read-only tools that call the existing functions in-process and return structured JSON:
    * `factory_validate_spec`: `spec` (path) → `validate_spec.validate_file`.
    * `factory_check_pr_evidence`: `body` (PR text), optional `changed_files` (list of paths) → the checks of `check_pr_evidence.py`.
    * `factory_check_trace`: `traces` (paths), optional `budget` (path) → `check_trace.check_files`.
    * `factory_retry_next_step`: `task_type`, `failures` (list of `{tier, failure}`), optional `local_enabled`, `cost_usd`, `stop_condition`, `budget` (path, default: the shipped example) → `retry_budget.next_step`.
    * `factory_retrospective`: `log` (path), optional `trace_dir`, `budget`, `since`, `until`, `days` → the Markdown report of `factory_retrospective.py` as text.
    * `factory_validate_manifest`: `manifest` (path) → `factory_manifest.load_manifest` and `validate_manifest`.
  * Host adapters in the factory repository: `.mcp.json` (Claude Code) and `.vscode/mcp.json` (Copilot Chat), plus a short section in the skill `SKILL.md` and in `.github/copilot-instructions.md` naming the tools and when to use them.
* **Out of Scope:**
  * Any LLM or network call, worker dispatch to cheap models, parallel candidates and an endpoint allowlist; these are the follow-up "worker dispatch" story and wait for the results of the migration-factory spike (aok_hackathon_riga_2026 parent issue 51: Copilot Chat 52, Copilot CLI 53, OpenCode as agentic worker 55, live run 56). The spike already rules out one route: Claude Code subagents on non-Anthropic models through a gateway are unsupported, so workers are reached through MCP tools, not through host subagent settings (issue 54).
  * Tools that write files or run commands: `sync_factory.py` stays CLI-only.
  * Background jobs and job polling (no tool here runs long enough to need them).
  * Shipping the adapters to consumer repositories through the manifest sync (spec 08); a new asset group can follow once the server is stable.
  * Copilot CLI registration beyond documenting the `/mcp add` command.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `scripts/validate_spec.py` (`load_template`, `validate_file`), `scripts/check_pr_evidence.py`, `scripts/check_trace.py` (`load_schema`, `check_files`), `scripts/factory_manifest.py` (`load_manifest`, `validate_manifest`), `scripts/factory_retrospective.py`, `proxy/retry_budget.py` (`load_budget`, `next_step`, `Attempt`, `BudgetError`).
  * Pattern reference only (no code copied): the stdio MCP server of the migration-factory pilot (aok_hackathon_riga_2026 PR 50): tool errors as `isError` results, server stays alive on exceptions, one shared playbook with thin host adapters. Lesson from its first test (issue 54): a precondition problem reported as a gate `FAIL` sent the orchestrator off to "fix" the wrong thing; it had to become a separate `BLOCKED` result. REQ-2 builds this in from the start.
* **Refactoring existing components:**
  * Yes, backward-compatible: where a script only exposes its logic through `main()` (`check_pr_evidence.py`, `factory_retrospective.py`), extract a pure function that returns the result and let `main()` call it. CLI flags, output and exit codes stay unchanged; the existing tests must pass without edits.

## 4. Requirements
* **REQ-1:** The server speaks MCP over stdio: it answers `initialize` with a protocol version from its own supported list (the client's version if supported, otherwise the server's latest), `serverInfo` and the `tools` capability; ignores notifications; returns JSON-RPC errors for malformed JSON (-32700), unknown methods (-32601) and internal failures (-32603) without stack traces; reports tool failures as `isError: true` results and keeps running.
* **REQ-2:** The six tools listed in scope validate their arguments against their declared `inputSchema` (unknown keys and wrong types are rejected), call the existing functions in-process, never write files, start processes or open network connections, and return a JSON result with an overall verdict plus the same findings the CLI reports. The verdict keeps content findings apart from precondition problems: `passed` / `failed` (the input was checked and has findings) versus `error` with a reason (input missing, unreadable, unparsable, or a referenced budget or schema invalid), and `RUN` / `BLOCKED` for the retry budget. An agent must never be able to read a precondition problem as a content finding.
* **REQ-3:** Every path argument is resolved against the repository root (the server's working directory, or `--repo-root`) and rejected if it resolves outside it, is a symlink pointing outside it, or does not exist; the adapters `.mcp.json` and `.vscode/mcp.json` start the server with `python3 .agents/skills/software-factory/scripts/factory_mcp.py`, and the docs name each tool and the gate it replaces.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] A test drives the server through in-memory streams: `initialize` with a supported and with an unknown protocol version, `notifications/initialized`, `tools/list`, `ping`, an unknown method and a malformed line; every response matches the expected JSON-RPC shape and the server processes the next message after each error.
  - [ ] A tool that raises an exception yields `isError: true` with the exception type and a short message, no traceback and no absolute paths outside the repository.
  - [ ] Nothing but protocol messages is written to stdout.
* **For REQ-2:**
  - [ ] For each tool, a test calls it on the existing fixtures (`specs/10-weekly-retrospective.md`, `tests/fixtures/trace/complete.jsonl` and `broken.jsonl`, `tests/fixtures/retrospective/*`, the shipped retry budget, `factory-manifest.example.json`) and the verdict and findings equal the CLI's result on the same input.
  - [ ] `factory_retry_next_step` returns `RUN` on tier 2 for a fresh `CODE_GEN` package, and `BLOCKED` with `NO_PROGRESS` and with `BUDGET_EXHAUSTED` for crafted failure lists.
  - [ ] Calls with a missing required argument, an unknown key or a wrong type return `isError: true` and call no script function.
  - [ ] A missing spec file, a truncated trace and an invalid budget file each return verdict `error` with a reason, never `failed`.
  - [ ] All existing tests pass unchanged after the extraction refactoring.
* **For REQ-3:**
  - [ ] Paths such as `../outside.md`, an absolute path outside the root and a symlink inside the root pointing outside are rejected with `isError: true`; the message does not reveal the resolved absolute target.
  - [ ] A test parses `.mcp.json` and `.vscode/mcp.json` and checks that both start the same server command without secrets or environment values.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v` and `python3 .agents/skills/software-factory/scripts/validate_spec.py specs/11-factory-mcp-server.md`
* **Expected Result:** All regression and new tests pass; the spec validates. Manual check (recorded in the PR): the server shows its six tools in Copilot Chat (primary host) and in Claude Code, and `factory_validate_spec` on this spec returns `passed`. Claude Code starts a project MCP server only after a person has approved it once (trust prompt, status `Pending approval`); that approval is done by the human tester, never by an agent, and the docs say so.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — new local interface whose arguments (file paths, PR text, trace data) come from a model-driven client and may be shaped by prompt injection.
* **Data handled:** internal (specs, PR bodies, traces, eval metadata from the local checkout); no personal data and no secrets expected, but trace and PR content is untrusted.
* **Abuse cases (as testable ACs):**
  - [ ] Path traversal via `..`, absolute paths or symlinks to files outside the repository root is rejected for every path argument (CWE-22, CWE-59).
  - [ ] No tool executes a shell, a subprocess or `eval`, opens a network socket or writes a file; a test patches `subprocess`, `socket` and `open` in write mode and asserts they are not used during tool calls (CWE-78).
  - [ ] Field values from traces and eval logs are reported the way the CLIs already do (enum values and positions only, no free-text echo), so injected Markdown, mentions or instructions in input files do not reach the agent verbatim (CWE-117).
  - [ ] Oversized input (a PR body above 1 MiB, more than 200 paths, a JSON-RPC line above 4 MiB) is rejected with an error instead of being processed (CWE-400).
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (to be filled by the Scrum Master via `secure-coding-isms` before packaging).
