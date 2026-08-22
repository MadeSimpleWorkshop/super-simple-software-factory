#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Use cases as the oracle: parse them, lint them, and trace them to the tests that grade them.

A use case is one line of EARS in a request's `## Use cases` section:

    UC-1  WHEN the writer presses Cmd/Ctrl+Enter, the editor SHALL advance the view mode.
    UC-2  IF the markdown fails to parse, THEN the editor SHALL show the raw text.

The design principle this module serves: **do not make the agents do TDD. Make the
acceptance criteria external, executable, and immutable to the agents that must satisfy
them.** TDD as an agent workflow has been measured and does not pay — no quality gain,
several times the tokens, and agents skip or fake the red step. What holds up is an
oracle the agent cannot edit. Everything here exists to make that oracle checkable by
code rather than by prompt.

Three checks, cheapest first, each catching what the others cannot:

  lint       is the use case itself testable?          (EARS form: SHALL, one outcome, no vagueness)
  strength   does the test pin a VALUE or an existence? (`not.toBeNull()` grades nothing)
  coverage   is every use case named by some test, and does every test name a live one?

Traceability is deliberately dumb: the test's name must contain the id literally.
Grep is the matrix — nothing to register, nothing to drift, and a human reading test
output sees which requirement broke.

Importable (`from . import use_cases`) and runnable:

    uv run adws/adw_modules/use_cases.py --lint requests/thing.md
    uv run adws/adw_modules/use_cases.py --strength requests/thing.md tests/acceptance/
    uv run adws/adw_modules/use_cases.py requests/thing.md tests/acceptance/

Stdlib only, and no relative imports, so the CLI works without the package on sys.path.
Exit 0 clean, 1 on any error, 2 on bad input.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ACCEPTANCE_DIR = "tests/acceptance"

UC_ID = re.compile(r"\bUC-\d+\b")
UC_LINE = re.compile(r"^\s*(UC-\d+)\b[.:) ]?\s*(.*)$")
SECTION = re.compile(r"^##\s+use[ _-]?cases\b", re.I)
HEADING = re.compile(r"^##\s+")
RETIRED = re.compile(r"~~")

# Only `shall` states a requirement. The others are a wish, and an agent reads them as one.
BANNED_MODALS = re.compile(r"\b(should|must|will|would|can|may|might|could)\b", re.I)
# Untestable by construction: the agent invents the threshold, then tests its own invention.
VAGUE = re.compile(
    r"\b(quickly|fast|efficiently|appropriately|gracefully|properly|normally|adequately|"
    r"sufficiently|reasonably|as needed|if necessary|user-friendly|intuitive|robust|"
    r"seamless|smoothly|correctly|etc)\b", re.I)
KEYWORD = re.compile(r"^(WHEN|WHILE|WHERE|IF)\b")
# A use case routinely quotes the thing it requires — a JSON body, an error string,
# an identifier. `{"error": "c must be a number"}` contains "must", and a literal
# `"correctly"` in a payload is not a vague adverb. The keyword checks read PROSE, so
# code spans and quoted strings are blanked first. Found by the linter firing on its
# own demo request, which is exactly the kind of false positive that teaches people to
# ignore a linter.
LITERAL = re.compile(r"`[^`]*`|\"[^\"]*\"|'[^']*'")


def prose(text: str) -> str:
    """The use case with every code span and quoted string blanked out."""
    return LITERAL.sub(" ", text)

MAX_WORDS = 35

# ── Assertion strength ───────────────────────────────────────────────────────
#
# verify_red proves a test CAN fail; it does not prove it fails for the right reason.
# `expect(response).not.toBeNull()` goes red before the endpoint exists and green after
# it exists WRONGLY, and grades nothing. These patterns are the cheap, common half of
# that gap — a lint, not a proof. The expensive half is mutation testing.

TEST_DECL = re.compile(
    r"""(?:^|\n)\s*(?:async\s+)?
        (?:(?P<js>x?(?:test|it)(?:\.\w+)*)\s*\(\s*(?P<q>["'`])(?P<name>.*?)(?P=q)
         |def\s+(?P<py>test_\w+))""",
    re.X | re.S)

