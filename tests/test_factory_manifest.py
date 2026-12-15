import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTORY = ROOT / ".agents/skills/software-factory"
EXAMPLE = FACTORY / "templates/factory-manifest.example.json"

_spec = importlib.util.spec_from_file_location("factory_manifest", FACTORY / "scripts/factory_manifest.py")
fm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fm)


def manifest(**overrides):
    data = {
        "source": "https://github.com/example-org/autonomous-software-factory.git",
        "version": "v1.2.3",
        "assets": {"prompts": "managed", "templates": "extended", "stacks": "local"},
        "protected_paths": [".agents/skills/software-factory/prompts/coding-agent.md"],
    }
    data.update(overrides)
    return data


class ValidateManifestTest(unittest.TestCase):
    def assertRejected(self, data, fragment):
        errors = fm.validate_manifest(data)
        self.assertTrue(any(fragment in e for e in errors), errors)

    def test_valid_manifest(self):
        self.assertEqual(fm.validate_manifest(manifest()), [])

    def test_shipped_example_is_valid(self):
        self.assertEqual(fm.validate_manifest(json.loads(EXAMPLE.read_text(encoding="utf-8"))), [])

    def test_unknown_asset_group(self):
        self.assertRejected(manifest(assets={"specs": "managed"}), "unknown asset group 'specs'")

    def test_invalid_mode(self):
        self.assertRejected(manifest(assets={"prompts": "mirror"}), "invalid mode")

    def test_unpinned_versions(self):
        for version in ("^1.2.0", "1.2.0", "v1.2", "main", "latest", "v1.2.x", "--upload-pack=x", "v1.2.3\n", "", None):
            with self.subTest(version=version):
                self.assertRejected(manifest(version=version), "pinned release tag")

    def test_prerelease_version_is_pinned(self):
        self.assertEqual(fm.validate_manifest(manifest(version="v2.0.0-rc.1")), [])

    def test_source_must_be_https_without_credentials(self):
        for source in (
            "http://github.com/x/y.git",
            "git@github.com:x/y.git",
            "https://user:token@github.com/x/y.git",
            "ext::sh -c touch% /tmp/pwned",
            "https://github.com/x/../y.git",
            "--upload-pack=x",
            "https://github.com/x/y.git\n",
        ):
            with self.subTest(source=source):
                self.assertRejected(manifest(source=source), "source must be an https URL")

    def test_unsafe_protected_paths(self):
        for path in ("../outside.md", "/etc/passwd", "a/../../b", "a\\b", "", "./a"):
            with self.subTest(path=path):
                self.assertRejected(manifest(protected_paths=[path]), "protected path")

    def test_unknown_key_and_wrong_types(self):
        self.assertRejected(manifest(extra=1), "unknown key 'extra'")
        self.assertRejected(manifest(assets=["prompts"]), "assets must be an object")
        self.assertRejected(manifest(protected_paths="x"), "protected_paths must be a list")
        self.assertEqual(fm.validate_manifest([]), ["manifest must be a JSON object"])

    def test_unlisted_groups_default_to_local(self):
        modes = fm.group_modes(manifest(assets={"prompts": "managed"}))
        self.assertEqual(modes["prompts"], "managed")
        self.assertEqual(modes["lean-review"], "local")

    def test_local_and_protected_paths(self):
        self.assertTrue(fm.is_local_path(".agents/skills/software-factory/prompts/local/x.md"))
        self.assertFalse(fm.is_local_path(".agents/skills/software-factory/prompts/local.md"))
        self.assertTrue(fm.is_protected("a/b/c.md", ["a/b/"]))
        self.assertTrue(fm.is_protected("a/b/c.md", ["a/b/c.md"]))
        self.assertFalse(fm.is_protected("a/bc.md", ["a/b"]))


class AssetGroupsTest(unittest.TestCase):
    def test_groups_exist_in_factory_and_do_not_overlap(self):
        paths = [p for group in fm.ASSET_GROUPS.values() for p in group]
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).exists(), path)
                self.assertIsNone(fm.path_error(path))
        folders = [p for p in paths if p.endswith("/")]
        for folder in folders:
            for path in paths:
                if path != folder:
                    self.assertFalse(path.startswith(folder), f"{path} lies inside group folder {folder}")


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fm.main([str(a) for a in args])
        return code, out.getvalue()

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.json"
            bad = Path(tmp) / "bad.json"
            broken = Path(tmp) / "broken.json"
            good.write_text(json.dumps(manifest()), encoding="utf-8")
            bad.write_text(json.dumps(manifest(version="latest")), encoding="utf-8")
            broken.write_text("{", encoding="utf-8")
            self.assertEqual(self.run_cli(good)[0], 0)
            code, out = self.run_cli(good, bad, broken, Path(tmp) / "missing.json")
            self.assertEqual(code, 1)
            self.assertEqual(out.count("FAIL"), 3)
            self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
