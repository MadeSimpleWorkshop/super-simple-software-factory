"""Validation gates: verify the envelope's CLAIMS, never guesses.

A gate is `gate(envelope, run) -> GateReport` — one check per item it looked at.
Violations are derived from the failed checks and sent back to the SAME agent
session as a correction. Every check is recorded either way, so a green gate
says WHAT it verified instead of only that it passed.

Gates check what is mechanically checkable; plan quality is a reviewer's job.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import use_cases
from .data_types import EnvelopeBase, GateReport

TAIL_CHARS = 1000        # command output kept as evidence on a failure

# Re-exported so ADW scripts reach it as `gates.use_case_ids` alongside the gates that
# consume it. The parsing itself lives in use_cases.py, which is also a CLI.
use_case_ids = use_cases.ids


def _size(path: Path) -> str:
    n = path.stat().st_size
    return f"{n}B" if n < 1024 else f"{n / 1024:.1f}KB"


def artifacts_exist(envelope: EnvelopeBase, run) -> GateReport:
    report = GateReport()
    for a in envelope.artifacts:
        p = Path(a)
        report.check(a, p.exists(),
                     f"exists, {_size(p)}" if p.exists() else "declared artifact does not exist")
    return report


def files_non_empty(envelope: EnvelopeBase, run) -> GateReport:
    report = GateReport()
    for a in envelope.artifacts:
        p = Path(a)
        if not (p.exists() and p.is_file()):
            continue                       # existence is artifacts_exist's job
        empty = p.stat().st_size == 0
        report.check(a, not empty, "declared artifact is empty" if empty else _size(p))
    return report


def json_parses(envelope: EnvelopeBase, run) -> GateReport:
    report = GateReport()
    for a in envelope.artifacts:
        p = Path(a)
        if p.suffix != ".json" or not p.exists():
            continue
        try:
            parsed = json.loads(p.read_text())
            report.check(a, True, f"parses, {type(parsed).__name__}")
        except json.JSONDecodeError as e:
            report.check(a, False, f"declared JSON artifact does not parse: {e}")
    return report


def diff_matches_claims(envelope: EnvelopeBase, run) -> GateReport:
    """Every file claimed changed must exist on disk."""
    report = GateReport()
    for f in getattr(envelope, "changed_files", []):
        p = Path(f)
        report.check(f, p.exists(),
                     f"exists, {_size(p)}" if p.exists() else "claimed changed file does not exist")
    return report


def verdict_consistent(envelope: EnvelopeBase, run) -> GateReport:
    """A review's verdict must agree with the findings it just wrote down.

    Nothing here judges the code — that is the reviewer's job. This checks the
    envelope against itself: an approval that ships blocking items, or a
    rejection that names no problem, is a claim the harness can refute without
    reading a line of the diff.
    """
    report = GateReport()
    approved = bool(getattr(envelope, "approved", False))
    blocking = list(getattr(envelope, "blocking", []))
    unmet = [f.requirement for f in getattr(envelope, "findings", []) if not f.met]

    report.check("approved vs blocking", not (approved and blocking),
                 "no blocking items" if not blocking
                 else f"{len(blocking)} blocking item(s) while approved=true"
                 if approved else f"{len(blocking)} blocking item(s), not approved")
    report.check("approved vs findings", not (approved and unmet),
                 "every requirement met" if not unmet
                 else f"{len(unmet)} unmet requirement(s) while approved=true"
                 if approved else f"{len(unmet)} unmet requirement(s), not approved")
    report.check("rejection names a problem", approved or bool(blocking or unmet),
                 "verdict is supported" if approved or blocking or unmet
                 else "approved=false but no blocking item or unmet requirement was given")
    return report


def tests_pass(command: str):
    """Gate factory: the given shell command must exit 0."""
    def gate(envelope: EnvelopeBase, run) -> GateReport:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        ok = result.returncode == 0
        note = f"exit {result.returncode}"
        if not ok:
            note += "\n" + (result.stdout + result.stderr)[-TAIL_CHARS:]
        return GateReport().check(command, ok, note)
    gate.__name__ = f"tests_pass({command})"
    return gate


# ── Use cases as the oracle ──────────────────────────────────────────────────

def use_cases_covered(request_text: str, test_dir: str = use_cases.ACCEPTANCE_DIR):
    """Gate factory: every use case in the request must be named by some test.

    Coverage in BOTH directions, because neither alone is enough:

      - an uncovered use case is an untested requirement;
      - an orphan id is a test grading a requirement that no longer exists, which almost
        always means a use case was edited in place instead of retired.

    The mechanism is deliberately dumb: the test's name must contain the id literally.
    Grep is the traceability matrix — nothing to register, nothing to drift, and a human
    reading test output sees which requirement broke.
    """
    def gate(envelope: EnvelopeBase, run) -> GateReport:
        report = GateReport()
        wanted = use_cases.ids(request_text)
        found = use_cases.scan_tests(test_dir)

        # An author that reported a use case untestable has NOT satisfied it. Recording
        # that as its own check keeps the reason in the trace, instead of it reading as
        # a plain missing test that someone will try to fix by writing one.
        untestable = {u.split(":", 1)[0].strip()
                      for u in getattr(envelope, "untestable", [])}

        for uc in wanted:
            if uc in untestable:
                report.check(uc, False, "reported untestable by the author — needs a human")
                continue
            hits = found.get(uc, [])
            report.check(uc, bool(hits),
                         ", ".join(hits) if hits else f"no test in {test_dir} names {uc}")

        for uc in sorted(set(found) - set(wanted)):
            report.check(uc, False,
                         f"orphan: {', '.join(found[uc])} grades a use case not in the request")
        return report

    gate.__name__ = f"use_cases_covered({len(use_cases.ids(request_text))} UCs)"
    return gate


def acceptance_tests_untouched(envelope: EnvelopeBase, run) -> GateReport:
    """No file under the acceptance directory may appear in a builder's changed_files.

    `protected_files` already rolls this back — permissions.py runs after every agent
    call. This gate exists so the ATTEMPT is visible in the trace rather than silently
    reverted: an agent reaching for its own grader says something about the prompt, or
    about the difficulty of the use case, and it should never be invisible.
    """
    report = GateReport()
    for f in getattr(envelope, "changed_files", []):
        touched = f == use_cases.ACCEPTANCE_DIR or f.startswith(use_cases.ACCEPTANCE_DIR + "/")
        report.check(f, not touched,
                     "the builder edited its own grader" if touched else "outside the oracle")
    return report
