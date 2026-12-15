#!/usr/bin/env python3
"""Turn model-eval logs (and optional execution traces) into a retrospective report.

Reads logs/model-eval.jsonl (schema: proxy/templates/model-eval-schema.json) for a
time window and writes a Markdown report: per task type and tier the first-time
pass rate, average attempts, escalation rate, stop reasons and cost per solved
work package; with --trace-dir also the most frequent failure categories (from
execution traces, see templates/execution-trace-schema.json); with --budget
suggestions against the retry budget ladders. Spec: specs/10-weekly-retrospective.md.

Suggestions are for human review only: the script changes no file, routing or budget.
Only enum values and numbers reach the report; free-text fields (model_used,
task_id) are never printed, so log content cannot inject Markdown or mentions.

Usage: factory_retrospective.py --log FILE [--trace-dir DIR] [--budget FILE]
                                [--since YYYY-MM-DD] [--until YYYY-MM-DD | --days N] [--output FILE]
Exit codes: 0 = report written, 1 = log or budget unreadable, 2 = usage error.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

FACTORY = Path(__file__).resolve().parent.parent
EVAL_SCHEMA = FACTORY / "proxy" / "templates" / "model-eval-schema.json"
MAX_LINE_BYTES = 64 * 1024
MAX_DAYS = 3660

MIN_SAMPLE = 5             # work packages of a task type before any suggestion
ESCALATION_SHARE = 0.6     # share leaving the first ladder step -> start higher
BLOCKED_SHARE = 0.3        # share stopped by BUDGET_EXHAUSTED / NO_PROGRESS -> review
FINAL_STATUSES = ("VERIFIED", "QA_FAILED", "ESCALATED")


def _module(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve annotations via sys.modules
    spec.loader.exec_module(module)
    return module


retry_budget = _module("retry_budget", FACTORY / "proxy" / "retry_budget.py")
check_trace = _module("check_trace", FACTORY / "scripts" / "check_trace.py")

_eval_props = json.loads(EVAL_SCHEMA.read_text(encoding="utf-8"))["properties"]
TASK_TYPES = tuple(_eval_props["task_type"]["enum"])
TIERS = (1, 2, 3, "L")
STOP_REASONS = retry_budget.STOP_REASONS


@dataclass
class Call:
    task_id: str
    task_type: str
    tier: int | str
    time: datetime
    cost: float
    attempt: int | None
    escalated_from: int | str | None
    stop_reason: str | None
    first_time_pass: bool | None
    attempts_needed: int | None
    final_status: str | None


@dataclass
class WorkPackage:
    task_type: str
    calls: list[Call] = field(default_factory=list)

    @property
    def attempts(self) -> int:
        numbered = [c.attempt for c in self.calls if c.attempt]
        if numbered:
            return max(numbered)
        needed = [c.attempts_needed for c in self.calls if c.attempts_needed]
        return max(needed) if needed else len(self.calls)

    @property
    def solved(self) -> bool:
        return any(c.final_status == "VERIFIED" for c in self.calls)

    @property
    def first_time_pass(self) -> bool:
        flagged = [c.first_time_pass for c in self.calls if c.first_time_pass is not None]
        return flagged[-1] if flagged else self.solved and self.attempts == 1

    @property
    def escalated(self) -> bool:
        return any(c.escalated_from is not None for c in self.calls) or len({c.tier for c in self.calls}) > 1

    @property
    def stop_reason(self) -> str | None:
        reasons = [c.stop_reason for c in self.calls if c.stop_reason]
        return reasons[-1] if reasons else None

    @property
    def cost(self) -> float:
        return sum(c.cost for c in self.calls)

    @property
    def solved_tier(self) -> int | str | None:
        return next((c.tier for c in reversed(self.calls) if c.final_status == "VERIFIED"), None)


def _tier(value: object) -> int | str | None:
    if isinstance(value, bool):
        return None
    return value if value in TIERS else None


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else None


def _time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    parsed = check_trace.parse_time(value)
    return parsed.astimezone(timezone.utc) if parsed else None


def parse_call(entry: object) -> tuple[Call | None, str | None]:
    """Return a Call or the reason the line is skipped. Older entries without the retry fields are fine."""
    if not isinstance(entry, dict):
        return None, "not a JSON object"
    task_id = entry.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        return None, "missing task_id"
    if entry.get("task_type") not in TASK_TYPES:
        return None, "unknown task_type"
    tier = _tier(entry.get("tier"))
    if tier is None:
        return None, "invalid tier"
    when = _time(entry.get("timestamp"))
    if when is None:
        return None, "invalid timestamp"
    tokens = entry.get("tokens") if isinstance(entry.get("tokens"), dict) else {}
    cost = tokens.get("total_cost_usd")
    cost = float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else 0.0
    qa = entry.get("qa_result") if isinstance(entry.get("qa_result"), dict) else {}
    first = qa.get("first_time_pass")
    status = qa.get("final_status")
    stop = entry.get("stop_reason")
    return Call(
        task_id=task_id, task_type=entry["task_type"], tier=tier, time=when, cost=cost,
        attempt=_int(entry.get("attempt")), escalated_from=_tier(entry.get("escalated_from_tier")),
        stop_reason=stop if stop in STOP_REASONS else None,
        first_time_pass=first if isinstance(first, bool) else None,
        attempts_needed=_int(qa.get("attempts_needed")),
        final_status=status if status in FINAL_STATUSES else None,
    ), None


def read_log(path: Path, start: datetime, end: datetime) -> tuple[list[Call], Counter]:
    """Read the eval log; raises OSError if it cannot be read."""
    raw = Path(path).read_bytes()
    calls: list[Call] = []
    skipped: Counter = Counter()
    for line in raw.splitlines():
        if not line.strip():
            skipped["blank line"] += 1
            continue
        if len(line) > MAX_LINE_BYTES:
            skipped["line too long"] += 1
            continue
        try:
            entry = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            skipped["malformed JSON"] += 1
            continue
        call, reason = parse_call(entry)
        if reason:
            skipped[reason] += 1
        elif start <= call.time < end:
            calls.append(call)
        else:
            skipped["outside window"] += 1
    return calls, skipped


def read_failure_categories(trace_dir: Path, start: datetime, end: datetime) -> tuple[Counter, int, int]:
    """Count failure categories of schema-valid trace entries in the window."""
    schema = check_trace.load_schema()
    categories: Counter = Counter()
    files = sorted(Path(trace_dir).glob("*.jsonl"))
    invalid = 0
    for path in files:
        entries, findings = check_trace.read_trace(path, schema)
        invalid += len({f.line for f in findings if f.line})
        for _, entry in entries:
            when = _time(entry["timestamp"])
            if "failure_category" in entry and start <= when < end:
                categories[entry["failure_category"]] += 1
    return categories, len(files), invalid


def group(calls: list[Call]) -> dict[str, list[WorkPackage]]:
    packages: dict[tuple[str, str], WorkPackage] = {}
    for call in sorted(calls, key=lambda c: c.time):
        packages.setdefault((call.task_type, call.task_id), WorkPackage(call.task_type)).calls.append(call)
    by_type: dict[str, list[WorkPackage]] = defaultdict(list)
    for (task_type, _), package in sorted(packages.items()):
        by_type[task_type].append(package)
    return {t: by_type[t] for t in TASK_TYPES if t in by_type}


def suggestions(by_type: dict[str, list[WorkPackage]], budget: dict) -> list[str]:
    """Derive suggestions against the retry budget ladders; humans decide."""
    result: list[str] = []
    for task_type, packages in by_type.items():
        ladder = budget["task_types"].get(task_type)
        n = len(packages)
        if not ladder or n < MIN_SAMPLE:
            continue
        ref = f"`task_types.{task_type}`"
        total = sum(step["attempts"] for step in ladder)
        first = ladder[0]
        if len(ladder) > 1:
            left = sum(1 for p in packages if p.attempts > first["attempts"] or p.escalated)
            if left / n >= ESCALATION_SHARE:
                result.append(
                    f"{task_type}: {left}/{n} work packages ({left / n:.0%}) left the first ladder step "
                    f"(`task_types.{task_type}[0]`: tier {first['tier']}, {first['attempts']} attempts). "
                    f"Consider starting on tier {ladder[1]['tier']}.")
        blocked = sum(1 for p in packages if p.stop_reason in ("BUDGET_EXHAUSTED", "NO_PROGRESS"))
        if blocked / n >= BLOCKED_SHARE:
            result.append(
                f"{task_type}: {blocked}/{n} work packages ({blocked / n:.0%}) stopped with BUDGET_EXHAUSTED "
                f"or NO_PROGRESS. Review spec quality and handoffs before enlarging {ref} ({total} attempts).")
        used = max(p.attempts for p in packages)
        if not any(p.stop_reason == "BUDGET_EXHAUSTED" for p in packages) and used < total:
            before_last = total - ladder[-1]["attempts"]
            unused = f" The last step `task_types.{task_type}[{len(ladder) - 1}]` (tier {ladder[-1]['tier']}) was never reached." \
                if used <= before_last and len(ladder) > 1 else ""
            result.append(
                f"{task_type}: the budget was never exhausted; at most {used} of {total} attempts used. "
                f"{ref} could shrink to {used} attempt{'s' if used > 1 else ''}.{unused}")
    return result


def _pct(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "-"


def _usd(value: float | None) -> str:
    return f"{value:.2f}" if value is not None else "-"


def render(calls: list[Call], skipped: Counter, start: datetime, end: datetime, *,
           budget: dict | None = None, traces: tuple[Counter, int, int] | None = None,
           trace_note: str | None = None) -> str:
    by_type = group(calls)
    lines = [
        "# Factory retrospective", "",
        f"Window: {start:%Y-%m-%d} to {end:%Y-%m-%d} (UTC, end exclusive). "
        f"Log entries in window: {len(calls)}; skipped lines: {sum(v for k, v in skipped.items() if k != 'outside window')}; "
        f"outside window: {skipped.get('outside window', 0)}.", "",
        "> Suggestions are for human review only. This report changes nothing; tier routing and the retry budget stay a human decision.",
        "", "## Work packages per task type", "",
    ]
    if by_type:
        lines += ["| Task type | Work packages | First-time pass | Avg attempts | Escalation rate | Solved | Cost per solved WP (USD) |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for task_type, packages in by_type.items():
            n, solved = len(packages), [p for p in packages if p.solved]
            cost = sum(p.cost for p in packages) / len(solved) if solved else None
            lines.append(
                f"| {task_type} | {n} | {_pct(sum(p.first_time_pass for p in packages), n)} | "
                f"{sum(p.attempts for p in packages) / n:.1f} | {_pct(sum(p.escalated for p in packages), n)} | "
                f"{len(solved)} | {_usd(cost)} |")
        lines += ["", "Cost per solved work package counts the cost of all work packages of the task type, solved or not.",
                  "", "## Calls per task type and tier", "",
                  "| Task type | Tier | Calls | Work packages | Solved on this tier | Cost (USD) |",
                  "| --- | --- | ---: | ---: | ---: | ---: |"]
        for task_type, packages in by_type.items():
            for tier in TIERS:
                tier_calls = [c for p in packages for c in p.calls if c.tier == tier]
                if tier_calls:
                    touched = sum(1 for p in packages if any(c.tier == tier for c in p.calls))
                    solved_here = sum(1 for p in packages if p.solved_tier == tier)
                    lines.append(f"| {task_type} | {tier} | {len(tier_calls)} | {touched} | {solved_here} | "
                                 f"{_usd(sum(c.cost for c in tier_calls))} |")
        lines += ["", "## Stop reasons", ""]
        rows = [(t, Counter(p.stop_reason for p in ps if p.stop_reason)) for t, ps in by_type.items()]
        rows = [(t, c) for t, c in rows if c]
        if rows:
            lines += ["| Task type | " + " | ".join(STOP_REASONS) + " |", "| --- |" + " ---: |" * len(STOP_REASONS)]
            lines += [f"| {t} | " + " | ".join(str(c.get(r, 0)) for r in STOP_REASONS) + " |" for t, c in rows]
        else:
            lines.append("No work package was stopped by the retry budget.")
    else:
        lines.append("No log entries in this window.")

    lines += ["", "## Failure categories (execution traces)", ""]
    if traces is None:
        lines.append(trace_note or "No trace directory given; failure categories need execution traces (spec 09).")
    else:
        categories, files, invalid = traces
        lines.append(f"Trace files: {files}; invalid entries ignored: {invalid}.")
        if categories:
            lines += ["", "| Failure category | Count |", "| --- | ---: |"]
            lines += [f"| {name} | {count} |" for name, count in sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))]
        else:
            lines += ["", "No failed gates recorded in this window."]

    lines += ["", "## Suggestions", ""]
    if budget is None:
        lines.append("No retry budget given (`--budget`); no suggestions.")
    else:
        found = suggestions(by_type, budget)
        lines += [f"- Suggestion: {s}" for s in found] or [
            f"None (rules apply from {MIN_SAMPLE} work packages per task type)."]

    reasons = {k: v for k, v in skipped.items() if k != "outside window"}
    lines += ["", "## Skipped log lines", ""]
    if reasons:
        lines += ["| Reason | Lines |", "| --- | ---: |"] + [f"| {k} | {v} |" for k, v in sorted(reasons.items())]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def _date(value: str) -> datetime:
    try:
        return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a factory retrospective report from model-eval logs.")
    parser.add_argument("--log", required=True, type=Path, help="model-eval.jsonl")
    parser.add_argument("--trace-dir", type=Path, help="folder with execution traces (*.jsonl)")
    parser.add_argument("--budget", type=Path, help="retry budget JSON for suggestions")
    parser.add_argument("--since", type=_date, help="window start (inclusive), default: --days before --until")
    parser.add_argument("--until", type=_date, help="window end (exclusive), default: tomorrow (UTC)")
    parser.add_argument("--days", type=int, default=7, help="window length when --since is not given (default 7)")
    parser.add_argument("--output", type=Path, help="write the report here instead of stdout")
    args = parser.parse_args(argv)
    if not 1 <= args.days <= MAX_DAYS:
        parser.error(f"--days must be between 1 and {MAX_DAYS}")

    end = args.until or _date((datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat())
    start = args.since or end - timedelta(days=args.days)
    if start >= end:
        parser.error("--since must be before --until")

    budget = None
    if args.budget:
        try:
            budget = retry_budget.load_budget(args.budget)
        except retry_budget.BudgetError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    try:
        calls, skipped = read_log(args.log, start, end)
    except OSError as exc:
        print(f"ERROR: cannot read log {args.log}: {exc.strerror or exc}", file=sys.stderr)
        return 1

    traces, note = None, None
    if args.trace_dir:
        if args.trace_dir.is_dir():
            traces = read_failure_categories(args.trace_dir, start, end)
        else:
            note = "Trace directory not found; no failure categories."
    report = render(calls, skipped, start, end, budget=budget, traces=traces, trace_note=note)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
