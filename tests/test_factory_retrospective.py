import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTORY = ROOT / ".agents/skills/software-factory"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "retrospective"
BUDGET_FILE = FACTORY / "proxy/templates/retry-budget.example.json"
WORKFLOW = FACTORY / "templates/workflows/factory-retrospective.example.yml"

_spec = importlib.util.spec_from_file_location("factory_retrospective", FACTORY / "scripts/factory_retrospective.py")
fr = importlib.util.module_from_spec(_spec)
sys.modules["factory_retrospective"] = fr
_spec.loader.exec_module(fr)

BUDGET = fr.retry_budget.load_budget(BUDGET_FILE)
START = datetime(2026, 12, 1, tzinfo=timezone.utc)
END = datetime(2026, 12, 8, tzinfo=timezone.utc)


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = fr.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def entry(task_id, task_type="CODE_GEN", tier=2, day=2, cost=0.5, status="VERIFIED", **extra):
    base = {"timestamp": f"2026-12-0{day}T09:00:00Z", "task_id": task_id, "task_type": task_type, "tier": tier,
            "model_used": "m", "tokens": {"prompt_tokens": 1, "completion_tokens": 1, "total_cost_usd": cost},
            "qa_result": {"first_time_pass": status == "VERIFIED", "attempts_needed": 1, "final_status": status}}
    base.update(extra)
    return base


def report(entries, budget=BUDGET):
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log.jsonl"
        log.write_text("\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8")
        calls, skipped = fr.read_log(log, START, END)
    return fr.render(calls, skipped, START, END, budget=budget)


class GoldenReportTests(unittest.TestCase):
    def test_fixture_report_matches_golden_file(self):
        code, out, err = run("--log", FIXTURES / "model-eval.jsonl", "--trace-dir", FIXTURES / "trace",
                             "--budget", BUDGET_FILE, "--since", "2026-12-01", "--until", "2026-12-08")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, (FIXTURES / "expected-report.md").read_text(encoding="utf-8"))


class RobustInputTests(unittest.TestCase):
    """REQ-1: empty, malformed, non-object and old-format lines never crash the script."""

    def write(self, text: str) -> Path:
        path = Path(tempfile.mkdtemp()) / "log.jsonl"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(path.unlink)
        return path

    def test_empty_log(self):
        code, out, _ = run("--log", self.write(""), "--since", "2026-12-01", "--until", "2026-12-08")
        self.assertEqual(code, 0)
        self.assertIn("No log entries in this window.", out)

    def test_malformed_and_non_object_lines_are_counted(self):
        code, out, _ = run("--log", self.write('\n{bad\n"text"\n[]\n'), "--since", "2026-12-01", "--until", "2026-12-08")
        self.assertEqual(code, 0)
        self.assertIn("| malformed JSON | 1 |", out)
        self.assertIn("| not a JSON object | 2 |", out)
        self.assertIn("| blank line | 1 |", out)

    def test_old_format_entry_falls_back_to_attempts_needed(self):
        old = entry("B1", "BUGFIX")
        old["qa_result"].update(first_time_pass=False, attempts_needed=3)
        text = report([old], budget=None)
        self.assertIn("| BUGFIX | 1 | 0% | 3.0 | 0% | 1 | 0.50 |", text)

    def test_deeply_nested_json_is_skipped(self):
        code, out, _ = run("--log", self.write("[" * 8000 + "]" * 8000 + "\n"), "--since", "2026-12-01", "--until", "2026-12-08")
        self.assertEqual(code, 0)
        # Depending on the Python version: RecursionError (caught) or a parsed non-object.
        self.assertTrue("| malformed JSON | 1 |" in out or "| not a JSON object | 1 |" in out)

    def test_days_out_of_range_is_a_usage_error(self):
        for days in ("0", str(fr.MAX_DAYS + 1), "99999999"):
            with self.subTest(days=days), self.assertRaises(SystemExit) as raised:
                run("--log", FIXTURES / "model-eval.jsonl", "--days", days)
            self.assertEqual(raised.exception.code, 2)

    def test_missing_log_exits_one_without_traceback(self):
        code, out, err = run("--log", "does/not/exist.jsonl")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cannot read log", err)
        self.assertNotIn("Traceback", err)

    def test_invalid_budget_exits_one(self):
        code, _, err = run("--log", FIXTURES / "model-eval.jsonl", "--budget", self.write("{}"))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", err)

    def test_missing_trace_dir_is_noted(self):
        code, out, _ = run("--log", FIXTURES / "model-eval.jsonl", "--trace-dir", "does/not/exist",
                           "--since", "2026-12-01", "--until", "2026-12-08")
        self.assertEqual(code, 0)
        self.assertIn("Trace directory not found", out)

    def test_window_is_respected(self):
        code, out, _ = run("--log", FIXTURES / "model-eval.jsonl", "--since", "2026-12-05", "--until", "2026-12-06")
        self.assertEqual(code, 0)
        self.assertIn("| PR_FORMAT | 1 |", out)
        self.assertNotIn("| CODE_GEN |", out)


