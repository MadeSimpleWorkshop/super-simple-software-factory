# Mutation testing — proving the oracle grades something

Every other layer in this skill *argues* that an acceptance test is good. Mutation testing
**demonstrates** it: break the implementation on purpose, re-run the suite, and see whether it
notices. A mutant that survives is a hole in the oracle, shown rather than suspected.

It is the technique Böckeler landed on after abandoning TDD instructions, and it is the only
thing here that closes the "red for the right reason" gap rather than narrowing it.

## What it actually proves, and what it does not

A mutation tool rewrites your source in small, plausible ways — flip a comparison, swap a
boundary, drop a call, return a constant — and runs the tests against each variant.

| Outcome | Meaning |
|---|---|
| **Killed** | some test failed. That mutation is detectable; the suite is doing its job. |
| **Survived** | every test still passed against code that is now wrong. **A hole.** |
| **Timeout / no coverage** | the mutant was never exercised. Usually means the line is untested. |

Mutation score = killed / (killed + survived).

What it does not prove: that the tests assert the *use case*. A suite can score 100% against an
implementation that solves the wrong problem correctly. Mutation testing grades the tests against
the code; only a human, or the oracle reviewer, grades the tests against the request. Both layers
are needed and neither substitutes for the other.

## Scope it to the acceptance suite, not the whole repo

Whole-repo mutation testing is the reason most teams try this once and abandon it. Runtime is
suite × mutants, and the report is thousands of survivors nobody triages.

Scope on both sides:

- **Test side:** run only `tests/acceptance/`. That is the oracle you are grading. The rest of
  the suite is regression cover and has different economics.
- **Source side:** mutate only the files the acceptance tests actually exercise — in practice,
  the files changed by the run you are auditing.

## Tooling by language

**JavaScript / TypeScript — [Stryker](https://stryker-mutator.io/)**

```jsonc
// stryker.acceptance.json
{
  "$schema": "https://raw.githubusercontent.com/stryker-mutator/stryker-js/master/packages/api/schema/stryker-core.json",
  "testRunner": "command",
  "commandRunner": { "command": "bun test tests/acceptance" },
  "mutate": ["apps/**/*.{ts,js}", "!apps/**/*.test.ts"],
  "reporters": ["json", "clear-text"],
  "jsonReporter": { "fileName": "adws/adw_data/mutation/stryker.json" },
  "thresholds": { "high": 90, "low": 80, "break": 80 },
  "concurrency": 4,
  "timeoutMS": 60000
}
```

```bash
bunx stryker run stryker.acceptance.json
```

`thresholds.break` makes Stryker exit non-zero below the floor, which is what the `quality.py`
block below reads.

**Python — [mutmut](https://mutmut.readthedocs.io/)**

```ini
# setup.cfg
[mutmut]
paths_to_mutate = src/
tests_dir = tests/acceptance/
runner = python -m pytest tests/acceptance -x -q
```

```bash
mutmut run && mutmut results && mutmut junitxml > adws/adw_data/mutation/mutmut.xml
```

`cosmic-ray` is the alternative when you need distributed runs or finer operator control.

**Go — [go-mutesting](https://github.com/zimmski/go-mutesting)**, **Java — [PIT](https://pitest.org/)**
(`mutationThreshold` plays the same role as Stryker's `break`), **Rust — [cargo-mutants](https://mutants.rs/)**.

## The `quality.py` block

```python
class MutationResult(QualityResult):
    """A QualityResult that also carries the score the threshold is judged against."""

    score: float = 0.0
    killed: int = 0
    survived: int = 0


def mutation_score(run) -> MutationResult:
    """Run the mutation tool over the acceptance suite and parse its report.

    The tool's own exit status is not the verdict — Stryker's `break` threshold and the
    ADW's `--threshold` would then have to agree, and one of them would silently drift.
    The score is parsed and compared once, here.
    """
    check = _run(QualityCheckSpec(
        name="mutation",
        area="backend",
        operation="test",
        argv=[BUN, "x", "stryker", "run", "stryker.acceptance.json"],
        timeout_seconds=7200,          # mutation runs are measured in minutes, not seconds
    ), run)

    report = Path("adws/adw_data/mutation/stryker.json")
    killed = survived = 0
    survivors: list[QualityCheckResult] = []
    if report.exists():
        data = json.loads(report.read_text())
        for path, entry in data.get("files", {}).items():
            for mutant in entry.get("mutants", []):
                status = mutant.get("status")
                if status in ("Killed", "CompileError"):
                    killed += 1
                elif status in ("Survived", "NoCoverage"):
                    survived += 1
                    survivors.append(QualityCheckResult(
                        name=f"{path}:{mutant.get('location', {}).get('start', {}).get('line')}"
                             f" {mutant.get('mutatorName')} [{status}]",
                        area="backend", operation="test",
                        command=check.command, returncode=1, passed=False,
                        duration_seconds=0.0, output_artifact=str(report),
                        output_tail=mutant.get("replacement", "")[:200],
                    ))

    total = killed + survived
    score = (killed / total * 100.0) if total else 0.0
    return MutationResult(
        passed=bool(total) and not survived,
        score=score, killed=killed, survived=survived,
        checks=[check] + survivors,
        failures=[s.name for s in survivors],
        artifacts=[check.output_artifact, str(report)],
    )
```

Note `operation="test"` — `QualityOperation` is `Literal["lint", "typecheck", "build"]` in the
stock `data_types.py`. Extend the Literal rather than inheriting the example branch's
`operation="build"` workaround.

## The chain

[`templates/adw_mutate.py`](../templates/adw_mutate.py) — two phases, no agents.

```bash
uv run adws/adw_mutate.py --threshold 80
```

```make
# justfile — nightly oracle strength check
mutate *ARGS:
    uv run adws/adw_mutate.py --config {{config}} "$@"
```

## Where it belongs, and where it does not

**Not in the per-run chain.** Two reasons, and both are structural rather than a matter of
patience:

1. It needs the implementation to exist, so it can only run after the build — by which point
   the run it would have judged is already over. It cannot save a run; it can only tell you
   about the last one.
2. Runtime is the suite × the mutant count. A chain measured in seconds cannot absorb a check
   measured in minutes to hours without changing what the chain is for.

**In CI, nightly, or on demand.** Treat the score as a trend, not a gate on individual commits.
A score that drops after a run is the signal to go read what the `test_author` wrote — usually
it added a test that covers a line without asserting on it.

## Reading the report

Triage survivors by what they tell you, not by count:

| Survivor | Means | Fix |
|---|---|---|
| A boundary mutant survives (`>` → `>=`) | no test at the boundary | add the edge case — often a missing `IF … THEN` use case |
| A whole function's mutants all survive | it is executed but never asserted on | the test calls it and checks something downstream and loose |
| `NoCoverage` | no acceptance test exercises the line | either a missing use case, or code the request never asked for |
| A mutant in an untested branch of new code | the builder built past the use cases | scope drift — worth raising, not just testing |

The last row is worth its own attention: mutation testing is the only mechanism here that
notices the builder shipped behavior **nobody asked for**. Every other layer checks that the
requirements are met; this one also shows you what else arrived.

## Honest limits

- **It grades tests against the code, not against the request.** 100% is achievable on a suite
  that faithfully tests the wrong feature.
- **Equivalent mutants.** Some mutations produce semantically identical code and can never be
  killed. They depress the score permanently and are a known reason a 100% target is wrong. Set
  the floor at 80% and treat movement, not the absolute number, as the signal.
- **It is slow enough to be skipped.** A check that is easy to disable will be disabled. Wire it
  to a schedule rather than to a human's discipline.
