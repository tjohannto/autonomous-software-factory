import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTORY = ROOT / ".agents/skills/software-factory"
SCRIPT = FACTORY / "scripts/check_pr_evidence.py"

_spec = importlib.util.spec_from_file_location("check_pr_evidence", SCRIPT)
cpe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cpe)

GOOD_BODY = """\
## 🎯 Spec Reference
* **Spec File:** `specs/05-demo.md`

## 🧪 Red-Green TDD & QA Certification
* **RED evidence:** `python3 -m unittest discover -s tests` against skeleton @ abc123 -> FAILED (errors=4, NotImplementedError)
* **GREEN evidence:** `python3 -m unittest discover -s tests` @ def456 -> Ran 12 tests, OK

## 🔒 Security & Hermetic Runtime
* **New dependencies:** None — stdlib only

## 🛡️ Security Review (Security Gatekeeper)
* **Gate verdict:** PASS — Security Gatekeeper status: SECURITY_VERIFIED — report: `security_review.md`
"""


def spec_text(security_relevant):
    return f"# Spec: Demo\n\n## 7. Security Considerations\n* **Security-relevant:** {security_relevant}\n"


class CheckPrEvidenceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "specs").mkdir()
        (self.root / "specs/05-demo.md").write_text(spec_text("No — pure formatting change"), encoding="utf-8")
        (self.root / "README.md").write_text("readme", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_check(self, body, changed=("src/app/main.py",)):
        return cpe.check(body, list(changed) if changed is not None else None, self.root)

    def assertFailsWith(self, body, fragment, changed=("src/app/main.py",)):
        result = self.run_check(body, changed)
        self.assertFalse(result.skipped)
        self.assertTrue(any(fragment in e for e in result.errors), result.errors)

    # --- pass and skip -------------------------------------------------
    def test_complete_evidence_passes(self):
        result = self.run_check(GOOD_BODY)
        self.assertFalse(result.skipped)
        self.assertEqual(result.errors, [])

    def test_docs_only_pr_is_skipped(self):
        result = self.run_check("", changed=["README.md", "docs/guide.md"])
        self.assertTrue(result.skipped)
        self.assertEqual(result.errors, [])

    def test_spec_reference_alone_makes_pr_checked(self):
        body = "* **Spec File:** `specs/05-demo.md`\n"
        result = self.run_check(body, changed=["docs/guide.md"])
        self.assertFalse(result.skipped)
        self.assertTrue(result.errors)

    def test_manifest_change_makes_pr_checked(self):
        result = self.run_check("", changed=["package.json"])
        self.assertFalse(result.skipped)

    def test_custom_code_prefix(self):
        result = cpe.check("", ["app/main.py"], self.root, code_prefixes=("app/",))
        self.assertFalse(result.skipped)

    # --- spec -------------------------------------------------------------
    def test_missing_spec_reference_fails(self):
        self.assertFailsWith(GOOD_BODY.replace("* **Spec File:** `specs/05-demo.md`\n", ""), "Spec File")

    def test_placeholder_spec_fails(self):
        self.assertFailsWith(GOOD_BODY.replace("specs/05-demo.md", "specs/[story-name].md"), "Spec File")

    def test_nonexistent_spec_fails(self):
        self.assertFailsWith(GOOD_BODY.replace("specs/05-demo.md", "specs/99-missing.md"), "does not exist")

    def test_spec_path_traversal_rejected(self):
        self.assertFailsWith(GOOD_BODY.replace("specs/05-demo.md", "specs/../README.md"), "Spec File")

    # --- RED / GREEN ------------------------------------------------------
    def test_missing_red_fails(self):
        body = "\n".join(l for l in GOOD_BODY.splitlines() if "RED evidence" not in l)
        self.assertFailsWith(body, "RED evidence")

    def test_placeholder_red_fails(self):
        body = GOOD_BODY.replace(
            "`python3 -m unittest discover -s tests` against skeleton @ abc123 -> FAILED (errors=4, NotImplementedError)",
            "[command, commit, failing result against the skeleton]")
        self.assertFailsWith(body, "RED evidence")

    def test_red_without_failure_fails(self):
        body = GOOD_BODY.replace("FAILED (errors=4, NotImplementedError)", "Ran 12 tests, OK")
        self.assertFailsWith(body, "RED evidence")

    def test_missing_green_fails(self):
        body = "\n".join(l for l in GOOD_BODY.splitlines() if "GREEN evidence" not in l)
        self.assertFailsWith(body, "GREEN evidence")

    def test_placeholder_green_fails(self):
        body = GOOD_BODY.replace("`python3 -m unittest discover -s tests` @ def456 -> Ran 12 tests, OK", "TBD")
        self.assertFailsWith(body, "GREEN evidence")

    # --- security verdict -------------------------------------------------
    def test_missing_verdict_fails(self):
        body = "\n".join(l for l in GOOD_BODY.splitlines() if "Gate verdict" not in l)
        self.assertFailsWith(body, "Gate verdict")

    def test_invalid_verdict_fails(self):
        self.assertFailsWith(GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** LGTM"), "Gate verdict")

    def test_template_verdict_placeholder_fails(self):
        body = GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** [PASS / BLOCKED / NOT CHECKED (reason)]")
        self.assertFailsWith(body, "Gate verdict")

    def test_blocked_verdict_fails(self):
        self.assertFailsWith(GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** BLOCKED"), "BLOCKED")

    def test_not_checked_with_reason_passes_for_non_security_spec(self):
        body = GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** NOT CHECKED (not security-relevant)")
        self.assertEqual(self.run_check(body).errors, [])

    def test_not_checked_without_reason_fails(self):
        body = GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** NOT CHECKED ()")
        self.assertFailsWith(body, "Gate verdict")

    def test_not_checked_on_security_relevant_spec_fails(self):
        (self.root / "specs/05-demo.md").write_text(spec_text("Yes — untrusted input"), encoding="utf-8")
        body = GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** NOT CHECKED (no reviewer)")
        self.assertFailsWith(body, "Security-relevant")

    # --- dependencies -----------------------------------------------------
    def test_manifest_change_without_declaration_fails(self):
        body = "\n".join(l for l in GOOD_BODY.splitlines() if "New dependencies" not in l)
        self.assertFailsWith(body, "New dependencies", changed=["src/a.py", "requirements-dev.txt"])

    def test_manifest_change_with_bare_none_fails(self):
        body = GOOD_BODY.replace("None — stdlib only", "None")
        self.assertFailsWith(body, "New dependencies", changed=["web/build.gradle.kts"])

    def test_manifest_change_with_declaration_passes(self):
        body = GOOD_BODY.replace("None — stdlib only", "requests==2.32.3 — HTTP client, approved in kick-off")
        self.assertEqual(self.run_check(body, changed=["pyproject.toml", "src/a.py"]).errors, [])

    def test_no_manifest_change_needs_no_declaration(self):
        body = "\n".join(l for l in GOOD_BODY.splitlines() if "New dependencies" not in l)
        self.assertEqual(self.run_check(body).errors, [])

    # --- template & CLI -----------------------------------------------------
    def test_unfilled_factory_template_fails(self):
        template = (FACTORY / "templates/pr-template.md").read_text(encoding="utf-8")
        result = self.run_check(template)
        for marker in ("Spec File", "RED evidence", "GREEN evidence", "Gate verdict"):
            self.assertTrue(any(marker in e for e in result.errors), (marker, result.errors))

    def test_main_exit_codes_and_no_body_echo(self):
        body_file = self.root / "body.md"
        changed_file = self.root / "changed.txt"
        changed_file.write_text("src/a.py\n", encoding="utf-8")
        body_file.write_text(GOOD_BODY, encoding="utf-8")
        args = ["--body", str(body_file), "--changed-files", str(changed_file), "--repo-root", str(self.root)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cpe.main(args), 0)
        body_file.write_text(GOOD_BODY.replace("**Gate verdict:** PASS", "**Gate verdict:** ::stop-commands::x"),
                             encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cpe.main(args), 1)
        self.assertNotIn("::stop-commands::", out.getvalue())


if __name__ == "__main__":
    unittest.main()
