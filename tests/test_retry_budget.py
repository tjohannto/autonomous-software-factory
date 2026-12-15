import copy
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

PROXY = Path(__file__).resolve().parent.parent / ".agents/skills/software-factory/proxy"
TEMPLATES = PROXY / "templates"
BUDGET_FILE = TEMPLATES / "retry-budget.example.json"

_spec = importlib.util.spec_from_file_location("retry_budget", PROXY / "retry_budget.py")
rb = importlib.util.module_from_spec(_spec)
sys.modules["retry_budget"] = rb
_spec.loader.exec_module(rb)

BUDGET = rb.load_budget(BUDGET_FILE)


def fails(*pairs):
    return [rb.Attempt(tier, failure) for tier, failure in pairs]


class ShippedBudgetTests(unittest.TestCase):
    def test_shipped_budget_is_valid(self):
        self.assertEqual(rb.validate_budget(BUDGET), [])

    def test_every_logged_task_type_has_exactly_one_ladder(self):
        schema = json.loads((TEMPLATES / "model-eval-schema.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(BUDGET["task_types"]), sorted(schema["properties"]["task_type"]["enum"]))

    def test_tier_l_ladders_match_local_routing(self):
        text = (TEMPLATES / "routing-local.example.yaml").read_text(encoding="utf-8")
        routing = text.split("\nrouting:\n", 1)[1].split("\n\n", 1)[0]
        routed = dict(re.findall(r"^\s*(\w+):\s*\{\s*tier:\s*L,\s*escalate_to:\s*(\d)", routing, re.M))
        self.assertTrue(routed)
        for name, ladder in BUDGET["task_types"].items():
            starts_local = ladder[0]["tier"] == "L"
            self.assertEqual(starts_local, name in routed, name)
            if starts_local:
                self.assertEqual(ladder[1]["tier"], int(routed[name]), name)

    def test_eval_log_fields_are_optional_and_match_stop_reasons(self):
        schema = json.loads((TEMPLATES / "model-eval-schema.json").read_text(encoding="utf-8"))
        for name in ("attempt", "max_attempts", "escalated_from_tier", "stop_reason"):
            self.assertIn(name, schema["properties"])
            self.assertNotIn(name, schema["required"])
        self.assertEqual(tuple(schema["properties"]["stop_reason"]["enum"]), rb.STOP_REASONS)

    def test_code_tasks_allow_first_attempt_plus_three_rework_retries(self):
        for name in ("CODE_GEN", "BUGFIX"):
            self.assertEqual(BUDGET["task_types"][name],
                             [{"tier": 2, "attempts": 2}, {"tier": 1, "attempts": 2}])


class LadderRuleTests(unittest.TestCase):
    def with_ladder(self, name, ladder):
        budget = copy.deepcopy(BUDGET)
        budget["task_types"][name] = ladder
        return rb.validate_budget(budget)

    def test_downward_step_is_rejected(self):
        errors = self.with_ladder("CODE_GEN", [{"tier": 1, "attempts": 1}, {"tier": 2, "attempts": 1}])
        self.assertTrue(any("escalate upward" in e for e in errors))

    def test_same_tier_twice_is_rejected(self):
        errors = self.with_ladder("CODE_GEN", [{"tier": 2, "attempts": 1}, {"tier": 2, "attempts": 1}])
        self.assertTrue(any("escalate upward" in e for e in errors))

    def test_tier_l_not_first_or_more_than_once_is_rejected(self):
        for ladder in ([{"tier": 3, "attempts": 1}, {"tier": "L", "attempts": 1}],
                       [{"tier": "L", "attempts": 2}, {"tier": 3, "attempts": 1}]):
            self.assertTrue(any("Tier L" in e for e in self.with_ladder("PR_FORMAT", ladder)))

    def test_gate_task_is_rejected(self):
        errors = self.with_ladder("SECURITY_REVIEW", [{"tier": 1, "attempts": 1}])
        self.assertTrue(any("gate tasks" in e for e in errors))

    def test_unknown_tier_and_bad_attempts_are_rejected(self):
        self.assertTrue(any("unknown tier" in e for e in self.with_ladder("X", [{"tier": 4, "attempts": 1}])))
        self.assertTrue(any("attempts >= 1" in e for e in self.with_ladder("X", [{"tier": 2, "attempts": 0}])))
        self.assertTrue(any("non-empty" in e for e in self.with_ladder("X", [])))

    def test_global_settings_are_checked(self):
        budget = copy.deepcopy(BUDGET)
        budget["no_progress"]["same_failure_repeats"] = 1
        budget["inner_loop"]["max_iterations_per_attempt"] = 0
        budget["cost_cap_usd_per_work_package"] = -1
        budget["inner_loop"]["applies_to"] = ["NOPE"]
        self.assertEqual(len(rb.validate_budget(budget)), 4)


class NextStepTests(unittest.TestCase):
    def test_first_attempt_starts_on_cheapest_tier(self):
        step = rb.next_step(BUDGET, "CODE_GEN", [])
        self.assertEqual((step.action, step.tier, step.attempt, step.max_attempts), ("RUN", 2, 1, 4))

    def test_stays_on_tier_until_its_attempts_are_used(self):
        step = rb.next_step(BUDGET, "CODE_GEN", fails((2, "TEST_FAILURE:AC-1")))
        self.assertEqual((step.tier, step.attempt), (2, 2))

    def test_escalates_after_tier_attempts(self):
        step = rb.next_step(BUDGET, "CODE_GEN", fails((2, "TEST_FAILURE:AC-1"), (2, "TEST_FAILURE:AC-2")))
        self.assertEqual((step.action, step.tier, step.attempt), ("RUN", 1, 3))

    def test_repeated_failure_escalates_early(self):
        budget = copy.deepcopy(BUDGET)
        budget["task_types"]["CODE_GEN"] = [{"tier": 2, "attempts": 3}, {"tier": 1, "attempts": 2}]
        step = rb.next_step(budget, "CODE_GEN", fails((2, "TEST_FAILURE:AC-1"), (2, "TEST_FAILURE:AC-1")))
        self.assertEqual((step.tier, step.attempt), (1, 3))

    def test_repeated_failure_on_last_step_is_no_progress(self):
        budget = copy.deepcopy(BUDGET)
        budget["task_types"]["CODE_GEN"] = [{"tier": 1, "attempts": 3}]
        step = rb.next_step(budget, "CODE_GEN", fails((1, "CODE_DUPLICATION"), (1, "CODE_DUPLICATION")))
        self.assertEqual((step.action, step.stop_reason), ("BLOCKED", "NO_PROGRESS"))

    def test_budget_exhausted(self):
        history = fails((2, "A"), (2, "B"), (1, "C"), (1, "D"))
        step = rb.next_step(BUDGET, "CODE_GEN", history)
        self.assertEqual((step.action, step.stop_reason, step.attempt), ("BLOCKED", "BUDGET_EXHAUSTED", 5))

    def test_cost_cap(self):
        budget = copy.deepcopy(BUDGET)
        budget["cost_cap_usd_per_work_package"] = 0.5
        self.assertEqual(rb.next_step(budget, "CODE_GEN", [], cost_usd=0.4).action, "RUN")
        self.assertEqual(rb.next_step(budget, "CODE_GEN", [], cost_usd=0.5).stop_reason, "COST_CAP")

    def test_stop_condition_blocks_immediately(self):
        step = rb.next_step(BUDGET, "CODE_GEN", [], stop_condition=True)
        self.assertEqual((step.action, step.stop_reason), ("BLOCKED", "STOP_CONDITION"))

    def test_tier_l_then_cloud_and_disabled_local(self):
        self.assertEqual(rb.next_step(BUDGET, "COMMIT_MESSAGE", []).tier, "L")
        self.assertEqual(rb.next_step(BUDGET, "COMMIT_MESSAGE", fails(("L", "SCHEMA"))).tier, 3)
        step = rb.next_step(BUDGET, "COMMIT_MESSAGE", [], local_enabled=False)
        self.assertEqual((step.tier, step.max_attempts), (3, 2))

    def test_unknown_task_type(self):
        with self.assertRaises(rb.BudgetError):
            rb.next_step(BUDGET, "NOPE", [])


class CliTests(unittest.TestCase):
    def run_cli(self, path):
        out = io.StringIO()
        with redirect_stdout(out):
            code = rb.main(["--check", str(path)])
        return code, out.getvalue()

    def test_shipped_budget_passes(self):
        code, out = self.run_cli(BUDGET_FILE)
        self.assertEqual(code, 0)
        self.assertIn("CODE_GEN=4", out)

    def test_malformed_file_fails_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "budget.json"
            path.write_text("{ not json", encoding="utf-8")
            code, out = self.run_cli(path)
        self.assertEqual(code, 1)
        self.assertIn("INVALID", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
