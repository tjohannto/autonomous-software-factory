#!/usr/bin/env python3
"""Deterministic structural validator for factory specs (specs/NN-slug.md).

Required sections and placeholder texts are derived at runtime from
templates/spec-template.md. The validator checks structure only; it does not
judge content quality and never replaces Scrum Master, QA or human approval.

Usage: validate_spec.py [--json] [--template PATH] SPEC [SPEC ...]
Exit code: 0 if every spec is valid, 1 otherwise (2 for usage errors).

CI (.github/workflows/spec-validation.yml) runs it only on specs added or
changed in a pull request, so older specs written before the current template
(specs/01-*, specs/02-*) are not re-checked unless a PR touches them.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "spec-template.md"

FILE_NAME_RE = re.compile(r"^\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
SECTION_RE = re.compile(r"^##\s+(\d+)\.\s*(.*?)\s*$")
TITLE_RE = re.compile(r"^#\s+Spec:\s*(.*?)\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
CHECKLIST_RE = re.compile(r"^\s*[-*+]\s+\[[ xX]\]\s+\S")
BRACKET_RE = re.compile(r"\[([^\[\]\n]+)\](?!\()")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
SECURITY_LINE_RE = re.compile(r"^\s*[-*+]\s+\*\*Security-relevant:\*\*(.*)$")
SECURITY_VALUE_RE = re.compile(r"^(Yes|No)(?:\s*—\s*|\s+-\s+)(.*)$")
PLACEHOLDER_IN_VALUE_RE = re.compile(r"\[[^\]]*\]")

STOPWORDS = {"and", "the", "for", "how", "see", "with", "user", "level"}
CHECKBOX_CONTENT = {" ", "x", "X"}


@dataclass
class TemplateSection:
    number: int
    title: str
    keywords: list[str]


@dataclass
class TemplateInfo:
    sections: list[TemplateSection]
    placeholders: list[str]
    acceptance_number: int | None
    security_number: int | None


@dataclass
class Finding:
    check: str
    message: str
    line: int | None = None

    def as_dict(self) -> dict:
        return {"check": self.check, "message": self.message, "line": self.line}


@dataclass
class Result:
    path: str
    errors: list[Finding] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"[^\w]+", text.lower()) if w]


def _keywords(title: str) -> list[str]:
    main = re.sub(r"\(.*?\)", " ", title)
    return [w for w in _words(main) if len(w) >= 3 and w not in STOPWORDS]


def _word_matches(keyword: str, word: str) -> bool:
    if keyword == word:
        return True
    # Tolerate inflection ("Requirement"/"Requirements", "Verify"/"Verification").
    return len(keyword) >= 4 and len(word) >= 4 and keyword[:5] == word[:5]


def _iter_lines(text: str):
    """Yield (line_no, line) for lines outside fenced code blocks."""
    in_fence = False
    for no, line in enumerate(text.splitlines(), start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield no, line


def _split_sections(text: str) -> tuple[list[tuple[int, str, int]], dict[int, list[tuple[int, str]]]]:
    """Return headings [(number, title, line)] and body lines per section number."""
    headings: list[tuple[int, str, int]] = []
    bodies: dict[int, list[tuple[int, str]]] = {}
    current: int | None = None
    for no, line in _iter_lines(text):
        match = SECTION_RE.match(line)
        if match:
            current = int(match.group(1))
            headings.append((current, match.group(2), no))
            bodies.setdefault(current, [])
        elif line.startswith("#") and not line.startswith("###"):
            current = None
        elif current is not None:
            bodies[current].append((no, line))
    return headings, bodies


def parse_template(text: str) -> TemplateInfo:
    headings, bodies = _split_sections(text)
    sections = [TemplateSection(n, t, _keywords(t)) for n, t, _ in headings]
    placeholders: list[str] = []
    for _, line in _iter_lines(text):
        # Bracket text inside inline code is documentation about placeholders, not a placeholder.
        for match in BRACKET_RE.finditer(INLINE_CODE_RE.sub("", line)):
            content = match.group(1)
            if content not in CHECKBOX_CONTENT and f"[{content}]" not in placeholders:
                placeholders.append(f"[{content}]")
    acceptance = next((s.number for s in sections if "acceptance" in s.keywords), None)
    security = next(
        (n for n, body in bodies.items() if any(SECURITY_LINE_RE.match(l) for _, l in body)),
        None,
    )
    return TemplateInfo(sections, placeholders, acceptance, security)


def load_template(path: Path) -> TemplateInfo:
    info = parse_template(path.read_text(encoding="utf-8"))
    if not info.sections:
        raise ValueError(f"template {path} defines no numbered sections")
    return info


def check_security_line(body: list[tuple[int, str]], section_line: int) -> list[Finding]:
    matches = [(no, m.group(1)) for no, line in body if (m := SECURITY_LINE_RE.match(line))]
    if not matches:
        return [Finding("security-relevant", "missing '* **Security-relevant:** Yes|No — <reason>' line", section_line)]
    if len(matches) > 1:
        lines = ", ".join(str(no) for no, _ in matches)
        return [Finding("security-relevant", f"expected exactly one Security-relevant line, found {len(matches)} (lines {lines})", matches[0][0])]
    no, raw = matches[0]
    value = raw.strip()
    if PLACEHOLDER_IN_VALUE_RE.search(value):
        return [Finding("security-relevant", "Security-relevant still contains a template placeholder '[...]'", no)]
    match = SECURITY_VALUE_RE.match(value)
    if not match:
        return [Finding("security-relevant", "Security-relevant must be 'Yes — <trigger>' or 'No — <reason>' (em dash or ' - ')", no)]
    if not match.group(2).strip():
        return [Finding("security-relevant", f"Security-relevant '{match.group(1)}' needs a non-empty trigger/reason", no)]
    return []


def validate_text(name: str, text: str, template: TemplateInfo) -> list[Finding]:
    errors: list[Finding] = []

    if not FILE_NAME_RE.match(name):
        errors.append(Finding("file-name", f"file name '{name}' does not match 'NN-slug.md' (two digits, lowercase kebab-case slug)"))

    title = next(((no, m.group(1)) for no, line in _iter_lines(text) if (m := TITLE_RE.match(line))), None)
    if title is None:
        errors.append(Finding("title", "missing H1 title '# Spec: <name>'"))
    elif not title[1]:
        errors.append(Finding("title", "H1 title '# Spec:' has no name", title[0]))

    headings, bodies = _split_sections(text)
    found: dict[int, tuple[str, int]] = {}
    for number, heading, no in headings:
        if number in found:
            errors.append(Finding("section", f"duplicate section {number} (first at line {found[number][1]})", no))
        else:
            found[number] = (heading, no)

    for section in template.sections:
        if section.number not in found:
            errors.append(Finding("section", f"missing section '## {section.number}. {section.title}'"))
            continue
        heading, no = found[section.number]
        words = _words(heading)
        if section.keywords and not any(_word_matches(k, w) for k in section.keywords for w in words):
            expected = ", ".join(section.keywords)
            errors.append(Finding("section", f"section {section.number} title '{heading}' does not match template '{section.title}' (expected one of: {expected})", no))

    if template.acceptance_number is not None and template.acceptance_number in found:
        body = bodies.get(template.acceptance_number, [])
        if not any(CHECKLIST_RE.match(line) for _, line in body):
            errors.append(Finding("acceptance-criteria", "acceptance criteria section has no checklist item '- [ ] ...'", found[template.acceptance_number][1]))

    for no, line in _iter_lines(text):
        for placeholder in template.placeholders:
            if placeholder in line:
                errors.append(Finding("placeholder", f"unreplaced template placeholder {placeholder}", no))

    if template.security_number is not None and template.security_number in found:
        errors.extend(check_security_line(bodies.get(template.security_number, []), found[template.security_number][1]))

    return errors


def validate_file(path: Path, template: TemplateInfo) -> Result:
    result = Result(str(path))
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        result.errors.append(Finding("read", "file is not valid UTF-8"))
        return result
    except OSError as exc:
        result.errors.append(Finding("read", f"cannot read file: {exc.strerror or exc.__class__.__name__}"))
        return result
    result.errors.extend(validate_text(path.name, text, template))
    return result


def _print_text(results: list[Result]) -> None:
    for result in results:
        if result.valid:
            print(f"OK   {result.path}")
            continue
        print(f"FAIL {result.path}")
        for err in result.errors:
            where = f"line {err.line}: " if err.line else ""
            print(f"  - [{err.check}] {where}{err.message}")
    invalid = sum(not r.valid for r in results)
    print(f"{len(results) - invalid}/{len(results)} spec(s) valid")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate factory specs against the spec template structure.")
    parser.add_argument("specs", nargs="+", type=Path, help="spec file(s) to validate")
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE, help="spec template to derive rules from")
    args = parser.parse_args(argv)

    try:
        template = load_template(args.template)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: cannot load spec template: {exc}", file=sys.stderr)
        return 2

    results = [validate_file(path, template) for path in args.specs]
    if args.json:
        payload = {
            "valid": all(r.valid for r in results),
            "files": [{"path": r.path, "valid": r.valid, "errors": [e.as_dict() for e in r.errors]} for r in results],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        _print_text(results)
    return 0 if all(r.valid for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
