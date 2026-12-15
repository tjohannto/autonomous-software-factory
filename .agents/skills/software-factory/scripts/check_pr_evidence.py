#!/usr/bin/env python3
"""Check that a factory PR body carries the required gate evidence. Standard library only, Python 3.9+.

Checks presence of evidence only: it never proves that a role ran or replaces a human approval
(docs/agent-collaboration-contract.md §5–6). Markers: templates/pr-template.md. Spec: specs/04-pr-gate-evidence.md.
Exit codes: 0 = passed or skipped, 1 = evidence missing, 2 = usage error.

Usage: python3 check_pr_evidence.py --body pr.md|- [--changed-files files.txt] [--repo-root .] [--code-prefix src/]
"""
import argparse
import fnmatch
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MANIFEST_PATTERNS = ("requirements*.txt", "pyproject.toml", "package.json", "pom.xml", "build.sbt", "build.gradle*")
SPEC_PATH_RE = re.compile(r"specs/[A-Za-z0-9][A-Za-z0-9._/-]*\.md")
PLACEHOLDER_RE = re.compile(r"^\s*$|^\[.*\]$|^<.*>$|\b(TODO|TBD|FIXME)\b|^n/?a$", re.I)
RED_RE = re.compile(r"fail|error", re.I)
GREEN_RE = re.compile(r"\bpass|\bOK\b|\b0 failures?\b", re.I)
VERDICT_RE = re.compile(r"^(PASS|BLOCKED|NOT CHECKED \((?P<reason>[^()]*)\))(?:\s+[—–-]\s.*)?$")
SECURITY_RELEVANT_RE = re.compile(r"\*\*Security-relevant:\*\*\s*\[?\s*(Yes|No)\b", re.I)


@dataclass
class Result:
    skipped: bool = False
    errors: list = field(default_factory=list)


def marker(body, name):
    """Value after `**<name>:**` on a line, or None when the marker is absent."""
    match = re.search(r"^\s*(?:[*-]\s*)?\*\*" + re.escape(name) + r":\*\*[ \t]*(.*)$", body, re.M)
    return match.group(1).strip() if match else None


def is_placeholder(value):
    return value is None or bool(PLACEHOLDER_RE.search(value.strip().strip("`").strip()))


def is_manifest(path):
    return any(fnmatch.fnmatch(PurePosixPath(path).name, p) for p in MANIFEST_PATTERNS)


def check_spec(body, repo_root, errors):
    """Validate the Spec File marker; return the spec path if it exists, else None."""
    value = marker(body, "Spec File")
    if is_placeholder(value):
        errors.append("Spec File: missing or placeholder — reference the approved spec as `specs/<story>.md`.")
        return None
    path = value.strip().strip("`").strip()
    if not SPEC_PATH_RE.fullmatch(path) or ".." in PurePosixPath(path).parts:
        errors.append("Spec File: must be a path of the form `specs/<story>.md` inside the repository.")
        return None
    spec = (repo_root / path).resolve()
    if not spec.is_relative_to((repo_root / "specs").resolve()) or not spec.is_file():
        errors.append(f"Spec File: {path} does not exist in this repository.")
        return None
    return spec


def check_tdd(body, errors):
    for name, pattern, hint in (("RED evidence", RED_RE, "tests failed against the skeleton"),
                                ("GREEN evidence", GREEN_RE, "tests passed against the implementation")):
        value = marker(body, name)
        if is_placeholder(value):
            errors.append(f"{name}: missing or placeholder — give command, commit and result ({hint}).")
        elif not pattern.search(value):
            errors.append(f"{name}: result does not show that {hint}.")


def check_security(body, spec, errors):
    value = marker(body, "Gate verdict")
    match = VERDICT_RE.match(value or "")
    if match is None or (match.group("reason") is not None and not match.group("reason").strip()):
        errors.append("Gate verdict: must be exactly one of PASS, BLOCKED, NOT CHECKED (<reason>).")
        return
    if match.group(1) == "BLOCKED":
        errors.append("Gate verdict: BLOCKED — the Security Gatekeeper reported blocking findings.")
    elif match.group("reason") is not None and spec is not None:
        relevant = SECURITY_RELEVANT_RE.search(spec.read_text(encoding="utf-8", errors="replace"))
        if relevant and relevant.group(1).lower() == "yes":
            errors.append("Gate verdict: NOT CHECKED, but the spec is Security-relevant: Yes — "
                          "a Security Gatekeeper review is required.")


def check_dependencies(body, changed_files, errors):
    manifests = sorted(f for f in changed_files if is_manifest(f))
    if not manifests:
        return
    value = marker(body, "New dependencies")
    if is_placeholder(value) or re.fullmatch(r"none\.?", value.strip("`").strip(), re.I):
        errors.append(f"New dependencies: {len(manifests)} dependency manifest(s) changed — declare each new or "
                      "changed package with pinned version, or 'None — <reason>'.")


def check(body, changed_files, repo_root, code_prefixes=("src/",)):
    """Check PR body evidence. changed_files=None means unknown (only the spec reference decides scope)."""
    repo_root = Path(repo_root)
    changed = list(changed_files or [])
    touches_code = any(f.startswith(tuple(code_prefixes)) or is_manifest(f) for f in changed)
    if not touches_code and marker(body, "Spec File") is None:
        return Result(skipped=True)
    errors = []
    spec = check_spec(body, repo_root, errors)
    check_tdd(body, errors)
    check_security(body, spec, errors)
    check_dependencies(body, changed, errors)
    return Result(errors=errors)


def read_text(source):
    return sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a factory PR body for required gate evidence.")
    parser.add_argument("--body", required=True, help="PR body file, or - for stdin")
    parser.add_argument("--changed-files", help="file with one changed path per line")
    parser.add_argument("--repo-root", default=".", help="repository root (default: .)")
    parser.add_argument("--code-prefix", action="append", help="code path prefix (repeatable, default: src/)")
    args = parser.parse_args(argv)

    changed = None
    if args.changed_files:
        changed = [l.strip() for l in read_text(args.changed_files).splitlines() if l.strip()]
    result = check(read_text(args.body), changed, args.repo_root, tuple(args.code_prefix or ["src/"]))

    # Never echo PR body text: in CI it could inject workflow commands (e.g. `::stop-commands::`).
    if result.skipped:
        print("Gate evidence: skipped — no code path or dependency manifest changed and no spec referenced.")
        return 0
    if not result.errors:
        print("Gate evidence: OK — spec, RED/GREEN evidence and security verdict present. "
              "This confirms evidence is declared, not that it is true; human approvals still apply.")
        return 0
    print(f"Gate evidence: FAILED ({len(result.errors)} issue(s)). Fill in the markers from the factory PR template:")
    for error in result.errors:
        print(f"  - {error}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
