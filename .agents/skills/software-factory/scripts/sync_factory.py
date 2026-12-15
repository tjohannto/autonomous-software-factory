#!/usr/bin/env python3
"""Update a consumer repository's factory assets from one release to another.

Reads the consumer manifest (.factory.json, see factory_manifest.py), fetches
the installed and the target release of the factory and does a three-way
update per file of every `managed` and `extended` asset group:

* consumer file equals the installed release, or is missing -> take the target
* upstream deleted an unchanged file                       -> delete it
* consumer already equals the target                        -> nothing to do
* anything else (local change, symlink, unsafe path)        -> conflict

A `managed` group also reports consumer files that upstream does not ship as a
conflict; an `extended` group keeps them. `local` groups, files in `local/`
folders and protected paths are never touched.

Fail closed: every change is planned first. If there is any conflict, nothing
is written. On success the files and the manifest version are updated; review
the result as a pull request (see templates/workflows/factory-sync.example.yml).

Usage: sync_factory.py --to vX.Y.Z [--repo DIR] [--manifest FILE] [--source URL|DIR] [--dry-run]
Exit code: 0 on success or nothing to do, 1 on conflicts or errors, 2 for usage errors.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_manifest as fm  # noqa: E402

GIT_TIMEOUT_SECONDS = 300


class SyncError(Exception):
    pass


@dataclass
class UpstreamFile:
    data: bytes
    executable: bool


@dataclass
class Plan:
    writes: dict[str, UpstreamFile] = field(default_factory=dict)
    deletes: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.writes or self.deletes or self.conflicts)


def fetch_release(source: str, version: str, dest: Path) -> Path:
    """Shallow-clone one release tag of the factory into dest (no shell, no hooks run)."""
    if not fm.is_valid_version(version):
        raise SyncError(f"refusing to fetch invalid version {version!r}")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    cmd = [
        "git", "-c", "protocol.ext.allow=never", "-c", "advice.detachedHead=false",
        "clone", "--quiet", "--depth", "1", "--no-tags", "--branch", version, "--", source, str(dest),
    ]
    try:
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SyncError(f"cannot run git to fetch {version}: {exc.__class__.__name__}") from None
    if result.returncode != 0:
        detail = result.stderr.strip().splitlines()[-1:] or ["unknown error"]
        raise SyncError(f"cannot fetch {version} from source: {detail[0]}")
    return dest


def _symlink_component(root: Path, rel: str) -> str | None:
    """Return the first path component of root/rel that is a symlink, if any."""
    current = root
    for part in rel.rstrip("/").split("/"):
        current = current / part
        if current.is_symlink():
            return str(current.relative_to(root))
    return None


def _walk_files(root: Path, folder: str) -> list[str]:
    """Repository-relative paths of all entries below folder that are not directories."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root / folder):
        base = Path(dirpath)
        entries = filenames + [d for d in dirnames if (base / d).is_symlink()]
        for name in entries:
            found.append(str((base / name).relative_to(root)).replace(os.sep, "/"))
    return sorted(found)


def collect_upstream(tree: Path, group: str) -> dict[str, UpstreamFile]:
    """Files of one asset group in a fetched release; rejects symlinks."""
    files: dict[str, UpstreamFile] = {}
    for path in fm.ASSET_GROUPS[group]:
        link = _symlink_component(tree, path)
        if link:
            raise SyncError(f"source release contains a symlink at {link}")
        candidates = _walk_files(tree, path) if path.endswith("/") else [path]
        for rel in candidates:
            target = tree / rel
            if target.is_symlink():
                raise SyncError(f"source release contains a symlink at {rel}")
            if not target.is_file() or fm.is_local_path(rel):
                continue
            files[rel] = UpstreamFile(target.read_bytes(), os.access(target, os.X_OK))
    return files


def _unsafe_target(repo: Path, rel: str) -> str | None:
    link = _symlink_component(repo, rel)
    if link:
        return f"path goes through symlink {link}"
    try:
        (repo / rel).resolve().relative_to(repo.resolve())
    except ValueError:
        return "path resolves outside the repository"
    return None


def plan_group(repo: Path, group: str, mode: str, base: dict[str, UpstreamFile],
               target: dict[str, UpstreamFile], protected: list[str], plan: Plan) -> None:
    for rel in sorted(set(base) | set(target)):
        if fm.is_protected(rel, protected):
            continue
        unsafe = _unsafe_target(repo, rel)
        if unsafe:
            plan.conflicts.append(f"{rel}: {unsafe}")
            continue
        path = repo / rel
        if path.exists() and not path.is_file():
            plan.conflicts.append(f"{rel}: exists but is not a regular file")
            continue
        current = path.read_bytes() if path.exists() else None
        old, new = base.get(rel), target.get(rel)
        if current == (new.data if new else None):
            continue
        if current is None:
            plan.writes[rel] = new  # missing locally: install or restore
        elif old is not None and current == old.data:
            if new is None:
                plan.deletes.append(rel)
            else:
                plan.writes[rel] = new
        else:
            plan.conflicts.append(f"{rel}: changed locally ({mode} group '{group}'); move changes to a local/ folder or protect the path")

    if mode != "managed":
        return
    for folder in (p for p in fm.ASSET_GROUPS[group] if p.endswith("/")):
        if _symlink_component(repo, folder) or not (repo / folder).is_dir():
            continue
        for rel in _walk_files(repo, folder):
            if rel in base or rel in target or fm.is_local_path(rel) or fm.is_protected(rel, protected):
                continue
            plan.conflicts.append(f"{rel}: not shipped by the factory (managed group '{group}'); move it to a local/ folder or use mode 'extended'")


