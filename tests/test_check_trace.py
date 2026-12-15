import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTORY = ROOT / ".agents/skills/software-factory"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "trace"
BUDGET_FILE = FACTORY / "proxy/templates/retry-budget.example.json"
TRACE_SCHEMA = FACTORY / "templates/execution-trace-schema.json"
EVAL_SCHEMA = FACTORY / "proxy/templates/model-eval-schema.json"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ct = _load("check_trace", FACTORY / "scripts/check_trace.py")
rb = _load("retry_budget", FACTORY / "proxy/retry_budget.py")
BUDGET = rb.load_budget(BUDGET_FILE)
SCHEMA = ct.load_schema()
COMPLETE = [json.loads(line) for line in (FIXTURES / "complete.jsonl").read_text().splitlines()]


def gaps(entries, budget=BUDGET):
    return ct.find_gaps("t", list(enumerate(entries, start=1)), budget)


def rules(entries, budget=BUDGET):
    return {f.rule for f in gaps(entries, budget)}


def schema_errors(entry):
    return SCHEMA.errors(entry)


class SchemaFileTests(unittest.TestCase):
    def test_schema_is_closed_and_shares_enums_with_eval_schema(self):
        trace = json.loads(TRACE_SCHEMA.read_text(encoding="utf-8"))
        evals = json.loads(EVAL_SCHEMA.read_text(encoding="utf-8"))
        self.assertIs(trace["additionalProperties"], False)
        self.assertIs(trace["properties"]["human_decision"]["additionalProperties"], False)
        self.assertEqual(trace["properties"]["task_type"]["enum"], evals["properties"]["task_type"]["enum"])
        self.assertEqual(trace["properties"]["tier"]["oneOf"], evals["properties"]["tier"]["oneOf"])
        self.assertEqual(trace["properties"]["stop_reason"]["enum"], evals["properties"]["stop_reason"]["enum"])
        self.assertEqual(tuple(trace["properties"]["stop_reason"]["enum"]), rb.STOP_REASONS)

    def test_states_match_checker_transitions(self):
        trace = json.loads(TRACE_SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(set(trace["properties"]["to_state"]["enum"]), set(ct.TRANSITIONS))


class FormatTests(unittest.TestCase):
    def test_complete_fixture_is_valid(self):
        self.assertEqual(ct.check_files([FIXTURES / "complete.jsonl"], BUDGET), [])

    def write(self, content: bytes) -> Path:
        handle = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
        handle.write(content)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_empty_blank_malformed_and_binary_lines_are_reported(self):
        self.assertEqual([f.message for f in ct.check_files([self.write(b"")])], ["trace is empty"])
        path = self.write(b'\n{not json\n[1, 2]\n\xff\xfe\n' + b'{"a": "' + b"x" * 20000 + b'"}\n')
        messages = [(f.line, f.message) for f in ct.check_files([path])]
        self.assertEqual(messages, [
            (1, "blank line"), (2, "not valid UTF-8 JSON"), (3, "entry must be a JSON object"),
            (4, "not valid UTF-8 JSON"), (5, f"line longer than {ct.MAX_LINE_BYTES} bytes"),
        ])

    def test_deeply_nested_json_is_reported_without_traceback(self):
        path = self.write(b"[" * 8000 + b"]" * 8000 + b"\n")
        # Depending on the Python version this is a RecursionError (caught) or a non-object entry.
        findings = ct.check_files([path])
        self.assertEqual([(f.line, f.rule) for f in findings], [(1, "format")])
        self.assertIn(findings[0].message, {"not valid UTF-8 JSON", "entry must be a JSON object"})

    def test_missing_file_is_reported_without_traceback(self):
        findings = ct.check_files([Path("does/not/exist.jsonl")])
        self.assertEqual([f.rule for f in findings], ["unreadable"])

    def test_wrong_types_and_enums(self):
        entry = dict(COMPLETE[4], tier=4, attempt=0, role="ROBOT", timestamp="2026-12-01T10:35:00")
        errors = schema_errors(entry)
        self.assertIn("tier: value not allowed", errors)
        self.assertIn("attempt: must be >= 1", errors)
        self.assertIn("role: value not allowed", errors)
        self.assertIn("timestamp: must be ISO 8601 with a UTC offset", errors)
        self.assertIn("entry: missing required field 'wp_id'", schema_errors({k: v for k, v in entry.items() if k != "wp_id"}))


class DataRuleTests(unittest.TestCase):
    """REQ-3: no secrets, code or personal data beyond a handle; values are never echoed."""

    def assert_rejected_silently(self, entry, secret, expected):
        path = Path(tempfile.mkdtemp()) / "t.jsonl"
        path.write_text(json.dumps(entry) + "\n", encoding="utf-8")
        self.addCleanup(path.unlink)
        out = io.StringIO()
        with redirect_stdout(out):
            code = ct.main([str(path)])
        self.assertEqual(code, 1)
        self.assertIn(expected, out.getvalue())
        self.assertNotIn(secret, out.getvalue())

    def test_denylisted_field(self):
        for field in ("code", "prompt", "output", "password", "api_key", "token", "email"):
            with self.subTest(field=field):
                self.assert_rejected_silently(dict(COMPLETE[0], **{field: "sk-live-0000"}), "sk-live-0000", f"forbidden field '{field}'")

    def test_unknown_field_name_is_not_echoed_unless_plain(self):
        self.assert_rejected_silently(dict(COMPLETE[0], notes="hello"), "hello", "unknown field 'notes'")
        self.assert_rejected_silently(dict(COMPLETE[0], **{"Bearer abc123": 1}), "abc123", "unknown field (name not shown)")

    def test_handle_with_at_and_email_in_value(self):
        entry = copy.deepcopy(COMPLETE[0])
        entry["human_decision"]["handle"] = "jane.doe@example.com"
        self.assert_rejected_silently(entry, "jane.doe", "contains an e-mail address")
        entry["human_decision"]["handle"] = "@jane"
        self.assert_rejected_silently(entry, "@jane", "handle: has an invalid format")
        entry = dict(COMPLETE[2], outputs=[{"id": "x", "version": "v1"}, {"id": "jane@corp.example", "version": "v1"}])
        self.assert_rejected_silently(entry, "jane@corp", "contains an e-mail address")

    def test_over_long_value(self):
        self.assert_rejected_silently(dict(COMPLETE[2], model="m" * 300), "m" * 300, "longer than 120 characters")


class GapRuleTests(unittest.TestCase):
    """REQ-2: each gap rule on its own, starting from the complete trace."""

    def test_complete_trace_has_no_gaps(self):
        self.assertEqual(gaps(COMPLETE), [])

    def without(self, index):
        return COMPLETE[:index] + COMPLETE[index + 1:]

    def test_ready_needs_scrum_master_and_human_acceptance(self):
        no_sm = copy.deepcopy(COMPLETE)
        no_sm[2]["role"] = "INTERVIEW"
        self.assertIn("READY reached without a SCRUM_MASTER entry in PLAN", [f.message for f in gaps(no_sm)])
        no_accept = copy.deepcopy(COMPLETE)
        no_accept[3]["human_decision"]["decision"] = "PROCEED"
        self.assertIn("READY reached without a human ACCEPT of the spec", [f.message for f in gaps(no_accept)])

    def test_review_needs_both_producers(self):
        self.assertIn("REVIEW reached without any TEST_ENGINEER entry", [f.message for f in gaps(self.without(5))])

    def test_rework_review_needs_a_new_producer_entry(self):
        messages = [f.message for f in gaps(self.without(9))]
        self.assertIn("REVIEW reached without a CODING or TEST_ENGINEER entry since CREATE", messages)

    def test_accepted_needs_qa_verified(self):
        trace = copy.deepcopy(COMPLETE)
        trace[11]["status"] = "QA_FAILED"
        self.assertIn("ACCEPTED reached without a QA_GATEKEEPER VERIFIED entry in REVIEW", [f.message for f in gaps(trace)])

    def test_accepted_needs_security_verified_only_when_security_relevant(self):
        trace = copy.deepcopy(COMPLETE)
        trace[12]["role"], trace[12]["status"] = "SCRUM_MASTER", None
        del trace[12]["status"]
        self.assertIn("missing-role", rules(trace))
        del trace[2]["security_relevant"]
        self.assertEqual(gaps(trace), [])

    def test_green_without_red(self):
        trace = copy.deepcopy(COMPLETE)
        del trace[5]["tdd_phase"]
        self.assertEqual(rules(trace), {"red-green"})

    def test_finalize_without_human_acceptance(self):
        trace = copy.deepcopy(COMPLETE)
        trace[14]["role"] = "SCRUM_MASTER"
        del trace[14]["human_decision"]
        self.assertEqual([f.message for f in gaps(trace)], ["FINALIZE reached without a human ACCEPT"])

    def test_human_decision_only_on_human_entries(self):
        trace = copy.deepcopy(COMPLETE)
        trace[0]["role"] = "INTERVIEW"
        self.assertEqual(rules(trace), {"human"})

    def test_attempt_beyond_max_attempts_and_budget(self):
        trace = copy.deepcopy(COMPLETE)
        trace[9]["attempt"] = 5
        self.assertEqual(len(gaps(trace)), 2)
        del trace[9]["max_attempts"]
        self.assertEqual([f.message for f in gaps(trace)], ["attempt 5 exceeds the CODE_GEN retry budget of 4"])
        self.assertEqual(gaps(trace, budget=None), [])

    def test_continuity_transition_order_and_start(self):
        broken = copy.deepcopy(COMPLETE)
        broken[7]["from_state"] = "READY"
        self.assertEqual(rules(broken), {"continuity", "transition"})
        late_start = COMPLETE[4:]
        self.assertIn("continuity", rules(late_start))
        earlier = copy.deepcopy(COMPLETE)
        earlier[6]["timestamp"] = "2026-12-01T08:00:00Z"
        self.assertEqual(rules(earlier), {"order"})

    def test_blocked_and_resume_are_allowed(self):
        trace = copy.deepcopy(COMPLETE[:9])
        trace.append(dict(COMPLETE[7], from_state="CREATE", to_state="BLOCKED", stop_reason="NO_PROGRESS",
                          timestamp="2026-12-01T12:10:00Z"))
        trace.append({"trace_version": 1, "timestamp": "2026-12-01T12:20:00Z", "task_id": "T-42", "wp_id": "WP-42",
                      "role": "HUMAN", "from_state": "BLOCKED", "to_state": "CREATE",
                      "human_decision": {"handle": "po-handle", "decision": "RESUME", "at": "2026-12-01T12:20:00Z"}})
        trace += COMPLETE[9:]
        self.assertEqual(gaps(trace), [])


class BrokenFixtureCliTests(unittest.TestCase):
    def test_broken_fixture_reports_every_planted_gap(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = ct.main(["--budget", str(BUDGET_FILE), str(FIXTURES / "broken.jsonl")])
        text = out.getvalue()
        self.assertEqual(code, 1)
        for expected in (":2: human: READY reached without a human ACCEPT",
                         ":4: budget: attempt 5 exceeds the CODE_GEN retry budget of 4",
                         ":5: missing-role: REVIEW reached without any TEST_ENGINEER entry",
                         ":6: red-green: GREEN recorded without an earlier RED",
                         ":6: missing-role: ACCEPTED reached without SECURITY_VERIFIED",
                         ":7: continuity:", ":7: transition: REVIEW -> FINALIZE",
                         ":7: human: FINALIZE reached without a human ACCEPT",
                         ":8: schema: human_decision.handle: contains an e-mail address",
                         ":9: schema: entry: forbidden field 'diff'"):
            self.assertIn(expected, text)
        self.assertNotIn("SECRET-DIFF-CONTENT", text)
        self.assertNotIn("someone@example.com", text)

    def test_complete_fixture_cli_exit_zero(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ct.main(["--budget", str(BUDGET_FILE), str(FIXTURES / "complete.jsonl")]), 0)

    def test_invalid_budget_exits_one(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{}")
        self.addCleanup(Path(handle.name).unlink)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ct.main(["--budget", handle.name, str(FIXTURES / "complete.jsonl")]), 1)
        self.assertIn("INVALID budget", out.getvalue())


if __name__ == "__main__":
    unittest.main()
