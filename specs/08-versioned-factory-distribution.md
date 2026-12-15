# Spec: Versioned distribution of factory assets

* **Spec version:** v1
* **Human acceptance:** pending

## 1. Goal
Projects adopt the factory by copying `.agents/`. Copies drift, local edits are lost on the next copy, and nobody knows which factory version a project runs. Tagged releases, a consumer manifest and a fail-closed sync that opens a pull request make distribution versioned and reviewable.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:**
  * SemVer release tags (`vX.Y.Z` on `main`) as the unit of distribution and a short release procedure in `README.md`.
  * A consumer manifest `.factory.json` (JSON, because the factory is stdlib-only and Python has no YAML parser): source repository, pinned version, a mode per asset group (`managed`, `extended`, `local`) and protected paths; plus `scripts/factory_manifest.py` to validate it.
  * Reserved `local/` folders inside asset groups (e.g. `prompts/local/`) that sync never touches.
  * `scripts/sync_factory.py`: a three-way update from the installed to the target version that plans every change first and writes nothing if any conflict exists.
  * An example consumer workflow `templates/workflows/factory-sync.example.yml` that runs the sync and opens a pull request.
* **Out of Scope:**
  * Publishing to a package registry; syncing specs or project code; migrating existing consumers.
  * Creating a release tag (a human release step).
  * Signature verification of release tags (possible follow-up).

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `scripts/validate_spec.py` and `scripts/check_pr_evidence.py` (CLI style, exit codes, stdlib only), `tests/test_check_pr_evidence.py` (loading scripts via `importlib`).
  * `.github/workflows/factory-gates.yml` (untrusted input via `env`, minimal permissions) as the pattern for the example workflow.
  * `.agents/skills/lean-review/`: already a vendored, never-edited copy, becomes the `lean-review` asset group.
* **Refactoring existing components:**
  * No. README "How to Use" Option A switches from `cp -r` to manifest + sync.

## 4. Requirements
* **REQ-1:** The manifest declares `source` (https URL), `version` (exact `vX.Y.Z`), `assets` (known group → `managed` | `extended` | `local`; unlisted groups are `local`) and optional `protected_paths` (relative paths inside the repository). The validator rejects unknown keys and groups, invalid modes, unpinned versions, non-https sources and paths that are absolute or contain `..`.
* **REQ-2:** For every `managed` and `extended` group, the sync updates a consumer file only if it equals the installed upstream version or is missing, deletes it only if upstream deleted it and it is unchanged, and treats any other difference as a conflict. A `managed` group additionally treats consumer files that upstream does not ship as a conflict; an `extended` group keeps them. `local` groups, `local/` folders and protected paths are never read for changes or written.
* **REQ-3:** The sync plans all changes before writing; any conflict, an unsafe target path (outside the repository or through a symlink) or a symlink in the source ends the run with exit code 1 and no file changed. On success it writes the files and the new manifest version. The example workflow opens a pull request on a new branch instead of pushing to the default branch, with minimal permissions and no untrusted input interpolated into shell.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] Tests: the shipped example manifest is valid; an unknown group, an invalid mode, a range or branch as version, a non-https source and a `..` protected path are each rejected with exit code 1.
* **For REQ-2:**
  - [ ] Tests on temporary git repositories: an unchanged managed file is updated, a new upstream file is added, an unchanged file deleted upstream is removed, `local` groups, `local/` folders and protected paths stay untouched, and an `extended` group keeps local additions.
* **For REQ-3:**
  - [ ] Tests: a locally changed managed file, or an extra file in a managed group, is a conflict with exit code 1 and no file in the consumer repository changed, including files that would have been updated without conflict.
  - [ ] The example workflow has `contents: write` and `pull-requests: write` only, passes the version through `env`, and creates a branch and pull request; README "How to Use" describes adoption via manifest + sync.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v`, `python3 .agents/skills/software-factory/scripts/factory_manifest.py .agents/skills/software-factory/templates/factory-manifest.example.json` and a manual `--dry-run` against a temporary consumer repository (documented in the PR).
* **Expected Result:** All tests pass; the example manifest is valid; the dry run lists the planned changes and writes nothing.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** Yes — writes files into consumer repositories, runs `git` against a configurable source and runs in CI with write permissions.
* **Data handled:** internal (factory assets and the consumer repository's files under the asset group paths)
* **Abuse cases (as testable ACs):**
  - [ ] A manifest path or version that tries to leave the repository or inject options (`../x`, `/etc/x`, `--upload-pack=x`) is rejected before any `git` call or write.
  - [ ] A consumer path that is a symlink, or lies under a symlinked folder, is a conflict and is never written through.
  - [ ] A source tree containing a symlink in an asset group is rejected without writes.
* **Applicable policy (filled by Scrum Master, IDs only):** Policy data date 2026-07-29 (`secure-coding-isms`). ISCC-08.04.24.03 (`test_release/build_release/cicd_integrity`: least-privilege CI, pipeline changes reviewed via PR); ISCC-08.04.30.01–04 (`test_release/build_release/artifact_integrity`, CWE-494: integrity of fetched code); `coding/input_validation/injection` (CWE-78: no shell, `--` before git positionals); `coding/input_validation/file_uploads` (CWE-22: path checks, plus CWE-59 symlink checks). Residual risk, follow-up: release tags are mutable and unsigned; the synced diff is reviewed in the pull request, but the release is not verified against a pinned commit SHA or tag signature (CWE-494). Actions in the example workflow are pinned by major tag like the factory's own workflows, not by SHA.
