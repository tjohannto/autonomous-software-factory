---
name: lean-review
description: Find code bloat and refactoring opportunities - re-implemented or duplicated helpers, pass-through layers, speculative abstractions, dead code, narrating comments, unrequested docs or tests, scope creep - in a diff (pull request, branch) or in a part of the codebase. Use for "lean review", "bloat", "Aufblähung", "Duplikate", "Doubletten", "Refactoring-Kandidaten", "kann man das zusammenfassen".
---

# Lean Review

Goal: the same behaviour with less code. You point out and explain; you do not rewrite unless asked.

## Mode

Invoked as `/lean-review diff [base]`, `/lean-review scan <path or glob>`, or in plain words. A bare path means scan; nothing means diff.

- **diff**: the changes `base...HEAD`. Base: the one given, else the default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`, fallback `main`, then `master`). Judge only changed code, but search the whole repository for existing equivalents.
- **scan**: the files in the given scope. Look for clusters of similar code and for code that duplicates helpers elsewhere.

## Procedure

1. Read if present: `.github/lean-profile.md` (its settings override these defaults), `.github/copilot-instructions.md`, `AGENTS.md`, `.github/instructions/*`.
2. diff: if `scripts/lean-precheck.py` exists, run `python3 scripts/lean-precheck.py --base <base>` and use its signals, new symbols and helper inventory. Then read `git diff <base>...HEAD`, skipping lockfiles and generated files. In CI the precheck and diff are given to you instead.
3. For every new or suspicious function, class or type, search the repository (helper folders from the profile, default `utils`, `helpers`, `shared`, `common`) for an equivalent before you judge it.
4. Large diff (more than about 50 files): review new files and files the precheck flags first, and state which areas you reviewed and which you skipped.
5. Use read-only commands only (`git diff/log/show/grep`, the precheck). Do not build, run tests, edit files or commit.

## Checks

| Code | Look for |
|---|---|
| R reuse | New function, class or type that does what an existing helper, service, model or the standard library/framework already does. Cite the existing path or API. Search by behaviour (key calls, shape), not only by name. |
| D duplicate | Near-identical blocks, components, tests or config, inside the change or against the repository. |
| P pass-through / speculative | Wrapper, service or adapter without logic of its own; interface with one implementation; options, config or parameters only used by tests or never varied; empty constructors. |
| X dead | Unused members, parameters or files, scaffolding leftovers, commented-out code. |
| C comments / docs | Comments that restate the code, JSDoc/Javadoc with `@example` on internal code, new `.md`/README/summary files the task did not ask for, docs that repeat the code. |
| T tests | Test volume out of proportion to the change, repeated cases or asserts, tests of trivial getters or of mocks. |
| S scope | Changes unrelated to the stated task (PR description, issue, user request). |

Not bloat: error handling at system boundaries, comments that explain *why*, tests covering distinct behaviour, docs the repository convention requires.

Every finding needs evidence as plain-text `path:line` (not only a link), so it survives copying into PR comments. When a finding relies on a rule, name where the rule comes from (profile, instructions file, framework). Never invent findings; if unsure, say so. If the code is lean, say so in one line and stop.

## Output

Markdown, in the language of the request (default: German).

1. **Verdict** in one line: lean / some bloat / significant bloat, plus the estimated removable lines.
2. diff mode only: one line per precheck signal: confirmed, explained, or not relevant.
3. **Findings** table: `# | Code | Where | Finding | Evidence | Proposal | ~lines saved`, sorted by lines saved. At most 10 in diff mode, 20 in scan mode.
4. **scan mode only, Refactoring backlog**: grouped clusters, each with effort S/M/L and the files involved.
5. **Questions for the author**: 1–3 questions that make them check it themselves, e.g. "Gibt es dafür schon etwas in `utils/`?".

No praise, no summary of what the code does. Review the code, never the person.
