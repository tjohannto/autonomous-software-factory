#!/usr/bin/env python3
"""Validate execution traces of work packages and report gaps in the handoff chain.

A trace is a JSON Lines file, one entry per handoff, gate verdict or human
decision (schema: templates/execution-trace-schema.json; spec:
specs/09-execution-trace.md). The checker validates every entry against the
schema and then reports gaps: a state reached without the roles it requires,
GREEN without an earlier RED, FINALIZE without a human ACCEPT, attempts beyond
the retry budget, and broken state continuity.

It checks recorded evidence only; it never stands in for a role having run or
for a human approval. Field values are never echoed, so a trace that wrongly
contains secrets or personal data does not leak them into CI logs.

Usage: check_trace.py [--budget BUDGET_JSON] TRACE [TRACE ...]
Exit code: 0 if every trace is valid and complete, 1 otherwise (2 for usage errors).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FACTORY = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA = FACTORY / "templates" / "execution-trace-schema.json"
MAX_LINE_BYTES = 16 * 1024
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}")
SAFE_KEY_RE = re.compile(r"^[a-z_]{1,40}$")

# Allowed state changes (docs/agent-collaboration-contract.md section 5). Staying in a
# state and moving to BLOCKED are always allowed; BLOCKED resumes into an active phase.
TRANSITIONS = {
    "INTAKE": {"PLAN"},
    "PLAN": {"READY", "INTAKE"},
    "READY": {"CREATE", "PLAN"},
    "CREATE": {"REVIEW", "PLAN"},
    "REVIEW": {"CREATE", "ACCEPTED", "PLAN"},
    "ACCEPTED": {"FINALIZE"},
    "FINALIZE": {"PLAN", "CREATE"},
    "BLOCKED": {"INTAKE", "PLAN", "READY", "CREATE", "REVIEW", "ACCEPTED"},
}
START_STATES = {"INTAKE", "PLAN"}
# A state is entered from this phase; the gap rules look at entries since that phase began.
PHASE_BEFORE = {"READY": "PLAN", "REVIEW": "CREATE", "ACCEPTED": "REVIEW", "FINALIZE": "ACCEPTED"}
PRODUCERS = {"CODING", "TEST_ENGINEER"}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int  # 0 = whole file
    rule: str
    message: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: {self.rule}: {self.message}"


class Schema:
    """The subset of JSON Schema the trace schema uses, evaluated without dependencies."""

    def __init__(self, schema: dict):
        self.root = schema
        self.forbidden = {f.lower() for f in schema.get("x-forbidden-fields", [])}
        self.max_len = schema.get("x-max-string-length", 120)

    def errors(self, value: object) -> list[str]:
        return self._check(value, self.root, "entry")

    def _resolve(self, node: dict) -> dict:
        ref = node.get("$ref")
        if not ref:
            return node
        target = self.root
        for part in ref.removeprefix("#/").split("/"):
            target = target[part]
        return target

    def _check(self, value: object, node: dict, where: str) -> list[str]:
        node = self._resolve(node)
        if "oneOf" in node:
            if sum(not self._check(value, option, where) for option in node["oneOf"]) != 1:
                return [f"{where}: value not allowed"]
            return []
        kind = node.get("type")
        if kind and not _is_type(value, kind):
            return [f"{where}: must be of type {kind}"]
        if "enum" in node and value not in node["enum"]:
            return [f"{where}: value not allowed"]
        if isinstance(value, str):
            return self._string_errors(value, node, where)
        if isinstance(value, int) and not isinstance(value, bool):
            if "minimum" in node and value < node["minimum"]:
                return [f"{where}: must be >= {node['minimum']}"]
        if isinstance(value, list):
            if len(value) > node.get("maxItems", len(value)):
                return [f"{where}: too many items"]
            return [e for i, item in enumerate(value) for e in self._check(item, node.get("items", {}), f"{where}[{i}]")]
        if isinstance(value, dict):
            return self._object_errors(value, node, where)
        return []

    def _string_errors(self, value: str, node: dict, where: str) -> list[str]:
        if len(value) > self.max_len:
            return [f"{where}: longer than {self.max_len} characters"]
        if EMAIL_RE.search(value):
            return [f"{where}: contains an e-mail address (personal data is not allowed)"]
        if "pattern" in node and not re.fullmatch(node["pattern"], value):
            return [f"{where}: has an invalid format"]
        if node.get("format") == "date-time" and parse_time(value) is None:
            return [f"{where}: must be ISO 8601 with a UTC offset"]
        return []

    def _object_errors(self, value: dict, node: dict, where: str) -> list[str]:
        errors: list[str] = []
        properties = node.get("properties", {})
        for key in value:
            if str(key).lower() in self.forbidden:
                errors.append(f"{where}: forbidden field '{key}' (no code, prompts, output, secrets or personal data)")
            elif key not in properties and node.get("additionalProperties") is False:
                label = f"'{key}'" if SAFE_KEY_RE.fullmatch(str(key)) else "(name not shown)"
                errors.append(f"{where}: unknown field {label}")
        for key in node.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required field '{key}'")
        for key, sub in properties.items():
            if key in value:
                errors.extend(self._check(value[key], sub, key if where == "entry" else f"{where}.{key}"))
        return errors


JSON_TYPES = {"string": str, "boolean": bool, "array": list, "object": dict}


def _is_type(value: object, kind: str) -> bool:
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, JSON_TYPES[kind])


def parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def load_schema(path: Path = DEFAULT_SCHEMA) -> Schema:
    return Schema(json.loads(Path(path).read_text(encoding="utf-8")))


def read_trace(path: Path, schema: Schema) -> tuple[list[tuple[int, dict]], list[Finding]]:
    """Return the schema-valid entries (with line numbers) and all format findings of one file."""
    name = str(path)
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        return [], [Finding(name, 0, "unreadable", exc.strerror or "cannot read file")]
    entries: list[tuple[int, dict]] = []
    findings: list[Finding] = []
    for number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            findings.append(Finding(name, number, "format", "blank line"))
            continue
        if len(line) > MAX_LINE_BYTES:
            findings.append(Finding(name, number, "format", f"line longer than {MAX_LINE_BYTES} bytes"))
            continue
        try:
            entry = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            findings.append(Finding(name, number, "format", "not valid UTF-8 JSON"))
            continue
        if not isinstance(entry, dict):
            findings.append(Finding(name, number, "format", "entry must be a JSON object"))
            continue
        errors = schema.errors(entry)
        findings.extend(Finding(name, number, "schema", e) for e in errors)
        if not errors:
            entries.append((number, entry))
    if not raw.strip():
        findings.append(Finding(name, 0, "format", "trace is empty"))
    return entries, findings


def find_gaps(path: str, entries: list[tuple[int, dict]], budget: dict | None = None) -> list[Finding]:
    """Report gaps in the handoff chain of one work package's schema-valid entries."""
    gaps: list[Finding] = []
    state: str | None = None
    previous_time: datetime | None = None
    phase_start = {s: 0 for s in TRANSITIONS}  # index of the entry that entered each state
    red_seen: set[str] = set()
    producers_seen: set[str] = set()
    security_relevant = any(e.get("security_relevant") is True for _, e in entries)

    def gap(line: int, rule: str, message: str) -> None:
        gaps.append(Finding(path, line, rule, message))

    for index, (line, entry) in enumerate(entries):
        source, target, role = entry["from_state"], entry["to_state"], entry["role"]
        when = parse_time(entry["timestamp"])
        if previous_time and when < previous_time:
            gap(line, "order", "timestamp is earlier than the previous entry")
        previous_time = when

        if state is None and source not in START_STATES:
            gap(line, "continuity", f"trace must start in {' or '.join(sorted(START_STATES))}, not {source}")
        elif state is not None and source != state:
            gap(line, "continuity", f"from_state {source} does not continue the current state {state}")
        if target != source and target != "BLOCKED" and target not in TRANSITIONS[source]:
            gap(line, "transition", f"{source} -> {target} is not an allowed transition")

        if (role == "HUMAN") != ("human_decision" in entry):
            gap(line, "human", "human_decision is required on, and only allowed on, role HUMAN entries")
        if role in PRODUCERS:
            producers_seen.add(role)

        if entry.get("tdd_phase") == "RED":
            red_seen.add(entry["task_id"])
        elif entry.get("tdd_phase") == "GREEN" and entry["task_id"] not in red_seen:
            gap(line, "red-green", "GREEN recorded without an earlier RED for this task_id")

        _attempt_gaps(entry, budget, lambda rule, msg: gap(line, rule, msg))

        if target != source:
            if target in PHASE_BEFORE:
                window = [e for _, e in entries[phase_start[PHASE_BEFORE[target]]:index + 1]]
                for rule, message in _entry_gaps(target, window, producers_seen, security_relevant):
                    gap(line, rule, message)
            phase_start[target] = index
        state = target
    return gaps


