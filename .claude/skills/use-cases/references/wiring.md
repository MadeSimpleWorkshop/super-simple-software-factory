# Wiring the oracle into a pipeline

Criteria an agent can edit are criteria an agent will edit. This file is about the half of
the system that is enforced by code rather than requested in a prompt.

**If you are on SSSF, it is already built in.** Everything below ships in the `sssf` skill's
templates and lands in a repo on `install.py`. Read this to understand what you have; read
`sssf/cookbooks/use_cases.md` to run it.

---

## What ships, and where it lands

| Stamped file | What it is |
|---|---|
| `adws/adw_usecase_sdlc.py` | the chain — oracle proved before the build |
| `adws/adw_mutate.py` | the scheduled oracle-strength check |
| `adws/adw_modules/use_cases.py` | parse / lint / strength / coverage. A module **and** a CLI |
| `adws/adw_modules/gates.py` | `use_case_ids`, `use_cases_covered`, `acceptance_tests_untouched` |
| `adws/adw_modules/quality_engine.py` | `junit_path`, `red_report`, `use_case_lint`, `assertion_strength`, `_inline` |
| `adws/adw_modules/quality.py` | `acceptance`, `mutation` blocks — **you write the argv** |
| `adws/adw_modules/data_types.py` | `AcceptanceOutput`, `OracleFinding`, `OracleReviewOutput` |
| `adws/adw_data/prompt_engineering/test_author/` | writes the oracle |
| `adws/adw_data/prompt_engineering/oracle_reviewer/` | judges the oracle |
| `adws/adw_sssf_config/sssf.config.yaml` | both agents + `tests/acceptance/` in `protected_files` |
| `justfile` | `just uc`, `just mutate`, `just ucheck` |

Three things you must still do — the stamp cannot guess them:

```bash
mkdir -p tests/acceptance && touch tests/acceptance/.gitkeep && git add tests/acceptance
```

1. **Track `tests/acceptance/` in git.** `permissions.py` snapshots from git, so a
   `.gitignore`d path **cannot be protected at all** — the boundary would silently not
   exist, which is worse than not having it.
2. **Wire `quality.acceptance`** to a runner emitting JUnit XML. The per-runner flags are
   in that function's docstring. Not optional — see § 2.
3. **Wire `quality.mutation`** if you want the nightly check, with the threshold in the
   *tool's* config, not the ADW.

---

## The five mechanisms, and why each exists

### 1. The immutability boundary

```yaml
protected_files:
  - adws/adw_modules/          # quality.py and gates.py — the graders
  - tests/acceptance/          # ← the oracle
```

`permissions.py` enforces this after **every** agent call: an unauthorized change is rolled
back and the phase dies. This is what converts "the agent shouldn't weaken the tests" from a
line in a prompt into a failed run.

Two mechanics decide whether it actually works:

- **An agent's own `writes:` is checked *before* `protected_files`.** Naming a path unlocks
  it. That is how `test_author` gets in — and why no other agent may name it.
- **The builder has no `writes:` key**, meaning unrestricted. `protected_files` alone stops
  it. Do not "fix" this by giving the builder a `writes:` list; you will maintain it forever.

Documented failure this closes: one audit found **47 of 498 "passing" tests had assertions
silently weakened over time** — strict `toEqual` → lenient `toContain`, exact comparison →
tolerance range. Still green, no longer testing what they were written to test.

### 2. Red means every test individually failed — not exit ≠ 0

**The most common way a red-proof phase becomes theatre.** A syntax error, a bad import, or a
missing fixture also exits non-zero: the suite never ran, nothing was proven, and once the
builder happens to fix the import every test in the file goes green **together**, having
asserted nothing.

`quality.red_report(run)` reads JUnit XML and returns `(collected, red, not_red)`. The phase
rejects three distinct conditions:

| Condition | Means |
|---|---|
| `collected == 0` | collection or import error. The suite never ran. |
| `collected < len(use_case_ids)` | incomplete suite, or a file failed to load. |
| `not_red` non-empty | those tests passed or were skipped against unbuilt code. |

