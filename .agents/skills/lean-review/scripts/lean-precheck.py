#!/usr/bin/env python3
"""Deterministic bloat signals for a git diff. Standard library only, Python 3.9+.

Prints a Markdown report. Advisory: exits 0 unless --strict is given and a signal fires.
Usage: python3 scripts/lean-precheck.py [--base origin/main] [--head HEAD]
"""
import argparse
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

DEFAULTS = {
    "helper_dirs": "**/utils/**, **/util/**, **/helpers/**, **/shared/**, **/common/**",
    "ignore": "*.lock, package-lock.json, yarn.lock, pnpm-lock.yaml, **/dist/**, **/build/**, "
              "**/target/**, *.min.*, *.snap, **/__snapshots__/**, **/fixtures/**, "
              "*.png, *.jpg, *.jpeg, *.gif, *.svg, *.ico, *.pdf",
    "docs_allowed": "",
    "max_add_del_ratio": "10",
    "min_added_for_ratio": "200",
    "max_test_prod_ratio": "1.5",
    "max_comment_share": "0.25",
}
CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".java", ".kt", ".scala", ".cs", ".py",
            ".go", ".rb", ".php", ".c", ".h", ".cpp", ".hpp", ".cc", ".swift", ".rs"}
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|[._-](test|spec)\.\w+$|Tests?\.(java|cs|kt|scala)$"
                     r"|(^|/)test_\w+\.py$", re.I)
DOC_EXT = {".md", ".mdx", ".rst", ".adoc"}
COMMENT_RE = re.compile(r"^\s*(//|/\*|\*|\"\"\"|'''|#(?!(?:include|define|if|ifdef|ifndef|endif|else|pragma|region|endregion|import)\b))")
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "function", "constructor", "else",
            "new", "super", "this", "foreach", "using", "lock", "synchronized", "elif", "with"}
DEF_RES = [
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)"),
    re.compile(r"^\s*(?:export\s+)?(?:const|let)\s+(\w+)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::[^=]+)?=>"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:public\s+|private\s+|internal\s+|abstract\s+|final\s+|static\s+|sealed\s+|partial\s+|data\s+)*"
               r"(?:class|interface|enum|record|struct|object|trait|type)\s+(\w+)"),
    re.compile(r"^\s*(?:async\s+)?def\s+(\w+)"),
    re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|override|virtual|abstract|async|synchronized)\s+)+"
               r"[\w<>\[\],.?]+(?:\s+[\w<>\[\],.?]+)*?\s+(\w+)\s*\([^;=]*$"),
    re.compile(r"^\s*(?:(?:public|private|protected|static|async|override)\s+)*([a-z_]\w*)\s*\([^)]*\)\s*(?::\s*[^={;]+)?\{\s*$"),
]


def git(*args):
    # errors="replace": legacy sources may not be UTF-8 (e.g. ISO-8859-1)
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def load_profile(path):
    cfg = dict(DEFAULTS)
    p = Path(path)
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*[-*]\s*(\w+):\s*(.*)$", line)
            if m and m.group(1) in cfg:
                cfg[m.group(1)] = m.group(2).strip()
    return cfg


def globs(value):
    return [g.strip() for g in value.split(",") if g.strip()]


def matches(path, patterns):
    name = path.rsplit("/", 1)[-1]
    for pat in patterns:
        if fnmatch.fnmatch("/" + path, pat) or fnmatch.fnmatch(path, pat):
            return True
        if "/" not in pat and fnmatch.fnmatch(name, pat):
            return True
    return False


def symbol(line):
    for rx in DEF_RES:
        m = rx.match(line)
        if m and m.group(1) not in KEYWORDS:
            return m.group(1)
    return None


def symbols(lines):
    """Definitions in lines, skipping overrides: framework callbacks are not new helpers."""
    names, prev = [], ""
    for line in lines:
        name = symbol(line)
        if name and not prev.startswith("@Override"):
            names.append(name)
        if line.strip():
            prev = line.strip()
    return names


def tokens(name):
    parts = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace("_", " ").lower().split()
    return {p for p in parts if len(p) > 2}


def parse_diff(base, head):
    """Return {path: {"added": [lines], "deleted": int, "new": bool}}."""
    files, cur, in_hunk = {}, None, False
    out = git("diff", "--no-color", "--no-ext-diff", "-U0", "-M", f"{base}...{head}")
    for line in out.splitlines():
        if line.startswith("diff --git "):
            cur, in_hunk = {"added": [], "deleted": 0, "new": False}, False
            m = re.match(r"diff --git a/.+ b/(.+)$", line)
            files[m.group(1) if m else line] = cur
        elif cur is None:
            continue
        elif line.startswith("@@"):
            in_hunk = True
        elif not in_hunk:
            cur["new"] = cur["new"] or line.startswith("new file mode")
        elif line.startswith("+"):
            cur["added"].append(line[1:])
        elif line.startswith("-"):
            cur["deleted"] += 1
    return files


def classify(path, cfg):
    if matches(path, globs(cfg["ignore"])):
        return "ignored"
    ext = Path(path).suffix.lower()
    if ext in DOC_EXT:
        return "docs"
    if TEST_RE.search(path):
        return "test"
    return "prod" if ext in CODE_EXT else "other"