class NoInjectionTests(unittest.TestCase):
    """Free text and values outside the enums never reach the report (CWE-117)."""

    def test_fixture_report_contains_no_log_free_text(self):
        text = (FIXTURES / "expected-report.md").read_text(encoding="utf-8")
        for needle in ("evil", "@team", "@everyone", "<img", "<b>", "C1", "P1"):
            self.assertNotIn(needle, text)

    def test_invalid_stop_reason_is_ignored(self):
        text = report([entry("A", stop_reason="**bold** @org/team")], budget=None)
        self.assertNotIn("@org", text)
        self.assertIn("No work package was stopped", text)


class SuggestionTests(unittest.TestCase):
    """REQ-3: each rule fires on a crafted log, names the ladder entry, and stays silent below the sample."""

    def escalating(self, n):
        rows = []
        for i in range(n):
            rows.append(entry(f"E{i}", tier=2, status="QA_FAILED", attempt=1, max_attempts=4))
            rows.append(entry(f"E{i}", tier=1, status="VERIFIED", attempt=2, max_attempts=4, escalated_from_tier=2, day=3))
        return rows

    def test_start_higher_when_most_escalate(self):
        text = report(self.escalating(5))
        self.assertIn("left the first ladder step (`task_types.CODE_GEN[0]`: tier 2, 2 attempts). Consider starting on tier 1.", text)

    def test_silent_below_minimum_sample(self):
        text = report(self.escalating(fr.MIN_SAMPLE - 1))
        self.assertNotIn("- Suggestion:", text)
        self.assertIn(f"None (rules apply from {fr.MIN_SAMPLE} work packages per task type).", text)

    def test_review_when_often_blocked(self):
        rows = [entry(f"S{i}", status="VERIFIED", attempt=1) for i in range(3)]
        rows += [entry(f"X{i}", tier=1, status="ESCALATED", attempt=4, stop_reason="BUDGET_EXHAUSTED") for i in range(2)]
        text = report(rows)
        self.assertIn("CODE_GEN: 2/5 work packages (40%) stopped with BUDGET_EXHAUSTED or NO_PROGRESS.", text)
        self.assertIn("`task_types.CODE_GEN` (4 attempts)", text)
        self.assertNotIn("could shrink", text)

    def test_shrink_when_budget_never_used_up(self):
        rows = [entry(f"T{i}", "TEST_SDET", attempt=1) for i in range(4)]
        rows.append(entry("T9", "TEST_SDET", attempt=2))
        text = report(rows)
        self.assertIn("TEST_SDET: the budget was never exhausted; at most 2 of 4 attempts used. "
                      "`task_types.TEST_SDET` could shrink to 2 attempts. "
                      "The last step `task_types.TEST_SDET[1]` (tier 1) was never reached.", text)

    def test_no_budget_no_suggestions(self):
        self.assertIn("No retry budget given", report(self.escalating(5), budget=None))


class WorkflowTemplateTests(unittest.TestCase):
    """REQ-4: weekly and on demand, least privilege, one report issue."""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_triggers(self):
        self.assertRegex(self.text, r"\n  schedule:\n    - cron: ")
        self.assertIn("\n  workflow_dispatch:\n", self.text)
        self.assertNotIn("pull_request", self.text)

    def test_least_privilege(self):
        self.assertIn("permissions:\n  contents: read\n  issues: write\n\n", self.text)
        self.assertEqual(self.text.count("permissions:"), 1)
        self.assertIn("persist-credentials: false", self.text)
        env_line = re.compile(r"^\s+[A-Z_]+: \$\{\{ [a-z_.]+ \}\}$")
        for line in self.text.splitlines():
            if "${{" in line:
                self.assertRegex(line, env_line)

    def test_actions_are_pinned_to_commit_shas(self):
        uses = re.findall(r"uses: (\S+)", self.text)
        self.assertTrue(uses)
        for ref in uses:
            self.assertRegex(ref, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")

    def test_updates_single_labelled_issue(self):
        self.assertIn('gh issue list --label "$REPORT_LABEL" --state open --limit 1', self.text)
        self.assertIn('gh issue edit "$number" --body-file', self.text)
        self.assertEqual(self.text.count("gh issue create"), 1)
        self.assertNotIn("git push", self.text)


if __name__ == "__main__":
    unittest.main()