A test counts as red if it **failed or errored**. Errors count deliberately: before the
implementation exists, `ReferenceError: cycleMode is not defined` is a legitimate red.

### 3. The gates

`use_cases_covered` checks coverage in **both** directions — an uncovered use case is an
untested requirement; an orphan id is a test grading a requirement that no longer exists,
which almost always means a use case was edited in place instead of retired. A use case the
author reported `untestable` is recorded as its own failed check, so the reason stays in the
trace instead of reading as a plain missing test someone will "fix" by writing one.

`acceptance_tests_untouched` is redundant with `protected_files` on purpose: the rollback is
silent, and an agent reaching for its own grader should be **visible in the trace**.

`OracleFinding` deliberately reuses `ReviewFinding`'s `requirement`/`met` field names, so
`verdict_consistent` refutes an inconsistent oracle verdict with no new gate code.

### 4. The oracle review

What a lint cannot judge: *does this test distinguish the required behavior from a plausible
wrong implementation?* That is judgement, which is what agents are for.

`oracle_reviewer` is neither the author nor the builder, so it has no work of its own to
defend, and asks one narrow question per use case rather than "review the tests": *describe a
wrong implementation a competent engineer might plausibly write, then say whether this test
fails against it.* A general review prompt returns style notes; this one returns holes.

`writes: []` is load-bearing — a critic that can fix will quietly fix, and a weak test
silently strengthened is a finding nobody ever sees. A rejection returns to `test_author`,
**never** the builder.

### 5. Mutation testing

The only layer that *demonstrates* the oracle grades something rather than arguing it. Out of
the chain by construction — it needs the implementation, so it can only run after the build,
too late to save the run it would have judged. See [mutation.md](mutation.md).

---

## Porting to a non-SSSF pipeline

The mechanisms are not SSSF-specific. Anything that can express **"this agent may not write
here"** can host them. In order of how much they buy:

1. **A protected test path** enforced by the harness, plus exactly one writer. Everything
   else is optional; this one is the design.
2. **Per-test red proof** from JUnit XML, before the implementer runs.
3. **Coverage both ways**, keyed on ids that appear literally in test names.
4. **A critic that cannot edit**, asked whether a wrong build would be caught.
5. **Mutation testing**, on a schedule.

`adws/adw_modules/use_cases.py` is deliberately stdlib-only with no relative imports, so it
works as a standalone CLI in any repo — copy that one file and run:

```bash
uv run use_cases.py --lint    requests/thing.md
uv run use_cases.py --strength requests/thing.md tests/acceptance/
uv run use_cases.py           requests/thing.md tests/acceptance/
```

Without a harness that can enforce a write boundary, you are relying on the agent's
compliance for the one property that matters. That is not nothing — but say so out loud
rather than believing the oracle is independent when it is not.

---

## What this does not cover

**The oracle problem is not solvable.** Mechanically verifying that a test faithfully
encodes a requirement needs a second oracle, which needs its own. Every layer narrows the
gap; none closes it. Anyone offering a closed loop is selling something.

What is left after all five:

- **A test weak in a way the lint does not name.** `expect(modes.length).toBe(3)` standing in
  for "the hot key cycles through them" is concrete, passes every check, and grades the wrong
  thing. The review is the judgement layer; mutation testing is the demonstration. Both are
  fallible.
- **A missing use case.** Nothing can test a requirement nobody wrote down. The `IF … THEN`
  question in the interview is the whole defense, and it is a human one.
- **A use case that is wrong.** A faithfully-tested misunderstanding still ships.
- **Drift after the fact.** Someone edits `UC-3`'s text without retiring it; the test still
  names `UC-3` and now grades the old behavior. Run the tracer in CI; keep retire-don't-edit.
- **Deleted tests.** `protected_files` stops agents; it does not stop a human with a rebase.

Rank that honestly against the alternative: these are the same risks a team carries with
hand-written acceptance tests. What the design removes is the risk **specific to agents** —
that the thing being graded quietly edits the grader. That one is closed structurally rather
than by instruction.

The point is not that the oracle is perfect. It is that it is **independent** — and
independence is the property that has actually held up under measurement.