ASSERTION = re.compile(r"\b(expect|assert\w*)\s*[(\s]")
SKIPPED = re.compile(r"\b(?:x(?:test|it)|(?:test|it|describe)\.(?:skip|todo)|"
                     r"pytest\.mark\.skip|unittest\.skip)\b")
# Assert that *something* exists, never what it is.
TOOTHLESS = re.compile(r"\b(?:toBeTruthy|toBeFalsy|toBeDefined|toBeUndefined|toBeNull"
                       r"|assertTrue|assertFalse|assertIsNotNone|assertIsNone"
                       r"|toHaveBeenCalled)\s*\(|\bnot\.to(?:BeNull|BeUndefined)\b"
                       r"|\bexpect\.(?:any|anything)\s*\(")
# Defensible, often lenient — a substring match on a blob passes for the wrong reason.
LENIENT = re.compile(r"\b(?:toContain|toMatch|toBeCloseTo|stringContaining|assertIn)\s*\(")
# The oracle is recorded from the implementation instead of specified from the request.
SNAPSHOT = re.compile(r"\btoMatch(?:Inline)?Snapshot\s*\(")
# A concrete expected value: a quoted string, a number, or a literal collection.
CONCRETE = re.compile(r"""(?:expect|assert\w*)\s*[(\s][^\n]*?
                          (?:["'`][^"'`\n]+["'`]|\b\d+(?:\.\d+)?\b|[\[{])""", re.X)


@dataclass
class UseCase:
    uc_id: str
    text: str
    line_no: int
    retired: bool = False
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class TestCase:
    name: str
    file: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ── Parsing ──────────────────────────────────────────────────────────────────

def parse(request_text: str) -> list[UseCase]:
    """Pull the use cases out of a request, joining wrapped continuation lines."""
    lines = request_text.splitlines()

    # Prefer the `## Use cases` section; fall back to the whole text so this also works
    # on a bare list, or on a request that has not adopted the heading yet.
    start, end = 0, len(lines)
    for i, line in enumerate(lines):
        if SECTION.match(line):
            start = i + 1
            for j in range(start, len(lines)):
                if HEADING.match(lines[j]):
                    end = j
                    break
            break

    cases: list[UseCase] = []
    for i in range(start, end):
        match = UC_LINE.match(lines[i])
        if match:
            cases.append(UseCase(uc_id=match.group(1), text=match.group(2).strip(),
                                 line_no=i + 1))
        elif cases and lines[i].strip() and lines[i][:1].isspace():
            cases[-1].text += " " + lines[i].strip()          # wrapped continuation

    for case in cases:
        case.retired = bool(RETIRED.search(case.text))
    return cases


def ids(request_text: str) -> list[str]:
    """Every LIVE use case id, in first-appearance order.

    Retired use cases are struck through (`UC-3  ~~text~~  (retired …)`) and excluded: a
    retired requirement is not an uncovered one, and its id is never reused. Ids are read
    from line starts only — a `UC-4` mentioned inside prose is a reference, not a
    declaration, and counting it would demand a test for something nobody declared.
    """
    seen: list[str] = []
    for case in parse(request_text):
        if not case.retired and case.uc_id not in seen:
            seen.append(case.uc_id)
    return seen


# ── Lint: is the use case itself testable? ───────────────────────────────────

def lint(cases: list[UseCase]) -> list[UseCase]:
    """Check what is mechanically checkable. Judgement stays with the reader."""
    seen: dict[str, int] = {}
    for case in cases:
        if case.uc_id in seen:
            case.errors.append(f"duplicate id — already used at line {seen[case.uc_id]}")
        seen[case.uc_id] = case.line_no

        if case.retired:
            continue

        text = case.text
        if not text:
            case.errors.append("no text")
            continue
        say = prose(text)          # keyword checks ignore literals; length checks do not

        shall_count = len(re.findall(r"\bshall\b", say, re.I))
        if shall_count == 0:
            case.errors.append("no SHALL — only `shall` states a requirement")
        elif shall_count > 1:
            case.errors.append(f"{shall_count} SHALLs — one outcome per use case, split it")

        banned = {m.group(0).lower() for m in BANNED_MODALS.finditer(say)}
        if banned:
            case.errors.append(f"banned modal(s) {sorted(banned)} — use SHALL")

        vague = {m.group(0).lower() for m in VAGUE.finditer(say)}
        if vague:
            case.errors.append(f"vague term(s) {sorted(vague)} — replace with a value or state")

        upper = say.upper()
        if re.search(r"\bIF\b", upper) and not re.search(r"\bTHEN\b", upper):
            case.errors.append("IF without THEN — the unwanted-behaviour pattern needs both")

        if not KEYWORD.match(say.lstrip()) and re.search(r"\b(WHEN|WHILE|WHERE)\b", upper):
            case.warnings.append("keyword is not leading — EARS clause order is "
                                 "WHILE …, WHEN …, the <system> SHALL …")

        if re.search(r"\bshall not\b", say, re.I):
            case.warnings.append("negative form — say what it does; an absence is hard to assert")

        response = re.split(r"\bshall\b", say, maxsplit=1, flags=re.I)
        if len(response) == 2 and re.search(r"\band\b", response[1], re.I):
            case.warnings.append("`and` in the response — probably two use cases")

        words = len(text.split())
        if words > MAX_WORDS:
            case.warnings.append(f"{words} words — over {MAX_WORDS}, likely compound")
    return cases


