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
                             collect, single)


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


def run_quality(run) -> QualityResult:
    """Every block, in one pass. Add a block here when you add one above."""
    return collect(run, [
        test,
        lint,
        typecheck,
        build,
    ])
