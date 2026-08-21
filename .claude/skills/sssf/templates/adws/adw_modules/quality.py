"""Which commands verify THIS repo. Yours to write; nothing overwrites it.

A known command is not a judgement call. Anything whose invocation you can write
down belongs here as code — it runs in milliseconds, costs nothing, and returns
the same answer every time. Agents are for the parts that need reading and
deciding.

╔══════════════════════════════════════════════════════════════════════════════╗
║  REPLACE THE PLACEHOLDER COMMANDS BELOW.                                     ║
║                                                                              ║
║  Every block ships as an `echo` that exits 0 and announces it is fake. They   ║
║  are placeholders on purpose: a stamped repo has no way to guess your test    ║
║  runner, and a wrong-but-plausible command that silently passes is worse      ║
║  than one that says so out loud.                                             ║
║                                                                              ║
║  For each block you want: swap `_placeholder(...)` for the real argv, e.g.    ║
║      argv=["bun", "test", "apps/web/server.test.ts"]                         ║
║      argv=["uv", "run", "pytest", "-q"]                                      ║
║      argv=["npm", "run", "lint"]                                             ║
║  Delete the blocks you don't need, and drop them from run_quality()'s list.   ║
║                                                                              ║
║  Two rules when you write the real command:                                  ║
║    1. argv LIST, never a shell string — no quoting bugs, no shell injection.  ║
║    2. Call binaries by BARE NAME. These blocks inherit the operator's         ║
║       environment (see utils.operator_env), so `bun`, `uv`, `pytest` resolve  ║
║       exactly as they do in their terminal. Never hard-code an absolute path  ║
║       like /Users/you/.bun/bin/bun — that bakes your machine into the trace.  ║
╚══════════════════════════════════════════════════════════════════════════════╝

`install.py --force` holds this file back, always. That is what lets you edit it
freely — and it is also why an upstream fix to the *machinery* cannot reach you
by copy. It does not have to: the machinery lives in `quality_engine.py`, which
--force does update. What stays here is the part only this repo can answer.

Run `install.py --diff-owned` after upgrading the skill to see whether the
template's version of this file gained anything worth hand-copying — a new block,
a changed default, a better docstring.
"""

from __future__ import annotations

from .data_types import QualityCheckResult, QualityCheckSpec, QualityResult
# The machinery. `as_envelope` is re-exported rather than called here: ADW scripts
# reach it as `quality.as_envelope`, and that is the import they already have.
from .quality_engine import (_check_dir, _placeholder, _run, as_envelope,  # noqa: F401
                             assertion_strength, collect, junit_path, red_report,
                             single, use_case_lint)


# ── Blocks ────────────────────────────────────────────────────────────────────
# Replace every argv below. See the banner at the top of this file.

def test(run) -> QualityCheckResult:
    """Run the project's test suite. The highest-value block to wire up first.

    This block is ONE command: `run_tests()` calls `test(run)`, which returns one
    result from one argv. If this repo has more than one suite, this block must run
    all of them or the repair loop verifies only the part it names — so wire it to
    an aggregate (`make test`, `just test`, a workspace-root script), and if the repo
    has none, add one. Set `area="repo"` when it spans front and back.
    """
    return _run(QualityCheckSpec(
        name="test",
        area="backend",
        operation="test",
        argv=_placeholder("test"),        # e.g. ["bun", "test"] or ["uv", "run", "pytest", "-q"]
        timeout_seconds=600,
    ), run)