def build_plan(repo: Path, manifest: dict, base_tree: Path, target_tree: Path) -> Plan:
    plan = Plan()
    protected = manifest.get("protected_paths", [])
    for group, mode in fm.group_modes(manifest).items():
        if mode == "local":
            continue
        base = collect_upstream(base_tree, group)
        target = base if target_tree == base_tree else collect_upstream(target_tree, group)
        plan_group(repo, group, mode, base, target, protected, plan)
    return plan


def write_file_safely(path: Path, data: bytes, mode: int = 0o644) -> None:
    """Write via a fresh temp file in the same folder and an atomic rename.

    mkstemp creates the temp file exclusively (O_CREAT | O_EXCL), so a planted
    file or symlink can never be written through; os.replace then swaps the
    path itself, never a symlink's target.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".factory-sync")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            os.fchmod(handle.fileno(), mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def apply_plan(repo: Path, plan: Plan) -> None:
    for rel, upstream in plan.writes.items():
        write_file_safely(repo / rel, upstream.data, 0o755 if upstream.executable else 0o644)
    for rel in plan.deletes:
        (repo / rel).unlink()


def _manifest_through_symlink(repo: Path, manifest_path: Path) -> bool:
    """True if the manifest is a symlink or, inside the repository, lies under one."""
    if manifest_path.is_symlink():
        return True
    try:
        rel = manifest_path.relative_to(repo)
    except ValueError:
        return False
    return _symlink_component(repo, rel.as_posix()) is not None


def _print_plan(plan: Plan, out) -> None:
    for rel in sorted(plan.writes):
        print(f"write    {rel}", file=out)
    for rel in plan.deletes:
        print(f"delete   {rel}", file=out)
    for conflict in plan.conflicts:
        print(f"CONFLICT {conflict}", file=out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync factory assets in a consumer repository to a release.")
    parser.add_argument("--to", required=True, dest="target", help="target release tag vX.Y.Z")
    parser.add_argument("--repo", type=Path, default=Path("."), help="consumer repository root (default: .)")
    parser.add_argument("--manifest", type=Path, help="manifest path (default: <repo>/.factory.json)")
    parser.add_argument("--source", help="override the manifest source with an https URL or a local factory checkout")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    args = parser.parse_args(argv)

    repo = args.repo.resolve()
    manifest_path = (args.manifest or repo / ".factory.json").absolute()
    if _manifest_through_symlink(repo, manifest_path):
        print(f"error: {manifest_path}: manifest must not be or lie under a symlink", file=sys.stderr)
        return 1
    manifest, errors = fm.load_manifest(manifest_path)
    if errors:
        for error in errors:
            print(f"error: {manifest_path}: {error}", file=sys.stderr)
        return 1
    if not fm.is_valid_version(args.target):
        print(f"error: --to must be a release tag vX.Y.Z, got {args.target!r}", file=sys.stderr)
        return 1

    source = manifest["source"]
    if args.source:
        local = Path(args.source)
        if local.is_dir():
            source = str(local.resolve())
        elif fm.SOURCE_RE.fullmatch(args.source):
            source = args.source
        else:
            print("error: --source must be an https URL or an existing directory", file=sys.stderr)
            return 1

    installed = manifest["version"]
    try:
        with tempfile.TemporaryDirectory(prefix="factory-sync-") as tmp:
            base_tree = fetch_release(source, installed, Path(tmp) / "base")
            target_tree = base_tree if args.target == installed else fetch_release(source, args.target, Path(tmp) / "target")
            plan = build_plan(repo, manifest, base_tree, target_tree)
    except SyncError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"factory sync {installed} -> {args.target}")
    _print_plan(plan, sys.stdout)
    if plan.conflicts:
        sys.stdout.flush()
        print(f"{len(plan.conflicts)} conflict(s): nothing was written.", file=sys.stderr)
        return 1
    if args.dry_run:
        print("dry run: nothing was written.")
        return 0
    if plan.empty and args.target == installed:
        print("already up to date.")
        return 0

    apply_plan(repo, plan)
    if args.target != installed:
        manifest["version"] = args.target
        write_file_safely(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(f"{len(plan.writes)} written, {len(plan.deletes)} deleted; manifest at {args.target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