# ── Coverage: every use case graded, every test grading a live one ───────────

def scan_tests(test_dir: str | Path = ACCEPTANCE_DIR) -> dict[str, list[str]]:
    """Every UC id named anywhere under the test directory, and in which files."""
    found: dict[str, list[str]] = {}
    root = Path(test_dir)
    if not root.exists():
        return found
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            body = path.read_text(errors="ignore")
        except OSError:
            continue
        for uc in sorted(set(UC_ID.findall(body))):
            found.setdefault(uc, []).append(str(path))
    return found


# ── Strength: does the test pin a value, or merely an existence? ─────────────

def scan_strength(test_dir: str | Path = ACCEPTANCE_DIR) -> list[TestCase]:
    """Heuristic: split each file into test blocks and judge what each one asserts."""
    results: list[TestCase] = []
    root = Path(test_dir)
    if not root.exists():
        return results

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            body = path.read_text(errors="ignore")
        except OSError:
            continue

        decls = list(TEST_DECL.finditer(body))
        for i, decl in enumerate(decls):
            name = decl.group("name") or decl.group("py") or "<unnamed>"
            end = decls[i + 1].start() if i + 1 < len(decls) else len(body)
            block = body[decl.start():end]
            case = TestCase(name=name.strip(), file=str(path))

            if SKIPPED.search(block[:len(decl.group(0)) + 40]):
                case.errors.append("skipped — a skipped acceptance test is not a test")
            if not ASSERTION.search(block):
                case.errors.append("no assertion — this test cannot fail on behavior")
            for match in sorted({m.group(0).strip("( ") for m in TOOTHLESS.finditer(block)}):
                case.errors.append(f"`{match}` asserts existence, not value")
            if SNAPSHOT.search(block):
                case.warnings.append("snapshot — records the implementation instead of "
                                     "asserting the use case")
            for match in sorted({m.group(0).strip("( ") for m in LENIENT.finditer(block)}):
                case.warnings.append(f"`{match}` is a partial match — exact where you can")
            if ASSERTION.search(block) and not CONCRETE.search(block):
                case.warnings.append("no literal expected value — nothing pins the behavior")

            results.append(case)
    return results


# ── Reports (shared by the CLI and by quality.py) ────────────────────────────

def lint_report(cases: list[UseCase], strict: bool = False) -> tuple[int, list[str]]:
    """(exit_code, lines). Lines are printed by the CLI and traced by the ADW."""
    out: list[str] = []
    errors = warnings = 0
    for case in cases:
        if case.retired:
            out.append(f"  {case.uc_id:<7} · retired")
            continue
        if not case.errors and not case.warnings:
            out.append(f"  {case.uc_id:<7} ok")
            continue
        out.append(f"  {case.uc_id:<7} line {case.line_no}")
        for message in case.errors:
            out.append(f"          ERROR   {message}")
            errors += 1
        for message in case.warnings:
            out.append(f"          warn    {message}")
            warnings += 1

    live = [c for c in cases if not c.retired]
    if live and not any(re.search(r"\bIF\b", c.text.upper()) for c in live):
        out.append("")
        out.append("  warn    no IF … THEN use case — the failure path is almost never "
                   "absent, only unwritten")
        warnings += 1

    out.append("")
    out.append(f"{len(live)} use case(s), {errors} error(s), {warnings} warning(s)")
    return (1 if errors or (strict and warnings) else 0), out


