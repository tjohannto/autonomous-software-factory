#!/usr/bin/env python3
"""Validate a consumer's factory manifest (.factory.json).

The manifest pins which factory release a consumer repository runs and how
each asset group is synced (see README "How to Use" and
specs/08-versioned-factory-distribution.md):

    {
      "source": "https://github.com/example-org/autonomous-software-factory.git",
      "version": "v1.2.0",
      "assets": {"prompts": "managed", "stacks": "local"},
      "protected_paths": [".agents/skills/software-factory/prompts/coding-agent.md"]
    }

Modes: managed (sync owns the group; local changes or extra files are
conflicts), extended (sync updates upstream files and keeps local additions),
local (never touched). Groups not listed are local. Files in a folder named
`local/` and protected paths are never touched by sync.

Usage: factory_manifest.py MANIFEST [MANIFEST ...]
Exit code: 0 if every manifest is valid, 1 otherwise (2 for usage errors).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath

FACTORY = ".agents/skills/software-factory/"

# Asset group -> paths in both the factory and the consumer repository.
# A trailing "/" marks a folder (synced recursively), otherwise a single file.
ASSET_GROUPS: dict[str, tuple[str, ...]] = {
    "core": (
        FACTORY + "SKILL.md",
        FACTORY + "security/",
        FACTORY + "proxy/PROXY_ARCHITECTURE.md",
        FACTORY + "proxy/retry_budget.py",
    ),
    "prompts": (FACTORY + "prompts/",),
    "templates": (FACTORY + "templates/",),
    "scripts": (FACTORY + "scripts/",),
    "proxy-templates": (FACTORY + "proxy/templates/",),
    "stacks": (FACTORY + "extensions/",),
    "workflows": (
        ".github/workflows/spec-validation.yml",
        ".github/workflows/factory-gates.yml",
    ),
    "lean-review": (".agents/skills/lean-review/",),
}
MODES = ("managed", "extended", "local")
KEYS = {"source", "version", "assets", "protected_paths"}
LOCAL_DIR = "local"

VERSION_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?$")
# No user info (no credentials in the manifest), no query, no whitespace.
SOURCE_RE = re.compile(r"^https://[A-Za-z0-9.-]+(?::\d+)?/[A-Za-z0-9._~/-]+$")


def is_valid_version(value: object) -> bool:
    return isinstance(value, str) and bool(VERSION_RE.fullmatch(value))


def path_error(value: object) -> str | None:
    """Return why value is not a safe repository-relative POSIX path, or None."""
    if not isinstance(value, str) or not value.strip():
        return "must be a non-empty string"
    if "\\" in value or "\0" in value:
        return "must use '/' and contain no backslash or NUL"
    path = PurePosixPath(value)
    if path.is_absolute():
        return "must be relative to the repository root"
    if any(part in ("..", ".") for part in value.rstrip("/").split("/")):
        return "must not contain '.' or '..' segments"
    return None


def validate_manifest(data: object) -> list[str]:
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]
    errors = [f"unknown key '{key}'" for key in sorted(set(data) - KEYS)]

    source = data.get("source")
    if not isinstance(source, str) or not SOURCE_RE.fullmatch(source) or ".." in source:
        errors.append("source must be an https URL without credentials, query or '..'")

    if not is_valid_version(data.get("version")):
        errors.append("version must be a pinned release tag 'vX.Y.Z' (no range, branch or 'latest')")

    assets = data.get("assets")
    if not isinstance(assets, dict):
        errors.append("assets must be an object mapping asset group to mode")
    else:
        for group, mode in assets.items():
            if group not in ASSET_GROUPS:
                errors.append(f"unknown asset group '{group}' (known: {', '.join(ASSET_GROUPS)})")
            if mode not in MODES:
                errors.append(f"asset group '{group}' has invalid mode {mode!r} (allowed: {', '.join(MODES)})")

    protected = data.get("protected_paths", [])
    if not isinstance(protected, list):
        errors.append("protected_paths must be a list of repository-relative paths")
    else:
        for value in protected:
            problem = path_error(value)
            if problem:
                errors.append(f"protected path {value!r} {problem}")
    return errors


def group_modes(data: dict) -> dict[str, str]:
    """Mode per known asset group; unlisted groups are local."""
    assets = data.get("assets", {})
    return {group: assets.get(group, "local") for group in ASSET_GROUPS}


def is_local_path(rel: str) -> bool:
    """True for files inside a reserved `local/` folder."""
    return LOCAL_DIR in PurePosixPath(rel).parts[:-1]


def is_protected(rel: str, protected: list[str]) -> bool:
    for path in protected:
        prefix = path.rstrip("/")
        if rel == prefix or rel.startswith(prefix + "/"):
            return True
    return False


def load_manifest(path: Path) -> tuple[dict | None, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, [f"cannot read manifest: {exc.strerror or exc.__class__.__name__}"]
    except (UnicodeDecodeError, ValueError) as exc:
        return None, [f"manifest is not valid JSON: {exc}"]
    errors = validate_manifest(data)
    return (data if not errors else None), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate factory consumer manifests (.factory.json).")
    parser.add_argument("manifests", nargs="+", type=Path, help="manifest file(s) to validate")
    args = parser.parse_args(argv)
    ok = True
    for path in args.manifests:
        _, errors = load_manifest(path)
        if errors:
            ok = False
            print(f"FAIL {path}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"OK   {path}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
