"""How a deterministic block runs. The part of quality that is not yours.

This module is the machinery: it runs an argv, captures what it printed, writes
the artifact, traces the event, and assembles results. It knows nothing about
which commands this repo has — that is `quality.py`, which intake writes and
`install.py --force` will never overwrite.

The split exists because those two things upgrade differently. A fix in here —
a timeout that reported the wrong exit code, an artifact that lost its stderr —
should reach every stamped repo by copy. A change to `quality.py` is a fact
about one codebase and must survive every upgrade. Before they were separate,
one file had to be both, and holding it back from `--force` meant machinery
fixes could only ever arrive as a hand-applied patch.

`quality.py` imports from here. Never the reverse: an import back into
`quality.py` would make the machinery depend on the repo it is supposed to be
independent of, and would be a cycle besides.
"""

from __future__ import annotations

import shlex
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import use_cases
from .data_types import (EventRecord, QualityCheckResult, QualityCheckSpec, QualityResult,
                         VerifyOutput)
from .utils import now_iso, operator_env

# How much of a failing command's output rides back inside the envelope. Enough
# for a builder to act on without opening the artifact; bounded so a runaway
# stack trace can't swamp the next agent's context.
TAIL_CHARS = 4_000


# The three helpers below keep their leading underscore because that is what a
# stamped `quality.py` already calls them, and renaming would rewrite the body of
# every block a repo has wired. Read them as package-internal, not module-private.

def _placeholder(name: str) -> list[str]:
    """A command that does nothing and admits it. Replace every call to this."""
    return ["echo", f"PLACEHOLDER {name}: edit adws/adw_modules/quality.py and "
                    f"replace this echo with the real {name} command"]


def _check_dir(run, name: str) -> Path:
    seq = run.phases[-1].seq if run.phases else 0
    path = run.context_handoff_dir / "quality" / f"{seq:02d}_{name}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run(spec: QualityCheckSpec, run) -> QualityCheckResult:
    phase = run.phases[-1]
    output_dir = _check_dir(run, spec.name)
    output_artifact = output_dir / "command.log"
    command = shlex.join(spec.argv)
    env = operator_env()             # the engineer's own shell environment

    run.console.note(f"quality {spec.name}: {command}")
    started_at = now_iso()
    clock = time.monotonic()
    stdout = ""
    stderr = ""
    try:
        completed = subprocess.run(
            spec.argv,
            cwd=run.repo_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=spec.timeout_seconds,
        )
        returncode = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as error:
        returncode = 124
        stdout = error.stdout or ""
        stderr = (error.stderr or "") + f"\nTimed out after {spec.timeout_seconds}s."
    except OSError as error:
        # A missing binary lands here as exit 127 with the real message — no
        # pre-flight probe needed, and none wanted.
        returncode = 127
        stderr = str(error)

    duration = time.monotonic() - clock
    output_artifact.write_text(
        f"$ {command}\nexit: {returncode}\nduration_seconds: {duration:.3f}\n"
        f"\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n"
    )
    passed = returncode == 0
    run.tracer.event(EventRecord(
        adw_id=run.adw_id,
        phase_id=phase.phase_id,
        type="tool_call",
        name=f"quality:{spec.name}",
        payload={
            "area": spec.area,
            "operation": spec.operation,
            "command": command,
            "returncode": returncode,
            "passed": passed,
            "output_artifact": str(output_artifact),
        },
        started_at=started_at,
        ended_at=now_iso(),
    ))
    run.console.note(
        f"quality {spec.name}: {'passed' if passed else 'failed'} "
        f"(exit {returncode}, {duration:.1f}s)"
    )
    return QualityCheckResult(
        name=spec.name,
        area=spec.area,
        operation=spec.operation,
        command=command,
        returncode=returncode,
        passed=passed,
        duration_seconds=duration,
        output_artifact=str(output_artifact),
        output_tail=(stdout + stderr)[-TAIL_CHARS:],
    )