def _entry_gaps(target: str, window: list[dict], producers_seen: set[str], security_relevant: bool):
    roles = {e["role"] for e in window}
    accepted = any(e.get("human_decision", {}).get("decision") == "ACCEPT" for e in window)
    statuses = {(e["role"], e.get("status")) for e in window}
    if target == "READY":
        if "SCRUM_MASTER" not in roles:
            yield "missing-role", "READY reached without a SCRUM_MASTER entry in PLAN"
        if not accepted:
            yield "human", "READY reached without a human ACCEPT of the spec"
    elif target == "REVIEW":
        for role in sorted(PRODUCERS - producers_seen):
            yield "missing-role", f"REVIEW reached without any {role} entry"
        if not roles & PRODUCERS:
            yield "missing-role", "REVIEW reached without a CODING or TEST_ENGINEER entry since CREATE"
    elif target == "ACCEPTED":
        if ("QA_GATEKEEPER", "VERIFIED") not in statuses:
            yield "missing-role", "ACCEPTED reached without a QA_GATEKEEPER VERIFIED entry in REVIEW"
        if security_relevant and ("SECURITY_GATEKEEPER", "SECURITY_VERIFIED") not in statuses:
            yield "missing-role", "ACCEPTED reached without SECURITY_VERIFIED for a security-relevant work package"
    elif target == "FINALIZE" and not accepted:
        yield "human", "FINALIZE reached without a human ACCEPT"


