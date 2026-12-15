import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".agents/skills/software-factory/scripts"

sys.path.insert(0, str(SCRIPTS))
import sync_factory as sf  # noqa: E402

F = ".agents/skills/software-factory/"
LEAN = ".agents/skills/lean-review/"

V1 = {
    F + "prompts/a.md": "a1\n",
    F + "prompts/b.md": "b1\n",
    F + "prompts/gone.md": "gone1\n",
    F + "templates/t.md": "t1\n",
    F + "extensions/domain/STACK.md": "stack1\n",
    LEAN + "scripts/precheck.py": "#!/usr/bin/env python3\n",
}
V2 = {
    F + "prompts/a.md": "a2\n",
    F + "prompts/b.md": "b2\n",
    F + "prompts/new.md": "new2\n",
    F + "templates/t.md": "t2\n",
    F + "extensions/domain/STACK.md": "stack2\n",
    LEAN + "scripts/precheck.py": "#!/usr/bin/env python3\nprint('v2')\n",
}
ASSETS = {"prompts": "managed", "templates": "extended", "stacks": "local", "lean-review": "managed"}

GIT_ENV = dict(
    os.environ,
    GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
    GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid",
    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
)


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


def write_tree(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if rel.endswith(".py"):
            path.chmod(0o755)


@unittest.skipUnless(shutil.which("git"), "git is required")
class SyncFactoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.source = tmp / "factory"
        self.repo = tmp / "consumer"
        self.source.mkdir()
        self.repo.mkdir()
        git(self.source, "init", "-q", "-b", "main")
        for tag, files in (("v1.0.0", V1), ("v2.0.0", V2)):
            for old in list(self.source.rglob("*")):
                if old.is_file() and ".git" not in old.parts:
                    old.unlink()
            write_tree(self.source, files)
            git(self.source, "add", "-A")
            git(self.source, "commit", "-q", "-m", tag)
            git(self.source, "tag", tag)
        self.write_manifest("v1.0.0")
        self.assertEqual(self.sync("v1.0.0")[0], 0)  # adoption: install v1.0.0

    def tearDown(self):
        self._tmp.cleanup()

    def write_manifest(self, version, **extra):
        data = {"source": "https://example.invalid/factory.git", "version": version, "assets": ASSETS}
        data.update(extra)
        (self.repo / ".factory.json").write_text(json.dumps(data), encoding="utf-8")

    def manifest_version(self):
        return json.loads((self.repo / ".factory.json").read_text(encoding="utf-8"))["version"]

    def sync(self, target, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sf.main(["--to", target, "--repo", str(self.repo), "--source", str(self.source), *extra])
        return code, out.getvalue() + err.getvalue()

    def read(self, rel):
        path = self.repo / rel
        return path.read_text(encoding="utf-8") if path.exists() else None

    def snapshot(self):
        return {
            str(p.relative_to(self.repo)): p.read_bytes()
            for p in self.repo.rglob("*") if p.is_file() and not p.is_symlink()
        }

    def test_adoption_installs_synced_groups_only(self):
        self.assertEqual(self.read(F + "prompts/a.md"), "a1\n")
        self.assertEqual(self.read(F + "templates/t.md"), "t1\n")
        self.assertIsNone(self.read(F + "extensions/domain/STACK.md"))  # stacks: local
        self.assertTrue(os.access(self.repo / LEAN / "scripts/precheck.py", os.X_OK))

    def test_update_unchanged_files(self):
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read(F + "prompts/a.md"), "a2\n")
        self.assertEqual(self.read(F + "prompts/new.md"), "new2\n")
        self.assertIsNone(self.read(F + "prompts/gone.md"))
        self.assertEqual(self.read(F + "templates/t.md"), "t2\n")
        self.assertEqual(self.manifest_version(), "v2.0.0")

    def test_local_changes_conflict_and_nothing_is_written(self):
        (self.repo / F / "prompts/b.md").write_text("my edit\n", encoding="utf-8")
        (self.repo / F / "prompts/extra.md").write_text("extra\n", encoding="utf-8")
        before = self.snapshot()
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("CONFLICT " + F + "prompts/b.md", out)
        self.assertIn("CONFLICT " + F + "prompts/extra.md", out)
        self.assertEqual(self.snapshot(), before)  # a.md, t.md etc. not updated either
        self.assertEqual(self.manifest_version(), "v1.0.0")

    def test_local_folders_protected_paths_and_local_groups_untouched(self):
        (self.repo / F / "prompts/local").mkdir()
        (self.repo / F / "prompts/local/mine.md").write_text("mine\n", encoding="utf-8")
        (self.repo / F / "prompts/b.md").write_text("pinned\n", encoding="utf-8")
        (self.repo / F / "extensions/domain").mkdir(parents=True)
        (self.repo / F / "extensions/domain/STACK.md").write_text("ours\n", encoding="utf-8")
        self.write_manifest("v1.0.0", protected_paths=[F + "prompts/b.md"])
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read(F + "prompts/local/mine.md"), "mine\n")
        self.assertEqual(self.read(F + "prompts/b.md"), "pinned\n")
        self.assertEqual(self.read(F + "extensions/domain/STACK.md"), "ours\n")
        self.assertEqual(self.read(F + "prompts/a.md"), "a2\n")

    def test_extended_group_keeps_local_additions(self):
        (self.repo / F / "templates/ours.md").write_text("ours\n", encoding="utf-8")
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.read(F + "templates/ours.md"), "ours\n")
        self.assertEqual(self.read(F + "templates/t.md"), "t2\n")

    def test_dry_run_writes_nothing(self):
        before = self.snapshot()
        code, out = self.sync("v2.0.0", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("write    " + F + "prompts/a.md", out)
        self.assertIn("delete   " + F + "prompts/gone.md", out)
        self.assertEqual(self.snapshot(), before)

    def test_symlinked_target_is_a_conflict(self):
        outside = Path(self._tmp.name) / "outside"
        outside.mkdir()
        (outside / "a.md").write_text("a1\n", encoding="utf-8")
        (self.repo / F / "prompts/a.md").unlink()
        (self.repo / F / "prompts/a.md").symlink_to(outside / "a.md")
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)
        self.assertEqual((outside / "a.md").read_text(encoding="utf-8"), "a1\n")

    def test_symlink_in_source_is_rejected(self):
        (self.source / F / "prompts/link.md").symlink_to("/etc/hosts")
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "link")
        git(self.source, "tag", "v3.0.0")
        before = self.snapshot()
        code, out = self.sync("v3.0.0")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)
        self.assertEqual(self.snapshot(), before)

    def test_planted_temp_symlink_is_not_written_through(self):
        # Security review finding 1 (CWE-59): extended group, planted sibling symlink.
        outside = Path(self._tmp.name) / "victim.txt"
        outside.write_text("victim\n", encoding="utf-8")
        outside.chmod(0o600)
        target = self.repo / F / "templates/t.md"
        for name in ("t.md.factory-sync.tmp", ".t.md.factory-sync"):
            (target.parent / name).symlink_to(outside)
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 0, out)
        self.assertEqual(outside.read_text(encoding="utf-8"), "victim\n")
        self.assertEqual(outside.stat().st_mode & 0o777, 0o600)
        self.assertFalse(target.is_symlink())
        self.assertEqual(self.read(F + "templates/t.md"), "t2\n")

    def test_symlinked_manifest_is_rejected(self):
        # Security review finding 2 (CWE-59).
        outside = Path(self._tmp.name) / "outside.json"
        manifest = self.repo / ".factory.json"
        manifest.rename(outside)
        manifest.symlink_to(outside)
        before = outside.read_bytes()
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)
        self.assertEqual(outside.read_bytes(), before)
        self.assertEqual(self.read(F + "prompts/a.md"), "a1\n")

    def test_symlinked_consumer_folder_is_a_conflict(self):
        # Security review finding 4: target under a symlinked folder.
        outside = Path(self._tmp.name) / "outside-prompts"
        prompts = self.repo / F / "prompts"
        shutil.move(str(prompts), str(outside))
        prompts.symlink_to(outside, target_is_directory=True)
        before = {p.name: p.read_bytes() for p in outside.iterdir()}
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)
        self.assertEqual({p.name: p.read_bytes() for p in outside.iterdir()}, before)

    def test_symlinked_source_folder_is_rejected(self):
        # Security review finding 4: directory symlink in the source release.
        (self.source / F / "prompts/sub").symlink_to("/etc", target_is_directory=True)
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "dir link")
        git(self.source, "tag", "v3.0.0")
        before = self.snapshot()
        code, out = self.sync("v3.0.0")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)
        self.assertEqual(self.snapshot(), before)

    def test_invalid_target_and_unknown_tag(self):
        for target in ("--upload-pack=touch x", "main", "../v1.0.0", "v2.0.0\n"):
            with self.subTest(target=target):
                code, out = self.sync(target)
                self.assertEqual(code, 1)
                self.assertIn("release tag", out)
        code, out = self.sync("v9.9.9")
        self.assertEqual(code, 1)
        self.assertIn("cannot fetch v9.9.9", out)
        self.assertNotIn("Traceback", out)

    def test_invalid_manifest_stops_before_fetch(self):
        self.write_manifest("latest")
        code, out = self.sync("v2.0.0")
        self.assertEqual(code, 1)
        self.assertIn("pinned release tag", out)


class ExampleWorkflowTest(unittest.TestCase):
    WORKFLOW = ROOT / ".agents/skills/software-factory/templates/workflows/factory-sync.example.yml"

    def test_minimal_permissions_and_no_interpolation_in_shell(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: write\n  pull-requests: write\n\n", text)
        self.assertEqual(text.count("permissions:"), 1)
        # Expressions may only feed environment variables, never shell text.
        env_line = re.compile(r"^\s+[A-Z_]+: \$\{\{ [a-z_.]+ \}\}$")
        for line in text.splitlines():
            if "${{" in line:
                self.assertRegex(line, env_line)

    def test_opens_pull_request_instead_of_pushing_base(self):
        text = self.WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('git switch -c "$branch"', text)
        self.assertIn('git push origin "$branch"', text)
        self.assertIn("gh pr create", text)
        self.assertIn("persist-credentials: false", text)
        self.assertNotIn("git push origin dev", text)
        self.assertNotIn("git push origin main", text)


if __name__ == "__main__":
    unittest.main()