def _failure(check: QualityCheckResult) -> str:
    # A failure is the command, its exit code, and what it actually printed —
    # everything a builder needs to repair without opening a log or being told
    # what the error "means" by a parser that guessed.
    return (f"{check.name}: `{check.command}` exited {check.returncode}\n"
            f"{check.output_tail}").rstrip()


def collect(run, blocks: list[Callable]) -> QualityResult:
    """Run every block given and collect ALL failures — one pass tells you everything.

    Ordering contract for the caller: a failing block does NOT fail the phase.
    The runner did its job; the CODE is what failed. Hand this result to the
    builder and let the bounded repair loop decide the run's fate.
    """
    checks = [block(run) for block in blocks]
    failures = [_failure(check) for check in checks if not check.passed]
    return QualityResult(
        passed=not failures,
        checks=checks,
        failures=failures,
        artifacts=[check.output_artifact for check in checks],
    )


def single(check: QualityCheckResult) -> QualityResult:
    """One already-run check, as a QualityResult."""
    return QualityResult(
        passed=check.passed,
        checks=[check],
        failures=[] if check.passed else [_failure(check)],
        artifacts=[check.output_artifact],
    )


def as_envelope(result: QualityResult, what: str) -> VerifyOutput:
    """Wrap a deterministic result so an agent can be handed it directly.

    Agents hand each other typed envelopes; code blocks return QualityResult.
    This is the adapter, so a failing lint or test run flows back into the
    builder through exactly the same door an agent's report would — the ADW
    script is the only thing that knows the difference.
    """
    return VerifyOutput(
        status="success" if result.passed else "fail",
        summary=(f"{what}: all {len(result.checks)} check(s) passed" if result.passed
                 else f"{what}: {len(result.failures)} of {len(result.checks)} check(s) failed"),
        artifacts=result.artifacts,
        notes_for_next_agent=("" if result.passed else
                              "Fix every failure below. The output is verbatim from the "
                              "command — trust it over any summary."),
        passed=result.passed,
        failures=result.failures,
    )


# ── Use cases as the oracle ──────────────────────────────────────────────────
#
# Three checks the ADW runs before a builder token is spent, each catching what the
# others cannot. None is sufficient alone:
#
#   assertion_strength  do the assertions pin a VALUE, or merely an existence?
#   red_report          does every test fail INDIVIDUALLY, right now?
#   (oracle_review)     would it fail against a WRONG build? — judgement, so an agent
#
# A test asserting `not.toBeNull()` passes the red proof and fails the strength lint. A
# perfect assertion in a file with a bad import passes the lint and fails the red proof.
# A test pinning the wrong value passes both and is only caught by the review.

def junit_path(run, fresh: bool = False) -> Path:
    """Where the acceptance run's per-test results land.

    A fixed path rather than one keyed to the phase sequence: the oracle loop runs the
    suite more than once, only the latest matters, and a reader looking for "the per-test
    results" should not have to work out which phase wrote them.

    `fresh=True` deletes any existing file first, and the WRITER must pass it. Measured
    against bun 1.3: when the suite fails to load at all — a missing module, a syntax
    error — the runner exits non-zero and writes NO report. Without the delete, the
    second pass of the oracle loop would read the FIRST pass's file, see a full set of
    red tests, and conclude the suite ran. That is the precise failure verify_red exists
    to catch, arriving through the back door.
    """
    path = run.context_handoff_dir / "quality"
    path.mkdir(parents=True, exist_ok=True)
    junit = path / "acceptance.junit.xml"
    if fresh:
        junit.unlink(missing_ok=True)
    return junit