def acceptance(run) -> QualityCheckResult:
    """Run ONLY the acceptance suite — the use-case oracle — with PER-TEST results.

    Separate from `test` on purpose. `verify_red` must judge the oracle, and a full-suite
    run would drown one deliberately-red new test in a hundred green old ones.

    The JUnit reporter is not optional here: red has to mean "the runner collected the
    tests and each one failed on its own", and an exit status cannot say that.

    Pass `fresh=True` — it deletes any previous report. Measured against bun 1.3, a suite
    that fails to LOAD (missing module, syntax error) exits non-zero and writes no report
    at all; without the delete, the oracle loop's second pass would read the first pass's
    file and call a suite that never ran a full set of red tests.

        bun:      ["bun", "test", "tests/acceptance",
                   "--reporter=junit", f"--reporter-outfile={junit_path(run, fresh=True)}"]
        pytest:   ["uv", "run", "pytest", "tests/acceptance",
                   f"--junitxml={junit_path(run, fresh=True)}"]
        jest:     ["npx", "jest", "tests/acceptance", "--reporters=jest-junit"]
                  # with JEST_JUNIT_OUTPUT_FILE set to str(junit_path(run, fresh=True))
        go:       ["gotestsum", "--junitfile", str(junit_path(run, fresh=True)),
                   "./tests/acceptance/..."]
        dotnet:   ["dotnet", "test", "--logger",
                   f"junit;LogFilePath={junit_path(run, fresh=True)}"]

    Leave this as a placeholder if you are not running the use-case chain; nothing else
    calls it.
    """
    return _run(QualityCheckSpec(
        name="acceptance",
        area="repo",
        operation="test",
        argv=_placeholder("acceptance"),  # see the docstring — MUST emit JUnit XML
        timeout_seconds=600,
    ), run)


def lint(run) -> QualityCheckResult:
    return _run(QualityCheckSpec(
        name="lint",
        area="backend",
        operation="lint",
        argv=_placeholder("lint"),        # e.g. ["bun", "x", "oxlint@1.36.0", "src"]
    ), run)


def typecheck(run) -> QualityCheckResult:
    return _run(QualityCheckSpec(
        name="typecheck",
        area="backend",
        operation="typecheck",
        argv=_placeholder("typecheck"),   # e.g. ["bun", "x", "tsc", "--noEmit"]
    ), run)


def build(run) -> QualityCheckResult:
    output_dir = _check_dir(run, "build") / "bundle"
    return _run(QualityCheckSpec(
        name="build",
        area="backend",
        operation="build",
        argv=_placeholder("build"),       # e.g. ["bun", "build", "src/index.ts", "--outdir", str(output_dir)]
    ), run)


# ── What the ADWs call ────────────────────────────────────────────────────────
# Both are one line because the assembling is `quality_engine`'s job. What lives
# here is the only part that is a choice: WHICH blocks run, and in what order.

def run_tests(run) -> QualityResult:
    """The test suite alone — the deterministic test phase.

    This is what replaces a `tester` agent once the command is written down. An
    agent rediscovering the runner on every run costs a fortune to learn what a
    subprocess already knows; the repair loop is unchanged, because a failure
    still reaches the builder through `as_envelope`.
    """
    return single(test(run))


def mutation(run) -> QualityCheckResult:
    """Mutation-test the acceptance suite: does it detect a wrong build?

    Scope BOTH sides or this becomes the check everyone tries once and abandons — run
    only the acceptance tests, and mutate only the source they exercise. Whole-repo
    mutation testing costs hours and reports thousands of survivors nobody triages.

    Put the pass/fail threshold in the tool's own config, not in the ADW: Stryker
    `thresholds.break`, PIT `mutationThreshold`, mutmut's exit code. One threshold, in
    the place the tool already reads, cannot drift out of step with a second one.

        stryker:  ["bunx", "stryker", "run", "stryker.acceptance.json"]
        mutmut:   ["uv", "run", "mutmut", "run"]          # setup.cfg [mutmut] section
        pitest:   ["mvn", "org.pitest:pitest-maven:mutationCoverage"]
        cargo:    ["cargo", "mutants", "--", "--test", "acceptance"]

    Only adw_mutate.py calls this, and only on a schedule — never in a per-run chain.
    """
    return _run(QualityCheckSpec(
        name="mutation",
        area="repo",
        operation="test",
        argv=_placeholder("mutation"),    # see the docstring — threshold lives in the tool
        timeout_seconds=7200,             # measured in minutes, not seconds
    ), run)


def run_acceptance(run) -> QualityResult:
    """The acceptance suite alone, for the oracle phases of adw_usecase_sdlc."""
    return single(acceptance(run))


def run_mutation(run) -> QualityResult:
    """The scheduled oracle-strength check — adw_mutate.py, never a per-run chain."""
    return single(mutation(run))


def run_quality(run) -> QualityResult:
    """Every block, in one pass. Add a block here when you add one above.

    `acceptance` and `mutation` are deliberately absent: the first is a subset of `test`
    and is run separately by the oracle phases, and the second takes minutes to hours.
    """
    return collect(run, [
        test,
        lint,
        typecheck,
        build,
    ])
