import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents" / "skills" / "software-factory" / "scripts" / "validate_spec.py"

_spec = importlib.util.spec_from_file_location("validate_spec", SCRIPT)
validate_spec = importlib.util.module_from_spec(_spec)
sys.modules["validate_spec"] = validate_spec
_spec.loader.exec_module(validate_spec)

TEMPLATE = validate_spec.load_template(validate_spec.DEFAULT_TEMPLATE)

VALID_SPEC = """# Spec: Example Feature

## 1. Goal
Solve a concrete problem.

## 2. Scope & Story Slicing (User Story Level)
* **In Scope:** One thing.
* **Out of Scope:** Everything else.

## 3. Existing Code & Code Reuse (Reuse First)
* **Modules to inspect / reuse:**
  * `src/example.py`
* **Refactoring existing components:**
  * No

## 4. Requirements
* **REQ-1:** Do the thing.

## 5. Acceptance Criteria (How do we know it is done?)
* **For REQ-1:**
  - [ ] The thing is done.

## 6. Verification (QA Check)
* **Command:** `python3 -m unittest discover -s tests -v`
* **Expected Result:** All tests pass.

## 7. Security Considerations (see `security/SECURE_CODING.md`)
* **Security-relevant:** No — internal refactoring without new inputs.
* **Data handled:** none
* **Applicable policy (filled by Scrum Master, IDs only):** Policy guidance: NOT CHECKED (not security-relevant)
"""

SECURITY_LINE = "* **Security-relevant:** No — internal refactoring without new inputs."


def errors_for(text, name="03-example.md"):
    return validate_spec.validate_text(name, text, TEMPLATE)


def checks(text, name="03-example.md"):
    return [e.check for e in errors_for(text, name)]