def red_report(run) -> tuple[int, int, list[str]]:
    """(collected, red, not_red) for the last acceptance run — per test, not per process.

    `returncode != 0` is too weak a definition of red, and believing it is the most
    common way a verify_red phase becomes theatre. A syntax error, a bad import, or a
    missing fixture also exits non-zero: the suite never ran, nothing was proven, and
    once the builder happens to fix the import every test in the file goes green TOGETHER
    having asserted nothing.

    A test counts as red if it FAILED or ERRORED. Errors count deliberately — before the
    implementation exists, `ReferenceError: cycleMode is not defined` is a perfectly
    legitimate way for a test to be red.

    `collected == 0` is the case an exit status hides entirely. It is also what a
    runner that never started produces: bun writes no report at all when the suite fails
    to load, so a missing file and an empty one both mean "nothing was proven".

    The mtime check is the backstop for a repo that wired `acceptance` without asking
    junit_path for a `fresh` path: a report written before this phase started belongs to
    an earlier pass, and reading it would turn a suite that never ran into a full set of
    red tests.
    """
    junit = junit_path(run)
    if not junit.exists():
        return 0, 0, []
    started_at = run.phases[-1].started_at if run.phases else None
    if started_at and datetime.fromtimestamp(junit.stat().st_mtime,
                                             tz=timezone.utc).isoformat() < started_at:
        return 0, 0, []
    collected, red, not_red = 0, 0, []
    for case in ET.parse(junit).getroot().iter("testcase"):
        collected += 1
        name = case.get("name") or "<unnamed>"
        if case.find("failure") is not None or case.find("error") is not None:
            red += 1
        elif case.find("skipped") is not None:
            not_red.append(f"{name} (skipped)")
        else:
            not_red.append(name)
    return collected, red, not_red


def _inline(run, name: str, ok: bool, lines: list[str]) -> QualityCheckResult:
    """A check performed IN PROCESS, recorded exactly like a subprocess one.

    Not everything worth gating is a command. The use-case checks are pure text analysis,
    and shelling out to run them would buy a subprocess, a dependency on where a script
    happens to be installed, and a second copy of the rules. They still have to look like
    every other check in the trace — same event, same artifact, same envelope — so this
    builds the same record without pretending a process ran.
    """
    phase = run.phases[-1]
    output_dir = _check_dir(run, name)
    output_artifact = output_dir / "check.log"
    body = "\n".join(lines)
    output_artifact.write_text(f"$ (in-process) {name}\npassed: {ok}\n\n{body}\n")

    run.tracer.event(EventRecord(
        adw_id=run.adw_id,
        phase_id=phase.phase_id,
        type="tool_call",
        name=f"quality:{name}",
        payload={"command": f"(in-process) {name}", "passed": ok,
                 "output_artifact": str(output_artifact)},
        started_at=now_iso(),
        ended_at=now_iso(),
    ))
    run.console.note(f"quality {name}: {'passed' if ok else 'failed'}")
    return QualityCheckResult(
        name=name, area="repo", operation="lint",
        command=f"(in-process) {name}",
        returncode=0 if ok else 1, passed=ok, duration_seconds=0.0,
        output_artifact=str(output_artifact), output_tail=body[-TAIL_CHARS:],
    )


def use_case_lint(run, request_text: str) -> QualityResult:
    """Are the use cases themselves testable? EARS form, one outcome, no vague terms."""
    cases = use_cases.lint(use_cases.parse(request_text))
    code, lines = use_cases.lint_report(cases)
    return single(_inline(run, "use_case_lint", code == 0, lines))


def assertion_strength(run, request_text: str,
                       test_dir: str = use_cases.ACCEPTANCE_DIR) -> QualityResult:
    """Do the acceptance tests pin a value, or merely an existence?

    The cheap half of "red for the right reason". `expect(x).not.toBeNull()` goes red
    before the feature exists and green after it exists WRONGLY, so it satisfies a red
    proof while grading nothing. Milliseconds, and it runs before the suite does.

    A lint, not a proof: it catches the common toothless forms. Whether a test fails for
    the RIGHT reason is judgement (the oracle review) or measurement (mutation testing).
    """
    cases = use_cases.parse(request_text)
    code, lines = use_cases.strength_report(cases, use_cases.scan_strength(test_dir), test_dir)
    return single(_inline(run, "assertion_strength", code == 0, lines))