def _attempt_gaps(entry: dict, budget: dict | None, report) -> None:
    attempt = entry.get("attempt")
    if attempt is None:
        return
    if "max_attempts" in entry and attempt > entry["max_attempts"]:
        report("budget", f"attempt {attempt} exceeds max_attempts {entry['max_attempts']}")
    if budget and entry.get("task_type") in budget["task_types"]:
        total = sum(step["attempts"] for step in budget["task_types"][entry["task_type"]])
        if attempt > total:
            report("budget", f"attempt {attempt} exceeds the {entry['task_type']} retry budget of {total}")


def check_files(paths: list[Path], budget: dict | None = None, schema: Schema | None = None) -> list[Finding]:
    schema = schema or load_schema()
    findings: list[Finding] = []
    for path in paths:
        entries, format_findings = read_trace(path, schema)
        findings.extend(sorted(format_findings + find_gaps(str(path), entries, budget), key=lambda f: f.line))
    return findings


def _load_budget(path: Path) -> dict:
    spec = importlib.util.spec_from_file_location("retry_budget", FACTORY / "proxy" / "retry_budget.py")
    module = sys.modules.get("retry_budget")
    if module is None:
        module = importlib.util.module_from_spec(spec)
        sys.modules["retry_budget"] = module  # dataclasses resolve annotations via sys.modules
        spec.loader.exec_module(module)
    try:
        return module.load_budget(path)
    except module.BudgetError as exc:
        raise ValueError(str(exc)) from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate work package execution traces.")
    parser.add_argument("traces", nargs="+", type=Path, help="trace files (JSON Lines)")
    parser.add_argument("--budget", type=Path, help="retry budget JSON to bound attempts per task type")
    args = parser.parse_args(argv)
    budget = None
    if args.budget:
        try:
            budget = _load_budget(args.budget)
        except ValueError as exc:
            print(f"INVALID budget: {exc}")
            return 1
    findings = check_files(args.traces, budget)
    for finding in findings:
        print(finding)
    bad = {f.path for f in findings}
    for path in args.traces:
        if str(path) not in bad:
            print(f"OK   {path}")
    print(f"{len(args.traces) - len(bad)}/{len(args.traces)} trace(s) valid")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