class TemplateDerivationTests(unittest.TestCase):
    def test_sections_come_from_template(self):
        self.assertEqual([s.number for s in TEMPLATE.sections], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(TEMPLATE.acceptance_number, 5)
        self.assertEqual(TEMPLATE.security_number, 7)
        self.assertIn("[Feature / Story Name]", TEMPLATE.placeholders)
        self.assertNotIn("[ ]", TEMPLATE.placeholders)

    def test_bracket_text_in_inline_code_is_not_a_placeholder(self):
        info = validate_spec.parse_template(
            "# Spec: [Name]\n## 1. Goal\nA left-over `[...]` placeholder blocks planning.\n"
        )
        self.assertIn("[Name]", info.placeholders)
        self.assertNotIn("[...]", info.placeholders)

    def test_unfilled_template_is_invalid(self):
        text = validate_spec.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        found = set(checks(text))
        self.assertIn("placeholder", found)
        self.assertIn("security-relevant", found)


class ValidSpecTests(unittest.TestCase):
    def test_valid_spec_passes(self):
        self.assertEqual(errors_for(VALID_SPEC), [])

    def test_minor_wording_and_language_hints_tolerated(self):
        text = VALID_SPEC.replace("## 1. Goal", "## 1. Ziel (Goal)").replace(
            "## 4. Requirements", "## 4. Requirement"
        ).replace("## 6. Verification (QA Check)", "## 6. Verify")
        self.assertEqual(errors_for(text), [])

    def test_headings_inside_code_fence_are_ignored(self):
        text = VALID_SPEC + "\n```\n## 8. Example\n* **Security-relevant:** Maybe\n```\n"
        self.assertEqual(errors_for(text), [])

    def test_repository_spec_03_is_valid(self):
        result = validate_spec.validate_file(ROOT / "specs" / "03-spec-validator.md", TEMPLATE)
        self.assertEqual(result.errors, [])


class FailureTypeTests(unittest.TestCase):
    def test_bad_file_names(self):
        for name in ("3-example.md", "03_example.md", "03-Example.md", "03-example.txt", "spec.md"):
            with self.subTest(name=name):
                self.assertEqual(checks(VALID_SPEC, name), ["file-name"])

    def test_missing_title(self):
        self.assertEqual(checks(VALID_SPEC.replace("# Spec: Example Feature", "# Example")), ["title"])

    def test_missing_section(self):
        text = VALID_SPEC.replace("## 6. Verification (QA Check)", "### Verification")
        errs = errors_for(text)
        self.assertEqual([e.check for e in errs], ["section"])
        self.assertIn("missing section '## 6.", errs[0].message)

    def test_mismatched_section_title(self):
        errs = errors_for(VALID_SPEC.replace("## 4. Requirements", "## 4. Notes"))
        self.assertEqual([e.check for e in errs], ["section"])
        self.assertIn("does not match template", errs[0].message)

    def test_duplicate_section(self):
        self.assertIn("section", checks(VALID_SPEC + "\n## 2. Scope again\n"))

    def test_acceptance_criteria_without_checklist(self):
        text = VALID_SPEC.replace("  - [ ] The thing is done.", "  The thing is done.")
        self.assertEqual(checks(text), ["acceptance-criteria"])

    def test_checked_checklist_item_counts(self):
        self.assertEqual(errors_for(VALID_SPEC.replace("- [ ] The", "- [x] The")), [])

    def test_unreplaced_placeholder(self):
        text = VALID_SPEC.replace("* **REQ-1:** Do the thing.", "* **REQ-1:** [Business requirement]")
        errs = errors_for(text)
        self.assertEqual([e.check for e in errs], ["placeholder"])
        self.assertIn("[Business requirement]", errs[0].message)

    def test_placeholder_title(self):
        text = VALID_SPEC.replace("# Spec: Example Feature", "# Spec: [Feature / Story Name]")
        self.assertEqual(checks(text), ["placeholder"])


class SecurityRelevantContractTests(unittest.TestCase):
    def with_line(self, line):
        return VALID_SPEC.replace(SECURITY_LINE, line)

    def test_valid_variants(self):
        for line in (
            "* **Security-relevant:** Yes — untrusted input from uploaded files",
            "* **Security-relevant:** No — documentation only",
            "* **Security-relevant:** Yes - new dependency",
            "- **Security-relevant:** No - pure refactoring",
            "* **Security-relevant:** No—no new inputs",
        ):
            with self.subTest(line=line):
                self.assertEqual(errors_for(self.with_line(line)), [])

    def test_invalid_variants(self):
        for line in (
            "* **Security-relevant:** Yes",
            "* **Security-relevant:** No —",
            "* **Security-relevant:** No —   ",
            "* **Security-relevant:** Yes - ",
            "* **Security-relevant:** No-reason without spaced hyphen",
            "* **Security-relevant:** Maybe — unclear",
            "* **Security-relevant:** yes — lowercase",
            "* **Security-relevant:**",
            "* **Security-relevant:** [Yes / No — which trigger? e.g. untrusted input, auth, personal data, new dependency]",
            "* **Security-relevant:** Yes — [trigger]",
        ):
            with self.subTest(line=line):
                self.assertIn("security-relevant", checks(self.with_line(line)))

    def test_missing_line(self):
        self.assertEqual(checks(self.with_line("* **Data classification:** none")), ["security-relevant"])

    def test_duplicate_line(self):
        text = self.with_line(SECURITY_LINE + "\n* **Security-relevant:** Yes — auth")
        errs = errors_for(text)
        self.assertEqual([e.check for e in errs], ["security-relevant"])
        self.assertIn("exactly one", errs[0].message)

    def test_line_outside_security_section_does_not_count(self):
        text = self.with_line("* **Data classification:** none").replace(
            "* **REQ-1:** Do the thing.", "* **REQ-1:** Do the thing.\n" + SECURITY_LINE
        )
        self.assertEqual(checks(text), ["security-relevant"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
        )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.valid = self.dir / "03-example.md"
        self.valid.write_text(VALID_SPEC, encoding="utf-8")
        self.invalid = self.dir / "bad.md"
        self.invalid.write_text(VALID_SPEC.replace(SECURITY_LINE, ""), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_exit_zero(self):
        proc = self.run_cli(str(self.valid))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OK", proc.stdout)

    def test_invalid_exit_one_names_file_and_check(self):
        proc = self.run_cli(str(self.valid), str(self.invalid))
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"FAIL {self.invalid}", proc.stdout)
        self.assertIn("[file-name]", proc.stdout)
        self.assertIn("[security-relevant]", proc.stdout)

    def test_json_output(self):
        proc = self.run_cli("--json", str(self.valid), str(self.invalid))
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        self.assertFalse(data["valid"])
        self.assertEqual([f["valid"] for f in data["files"]], [True, False])
        self.assertEqual(
            {e["check"] for e in data["files"][1]["errors"]}, {"file-name", "security-relevant"}
        )

    def test_unreadable_files_reported_without_traceback(self):
        binary = self.dir / "04-binary.md"
        binary.write_bytes(b"\xff\xfe\x00not utf-8")
        proc = self.run_cli(str(binary), str(self.dir / "05-missing.md"))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("not valid UTF-8", proc.stdout)
        self.assertIn("cannot read file", proc.stdout)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
