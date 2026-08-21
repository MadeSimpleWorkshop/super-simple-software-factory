# Use cases as the oracle

**Do not make the agents do TDD. Make the acceptance criteria external, executable, and
immutable to the agents that must satisfy them.**

TDD *as an agent workflow* has been measured and does not pay: no quality gain over not
using it, several times the tokens, and agents that skip or fabricate the red step and
write tautological tests anyway. What holds up is different and simpler — an oracle the
agent **cannot edit**. The value was never the red-green ritual. It is the independence
of the grader.

`adw_usecase_sdlc` is that idea as a chain. This cookbook is how to run it and how to
read it when it stops.

Authoring the use cases themselves — the EARS notation, the interview, the audit — is
the **`use-cases` skill**. Route there when the engineer needs the criteria written; come
back here to run them.

## When to reach for it

| | |
|---|---|
| **Reach for it** | the cost of shipping the wrong behavior is higher than the cost of one extra agent call; the request has a real failure path; a previous run came back green and wrong |
| **Do not** | recon, a one-line fix, a spike, or anything where you cannot yet say what "done" means — it fails immediately without a `## Use cases` section, on purpose |

`adw_plan_build_test` remains the standard chain. This one is the standard chain plus an
oracle you have to earn.

## What it needs before it will run

```bash
grep -n "_placeholder" adws/adw_modules/quality.py     # `acceptance` MUST be wired
git ls-files tests/acceptance | head -1                # MUST be tracked, not just present
```

1. **A `## Use cases` section** in the request, `UC-1`, `UC-2`, … in EARS. No use cases,
   no run — the chain refuses rather than degrading to a normal build, because a green
   run that enforced nothing is worse than a failed one.
2. **`quality.acceptance` wired to a runner that emits JUnit XML.** Not optional: red has
   to mean *the runner collected the tests and each one failed on its own*, and an exit
   status cannot say that. The per-runner flags are in that function's docstring.
3. **`tests/acceptance/` tracked by git, and committed clean before a run.** Two
   distinct requirements, both measured:
   - `permissions.py` snapshots from git, so a `.gitignore`d path cannot be protected at
     all — the boundary would silently not exist.
   - Rollback restores from git. A file that was **already dirty** when the phase started
     is reported as a violation but **left on disk** ("left as-is (was already
     modified)"). The phase still fails, so the run stops — but the weakened test is
     still there. On a clean tree the same write is reverted. Commit before you run.
4. **For brand-new modules, a committed stub.** Measured: a suite that cannot *load* exits
   non-zero and produces no report at all, which `verify_red` correctly refuses — so an
   acceptance test importing a symbol nobody has written yet blocks the run before it starts.
   Two ways through, and the first is better:
   - **Write acceptance tests against the public surface** — a route, a CLI, the DOM. A route
     that 404s fails cleanly; an import of a missing module takes the file down. This is also
     just better test design: it survives the refactors the builder is free to make.
   - **Or commit a throwing stub first** — `export function cycleMode() { throw new Error("not
     implemented") }`. Exactly what a human doing TDD writes, and it makes every test fail
     individually on behavior rather than collectively on a load error.
5. **`test_author` and `oracle_reviewer` in the roster.** Both ship in the starter config.
   They use a frontier model; `just rosters` shows what yours resolve to.

## Run it

```bash
just uc requests/<name>.md              # or: uv run adws/adw_usecase_sdlc.py requests/<name>.md
just ucheck requests/<name>.md          # form, coverage, strength — no agents, no cost
```

`just ucheck` before `just uc`, always. It costs nothing and catches the two failures that
would otherwise burn a planner call.

## The chain

```
request(engineer) → use_case_lint(code) → plan(planner) → acceptance(test_author)
  → ┌ oracle_lint_i(code) → verify_red_i(code) → oracle_review_i(oracle_reviewer)
    └ oracle_fix_i(test_author)                              bounded 2
  → build(builder) → ┌ test_i(code) → fix_i(builder)         bounded 3
  → quality(code) → review(reviewer) → commit(git) → document(documenter)
```