def inventory(cfg, changed, limit):
    """Symbols in helper files, nearest to the changed files first (shared path depth)."""
    changed_dirs = [p.split("/")[:-1] for p in changed]

    def nearness(path):
        parts = path.split("/")[:-1]
        best = 0
        for d in changed_dirs:
            n = 0
            while n < min(len(d), len(parts)) and d[n] == parts[n]:
                n += 1
            best = max(best, n)
        return -best

    candidates = [p for p in git("ls-files").splitlines()
                  if p not in changed and Path(p).suffix.lower() in CODE_EXT and not TEST_RE.search(p)
                  and matches(p, globs(cfg["helper_dirs"])) and not matches(p, globs(cfg["ignore"]))]
    found = {}
    for path in sorted(candidates, key=lambda p: (nearness(p), p)):
        try:
            text = Path(path).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        names = sorted(set(symbols(text.splitlines())))
        if names:
            found[path] = names
        if sum(len(v) for v in found.values()) >= limit:
            break
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", help="base ref (default: origin/HEAD, else main)")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--profile", default=".github/lean-profile.md")
    ap.add_argument("--max-inventory", type=int, default=150, help="max helper symbols listed")
    ap.add_argument("--strict", action="store_true", help="exit 1 if a signal fires")
    a = ap.parse_args()

    base = a.base
    if not base:
        try:
            base = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()
        except subprocess.CalledProcessError:
            base = "main"
    cfg = load_profile(a.profile)
    files = parse_diff(base, a.head)

    stats = {k: [0, 0, 0] for k in ("prod", "test", "docs", "other", "ignored")}
    new_docs, new_symbols, comment_lines, code_lines, examples = [], [], 0, 0, 0
    for path, f in files.items():
        kind = classify(path, cfg)
        s = stats[kind]
        s[0] += 1
        s[1] += len(f["added"])
        s[2] += f["deleted"]
        if kind == "docs" and f["new"] and not matches(path, globs(cfg["docs_allowed"])):
            new_docs.append(path)
        if kind == "prod":
            for line in f["added"]:
                if not line.strip():
                    continue
                code_lines += 1
                if COMMENT_RE.match(line):
                    comment_lines += 1
                    if "@example" in line:
                        examples += 1
            new_symbols += [(name, path) for name in symbols(f["added"])]

    inv = inventory(cfg, set(files), a.max_inventory)
    inv_names = {n: p for p, names in inv.items() for n in names}
    exact, similar = [], []
    for name, path in new_symbols:
        ext = Path(path).suffix
        candidates = {n: p for n, p in inv_names.items() if Path(p).suffix == ext}
        if name in candidates:
            exact.append(f"`{name}` ({path}) ↔ `{candidates[name]}`")
            continue
        t = tokens(name)
        for other, opath in candidates.items():
            o = tokens(other)
            if t and o and len(t & o) / len(t | o) >= 0.6:
                similar.append(f"`{name}` ({path}) ~ `{other}` ({opath})")
                break

    prod_add = stats["prod"][1]
    test_add = stats["test"][1]
    total_add = sum(stats[k][1] for k in ("prod", "test", "docs", "other"))
    total_del = sum(stats[k][2] for k in ("prod", "test", "docs", "other"))
    ratio = total_add / max(total_del, 1)
    test_ratio = test_add / max(prod_add, 1)
    share = comment_lines / max(code_lines, 1)

    signals = []
    if total_add >= float(cfg["min_added_for_ratio"]) and ratio > float(cfg["max_add_del_ratio"]):
        signals.append(f"Much added, little deleted: +{total_add}/−{total_del} (ratio {ratio:.1f}). Was existing code extended instead of replaced?")
    if prod_add >= 30 and test_ratio > float(cfg["max_test_prod_ratio"]):
        signals.append(f"High test share: {test_add} test lines for {prod_add} production lines ({test_ratio:.1f}). Duplicated cases?")
    if code_lines >= 30 and share > float(cfg["max_comment_share"]):
        signals.append(f"Comment share in new code: {share:.0%} ({comment_lines}/{code_lines}). Narrating comments?")
    if examples:
        signals.append(f"{examples}× `@example` in new production code.")
    if new_docs:
        signals.append(f"{len(new_docs)} new doc file(s): {', '.join(new_docs)}. Were they part of the task?")
    if exact:
        signals.append(f"{len(exact)} new symbol(s) share a name with existing helpers.")

    out = [f"### Lean Precheck `{base}...{a.head}`", "",
           "| Kind | Files | + | − |", "|---|---|---|---|"]
    labels = {"prod": "Production code", "test": "Tests", "docs": "Docs", "other": "Other", "ignored": "Ignored"}
    for k, label in labels.items():
        if stats[k][0]:
            out.append(f"| {label} | {stats[k][0]} | {stats[k][1]} | {stats[k][2]} |")
    out += ["", "**Signals**", ""]
    out += [f"- ⚠️ {s}" for s in signals] or ["- ✅ nothing notable"]
    if exact or similar:
        out += ["", "**Possible duplicates (by name)**", ""]
        out += [f"- {x}" for x in (exact + similar)[:20]]
    if new_symbols:
        out += ["", f"**New symbols** ({len(new_symbols)})", ""]
        out += [", ".join(f"`{n}`" for n, _ in new_symbols[:60])]
    if inv:
        out += ["", "<details><summary>Existing helpers (inventory)</summary>", ""]
        out += [f"- `{p}`: {', '.join(names)}" for p, names in inv.items()]
        out += ["", "</details>"]
    print("\n".join(out))
    return 1 if a.strict and signals else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        sys.exit(f"git failed: {' '.join(e.cmd)}\n{e.stderr}")