def trace_report(cases: list[UseCase], found: dict[str, list[str]],
                 test_dir: str | Path = ACCEPTANCE_DIR) -> tuple[int, list[str]]:
    """Coverage in both directions. Neither alone is enough."""
    out: list[str] = []
    wanted = [c for c in cases if not c.retired]
    uncovered = 0
    for case in wanted:
        hits = found.get(case.uc_id, [])
        if hits:
            out.append(f"  {case.uc_id:<7} ✓  {', '.join(hits)}")
        else:
            out.append(f"  {case.uc_id:<7} ✗  no test in {test_dir} names it")
            uncovered += 1

    known = {c.uc_id for c in cases}
    orphans = sorted(set(found) - known)
    for uc in orphans:
        out.append(f"  {uc:<7} ⚠  orphan — {', '.join(found[uc])} grades a use case "
                   f"not in the request")

    retired_but_tested = sorted({c.uc_id for c in cases if c.retired} & set(found))
    for uc in retired_but_tested:
        out.append(f"  {uc:<7} ⚠  retired but still tested — {', '.join(found[uc])}")

    total = len(wanted)
    out.append("")
    out.append(f"{total - uncovered}/{total} covered, {len(orphans)} orphan(s), "
               f"{len(retired_but_tested)} retired-but-tested")
    return (1 if uncovered or orphans or retired_but_tested else 0), out


def strength_report(cases: list[UseCase], tests: list[TestCase],
                    test_dir: str | Path = ACCEPTANCE_DIR,
                    strict: bool = False) -> tuple[int, list[str]]:
    out: list[str] = []
    if not tests:
        return 1, [f"no test blocks found under {test_dir}"]

    known = {c.uc_id for c in cases if not c.retired}
    errors = warnings = 0
    for test in tests:
        named = set(UC_ID.findall(test.name))
        label = test.name if len(test.name) <= 62 else test.name[:59] + "..."
        problems = list(test.errors)
        if not named:
            problems.insert(0, "name does not start with a UC id — untraceable")
        elif not named & known:
            problems.insert(0, f"names {sorted(named)}, not a live use case in the request")

        if not problems and not test.warnings:
            out.append(f"  ok    {label}")
            continue
        out.append(f"  ----  {label}   ({test.file})")
        for message in problems:
            out.append(f"        ERROR   {message}")
            errors += 1
        for message in test.warnings:
            out.append(f"        warn    {message}")
            warnings += 1

    out.append("")
    out.append(f"{len(tests)} test(s), {errors} error(s), {warnings} warning(s)")
    out.append("A lint, not a proof — it catches the common weak forms. Only mutation "
               "testing shows a test fails for the RIGHT reason.")
    return (1 if errors or (strict and warnings) else 0), out


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("request", type=Path, help="the request file holding ## Use cases")
    parser.add_argument("test_dir", type=Path, nargs="?", default=Path(ACCEPTANCE_DIR),
                        help=f"directory of acceptance tests (default: {ACCEPTANCE_DIR})")
    parser.add_argument("--lint", action="store_true", help="check EARS form instead of coverage")
    parser.add_argument("--strength", action="store_true",
                        help="check the acceptance tests assert values, not existence")
    parser.add_argument("--strict", action="store_true", help="warnings fail too")
    args = parser.parse_args(argv)

    if not args.request.exists():
        print(f"no such request file: {args.request}", file=sys.stderr)
        return 2

    cases = parse(args.request.read_text())
    if not cases:
        print(f"no UC-n lines found in {args.request} — is there a `## Use cases` section?",
              file=sys.stderr)
        return 2

    if args.lint:
        print(f"lint {args.request}\n")
        code, lines = lint_report(lint(cases), args.strict)
    elif args.strength:
        print(f"strength {args.test_dir}\n")
        code, lines = strength_report(cases, scan_strength(args.test_dir), args.test_dir,
                                      args.strict)
    else:
        print(f"trace {args.request} → {args.test_dir}\n")
        code, lines = trace_report(cases, scan_tests(args.test_dir), args.test_dir)

    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
