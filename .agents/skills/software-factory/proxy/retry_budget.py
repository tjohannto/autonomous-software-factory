#!/usr/bin/env python3
"""Retry budget: validate the budget file and decide the next step of a work package.

Reference logic for adapters and tests; the factory itself stays prompt-based.
The budget file (templates/retry-budget.example.json) gives every task type an
escalation ladder of tiers and attempts. Given the failed attempts so far, the
next step is either another run on a tier or BLOCKED with a stop reason.

Usage: python3 retry_budget.py --check templates/retry-budget.example.json
Exit codes: 0 = valid, 1 = invalid or unreadable, 2 = usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

# Escalation order: a ladder may only move to a higher rank (more capable, more expensive).
TIER_RANK = {"L": 0, 3: 1, 2: 2, 1: 3}
GATE_TASKS = {"QA_GATEKEEPER_VERDICT", "SECRET_SCAN", "DUPLICATE_CHECK",
              "RED_GREEN_CERTIFICATION", "SECURITY_REVIEW"}
STOP_REASONS = ("BUDGET_EXHAUSTED", "NO_PROGRESS", "COST_CAP", "STOP_CONDITION")


class BudgetError(ValueError):
    """The budget file is missing, unreadable or violates the ladder rules."""


@dataclass(frozen=True)
class Attempt:
    tier: int | str
    failure: str  # signature: failure category plus failed criteria, e.g. "TEST_FAILURE:AC-2"


@dataclass(frozen=True)
class Step:
    action: str  # "RUN" or "BLOCKED"
    attempt: int
    max_attempts: int
    tier: int | str | None = None
    stop_reason: str | None = None


def validate_budget(budget: object) -> list[str]:
    """Return every rule violation of a parsed budget file (empty list = valid)."""
    if not isinstance(budget, dict):
        return ["budget must be a JSON object"]
    errors: list[str] = []
    if budget.get("version") != 1:
        errors.append("version must be 1")
    repeats = budget.get("no_progress", {}).get("same_failure_repeats")
    if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 2:
        errors.append("no_progress.same_failure_repeats must be an integer >= 2")
    inner = budget.get("inner_loop", {})
    iterations = inner.get("max_iterations_per_attempt")
    if not isinstance(iterations, int) or isinstance(iterations, bool) or iterations < 1:
        errors.append("inner_loop.max_iterations_per_attempt must be an integer >= 1")
    cap = budget.get("cost_cap_usd_per_work_package")
    if cap is not None and (not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap <= 0):
        errors.append("cost_cap_usd_per_work_package must be null or a positive number")

    tasks = budget.get("task_types")
    if not isinstance(tasks, dict) or not tasks:
        return errors + ["task_types must be a non-empty object"]
    for name in inner.get("applies_to", []):
        if name not in tasks:
            errors.append(f"inner_loop.applies_to names unknown task type {name}")
    for name, ladder in tasks.items():
        errors.extend(_ladder_errors(name, ladder))
    return errors


def _ladder_errors(name: str, ladder: object) -> list[str]:
    if name in GATE_TASKS:
        return [f"{name}: gate tasks judge and never retry; they must not have a ladder"]
    if not isinstance(ladder, list) or not ladder:
        return [f"{name}: ladder must be a non-empty list"]
    errors: list[str] = []
    previous_rank = -1
    for index, step in enumerate(ladder):
        tier = step.get("tier") if isinstance(step, dict) else None
        attempts = step.get("attempts") if isinstance(step, dict) else None
        if tier not in TIER_RANK or isinstance(tier, bool):
            errors.append(f"{name}: step {index + 1} has unknown tier {tier!r}")
            continue
        if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 1:
            errors.append(f"{name}: step {index + 1} needs attempts >= 1")
        if tier == "L" and (index != 0 or attempts != 1):
            errors.append(f"{name}: Tier L may only be the first step, with exactly 1 attempt")
        if TIER_RANK[tier] <= previous_rank:
            errors.append(f"{name}: step {index + 1} does not escalate upward (L -> 3 -> 2 -> 1)")
        previous_rank = TIER_RANK[tier]
    return errors


def load_budget(path: Path) -> dict:
    try:
        budget = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BudgetError(f"cannot read budget file {path}: {exc}") from None
    errors = validate_budget(budget)
    if errors:
        raise BudgetError("; ".join(errors))
    return budget


def ladder_for(budget: dict, task_type: str, *, local_enabled: bool = True) -> list[dict]:
    ladder = budget["task_types"].get(task_type)
    if ladder is None:
        raise BudgetError(f"no retry budget for task type {task_type}")
    # Tier L switched off or unreachable: route as without Tier L; its step costs no budget.
    return [s for s in ladder if local_enabled or s["tier"] != "L"]


def next_step(budget: dict, task_type: str, failures: list[Attempt], *, local_enabled: bool = True,
              cost_usd: float = 0.0, stop_condition: bool = False) -> Step:
    """Decide the next step of one work package from its failed attempts so far."""
    ladder = ladder_for(budget, task_type, local_enabled=local_enabled)
    max_attempts = sum(s["attempts"] for s in ladder)
    attempt = len(failures) + 1
    if stop_condition:
        return Step("BLOCKED", attempt, max_attempts, stop_reason="STOP_CONDITION")
    cap = budget.get("cost_cap_usd_per_work_package")
    if cap is not None and cost_usd >= cap:
        return Step("BLOCKED", attempt, max_attempts, stop_reason="COST_CAP")

    repeats = budget["no_progress"]["same_failure_repeats"]
    index, on_step = 0, []
    for failure in failures:
        on_step.append(failure.failure)
        stuck = len(on_step) >= repeats and len(set(on_step[-repeats:])) == 1
        if len(on_step) >= ladder[index]["attempts"] or stuck:
            if index == len(ladder) - 1:
                exhausted = len(on_step) >= ladder[index]["attempts"]
                reason = "BUDGET_EXHAUSTED" if exhausted else "NO_PROGRESS"
                return Step("BLOCKED", attempt, max_attempts, stop_reason=reason)
            index, on_step = index + 1, []
    return Step("RUN", attempt, max_attempts, tier=ladder[index]["tier"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a factory retry budget file.")
    parser.add_argument("--check", required=True, type=Path, help="budget JSON file")
    args = parser.parse_args(argv)
    try:
        budget = load_budget(args.check)
    except BudgetError as exc:
        print(f"INVALID {args.check}: {exc}")
        return 1
    total = {name: sum(s["attempts"] for s in ladder) for name, ladder in budget["task_types"].items()}
    print(f"OK {args.check}: {len(total)} task types, attempts " +
          ", ".join(f"{name}={n}" for name, n in total.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