**Everything before `build` is the oracle earning the right to grade.** Three questions,
cheapest first, each catching what the others cannot:

| Phase | Question | Cost |
|---|---|---|
| `oracle_lint` | do the assertions pin a **value**, or merely an existence? | milliseconds |
| `verify_red` | does every test fail **individually**, right now? | one suite run |
| `oracle_review` | would it fail against a **wrong** build, or only against no build? | one agent call |

None is sufficient alone. A test asserting `not.toBeNull()` passes `verify_red` and fails
the lint. A perfect assertion in a file with a bad import passes the lint and fails
`verify_red`. A test pinning the wrong value passes both and fails the review.

An exhausted oracle loop **fails the run before the builder starts** — the cheapest
possible failure, against discovering the same weakness after paying for a build.

## Reading a failure

| Phase stops with | Means | What to do |
|---|---|---|
| `use_case_lint`: *no SHALL / banned modal / vague term* | the use case is not testable as written | back to the engineer — `use-cases` skill, audit mode. Never soften the linter |
| `oracle_lint`: *asserts existence, not value* | `toBeTruthy`, `toBeDefined`, `not.toBeNull`, a test with no assertion, a skipped test | the author's problem, and the loop hands it back automatically. Repeated failure means the use case is vaguer than it looks |
| `verify_red`: *the acceptance suite did not run* | collection or import error — **the suite never ran and nothing was proven** | check `quality.acceptance` is wired and emitting JUnit; then the test file's imports |
| `verify_red`: *N collected for M use cases* | a file failed to load, or the author skipped a use case | read the JUnit artifact in `context_handoff/quality/` |
| `verify_red`: *these passed before the implementation exists* | those tests assert nothing | the named tests are the weak ones. This is the phase doing its job |
| `oracle_review`: not approved after 2 passes | the tests would not catch a plausible wrong build | read `oracle_review.md`. Usually the use case admits more than one reading — fix the request, not the test |
| `acceptance_tests_untouched` violation | the builder reached for its own grader | `protected_files` already rolled it back — verified: a `.toBe("split")` weakened to `.toBeTruthy()` is reverted and the phase dies. Worth reading anyway: it usually means the use case is harder than the plan assumed |
| `verify_red`: *the acceptance suite did not run* right after a pass that worked | a stale report was NOT read — `junit_path(run, fresh=True)` deleted it and the runner wrote none | the suite stopped loading between passes. Check what `oracle_fix` just wrote |

**A failed oracle phase is not a failed run in the ordinary sense.** It is the mechanism
working — it found the problem at the cheapest possible moment. Report it that way.

## What it still does not cover

Say this plainly rather than selling the chain as complete. Verifying that a test
faithfully encodes a requirement needs a second oracle, which needs its own; the layers
narrow the gap and none of them closes it.

- **A weak-but-not-toothless test.** `verify_red` proves a test *can* fail, not that it
  fails for the right reason. Only mutation testing demonstrates that — `adw_mutate`,
  nightly, never in the chain (it needs the implementation, so it can only run after the
  build, too late to save the run).
- **A missing use case.** Nothing can test a requirement nobody wrote. The `IF … THEN`
  question in the `use-cases` interview is the whole defense, and it is a human one.
- **A use case that is wrong.** A faithfully-tested misunderstanding still ships.

What *is* closed, structurally rather than by instruction, is the failure specific to
agents: the thing being graded editing its own grader.

## Related

- `use-cases` skill — writing and auditing the criteria (EARS, the interview, the audit)
- [run_adw.md](run_adw.md) — launching and watching any chain
- [update_config.md](update_config.md) — retuning `test_author` / `oracle_reviewer`
- [intake.md](intake.md) — wiring `quality.acceptance` to this repo's runner
