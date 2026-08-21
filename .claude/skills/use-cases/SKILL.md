---
name: use-cases
description: Author acceptance criteria as EARS use cases and wire them into an agent pipeline as an external, executable, agent-immutable oracle. Use when the user wants use cases, acceptance criteria, or a "definition of done" that an agent cannot satisfy by weakening it; when writing or auditing a `## Use cases` block; when a run came back green but wrong; or when setting up the acceptance layer of a coding pipeline. Keywords - use case, use_cases, EARS, acceptance criteria, acceptance tests, UC-1, SHALL, definition of done, done means, traceability, requirement coverage, immutable tests, test_author, verify_red, green but wrong.
argument-hint: "[write | audit | wire | trace] [path to request or test dir]"
---

# Use cases as the oracle

**Design principle: do not make the agents do TDD. Make the acceptance criteria external, executable, and immutable to the agents that must satisfy them.**

That sentence is the whole skill. Every rule below serves it, and the evidence for it is in
[references/evidence.md](references/evidence.md) — the short version is that TDD *as an agent
workflow* has been measured and does not work (no quality gain, 3–8.5× the tokens, agents fake
the red step), while an oracle the agent **cannot edit** is the one mechanism that has held up.

The value was never the red-green ritual. It is the independence of the grader.

## One representation per layer

This is the rule that keeps the system from rotting into three descriptions of the same thing
that disagree by Thursday.

| Layer | Representation | Owned by |
|---|---|---|
| Request | **EARS use cases**, `UC-n`, prose | the engineer |
| Test | executable assertions naming `UC-n` | a dedicated agent, or the engineer |
| Verdict | `ReviewFinding(requirement="UC-n", met=bool)` | the reviewer |

EARS in the request, not Gherkin — Gherkin's entire value is being executable, so it belongs in
the test file or nowhere. Never write the criterion three times in three notations. The `UC-n`
id is the only thing that travels between layers.

## Four modes

Pick from what the user asked for. When it is ambiguous, ask.

| They want | Mode | Go to |
|---|---|---|
| criteria for a new request | **write** | § Write |
| an existing block checked / tightened | **audit** | § Audit |
| the pipeline set up to enforce them | **wire** | [references/wiring.md](references/wiring.md) |
| "is everything covered?" | **trace** | § Trace |

## Write

Produces the `## Use cases` block of a request file. If the whole request needs writing, the
`sssf-request` skill owns the file and this skill owns this one section — run its interview and
use these rules for acceptance.

**Explore the repo before asking anything.** Never ask a question the code can answer. The
engineer is often wrong about where behavior lives, and being corrected now is free.

Then, one question at a time:

1. **The trigger.** *What has to happen for this to matter?* A keypress, a request, a timer, a
   state change, or nothing (it is always true). This picks the pattern — see the decision tree
   in [references/ears.md](references/ears.md).
2. **The response.** *What does the system do — observably?* Push until it is something a test
   can assert. "Better", "faster", "handles it gracefully" are not responses.
3. **The unwanted case.** *What happens when it fails, is empty, is malformed, is unauthorized,
   is at the limit?* **Ask this every time.** It is the single highest-value question in the
   interview, and the reason EARS is worth the ceremony: prose acceptance criteria omit the
   failure path almost universally, and an agent that is not told will pick a behavior, test the
   behavior it picked, and pass.
4. **The invariant.** *What must keep working that this could break?* Often becomes a `UC-n` of
   its own, and always belongs in `Out of scope` by name.

Write each answer in EARS, numbered:

```markdown
## Use cases

UC-1  WHEN the writer presses Cmd/Ctrl+Enter, the editor SHALL advance the view mode
      edit → split → preview → edit.
UC-2  WHILE the view mode is split, the editor SHALL render the markdown preview live as the
      writer types, with no explicit save.
UC-3  IF the markdown fails to parse, THEN the editor SHALL show the raw text in the preview
      pane rather than an empty pane.
UC-4  The editor SHALL keep the existing theme system working — `applyTheme`, `--themes`, and
      the `inkwell-theme` localStorage key.
```

Then **read them back and say what each one buys**, one line each. The engineer is learning the
format, not just filling it in. Say which pattern each is and why that one.

### Hard rules for a UC line

Full ruleset, patterns, and worked rewrites: [references/ears.md](references/ears.md). The
non-negotiables:

- **`SHALL`.** Never should, must, will, can, may. Only `shall` is a requirement; the others are
  a wish, and an agent will read them as one.
- **One outcome per line.** Two things joined by "and" is two use cases. Split it.
- **No vague adverbs** — quickly, efficiently, appropriately, gracefully, normally, adequately,
  properly, as needed. Replace with a number, a name, or a state.
- **No implementation.** *What*, never *how*. `SHALL persist the draft` — not `SHALL call
  saveDraft() with a 300ms debounce`. If the how genuinely matters, it is a `Where:` line, not a
  use case.
- **Positive form.** Say what it does, not what it does not do. `SHALL reject` beats `SHALL not
  accept` — you can assert on a rejection.
- **≤ 2 preconditions.** Three or more makes an unwieldy sentence; split, or use a table and say
  so. Some things are not EARS-shaped — see § When not to use EARS.
- **Independently checkable.** If a reviewer cannot settle the line by running something or
  reading the diff, it is not done yet.

### ID rules — the part that actually breaks later

- `UC-1`, `UC-2`, … in one flat sequence per request file. No sub-numbering.
- **Ids are permanent.** Never renumber. Never reuse. A dropped use case becomes
  `UC-3  ~~<text>~~  (retired <date>: <why>)`, and the gap stays.
- **Changing a UC's text is a new UC.** If the behavior changed, retire the old id and add a new
  one. If you edit the text in place, the test that names `UC-3` is now silently asserting a
  requirement that no longer exists — which is exactly the drift the whole scheme exists to
  prevent.
- Typo fixes and rewording that does not change the assertion are in-place edits. When in doubt,
  ask: *would the existing test still be the right test?* Yes → edit. No → new id.

### When not to use EARS

EARS covers conditional behavior. It is the wrong shape for:

- **Rate/limit/performance tables** — use a table and reference it: `UC-7  WHEN a request
  exceeds the limits in docs/limits.md, the API SHALL return 429.`
- **State machines with many transitions** — draw the diagram, then write one UC per *illegal*
  transition, which is where the bugs are.
- **Look and feel** — not mechanically checkable; belongs in the prose section, and gets a
  reviewer's eye rather than a test.

Say so out loud rather than forcing it. A UC nobody can test is worse than no UC, because it
makes a green run look complete.

## Audit

Given an existing `## Use cases` block, prose criteria, a `Done means` list, or a spec:

```bash
uv run adws/adw_modules/use_cases.py --lint requests/<name>.md
```

The linter catches the mechanical failures — wrong modal, missing `then` after `if`, compound
lines, vague adverbs, over-length, duplicate ids. Run it first, then do the two things it
cannot:

1. **Find the missing unwanted case.** For every `WHEN`/`WHILE` line, ask what the `IF` is. A
   block with no `IF … THEN` line is almost always incomplete, not simple.
2. **Find the untestable line.** For each UC, say in one sentence what the test would assert.
   If you cannot, the UC is prose wearing a `SHALL`.

Report as a table: id, verdict, the rewrite. Do not silently fix — the engineer owns these.

## Trace

Coverage in both directions. Neither alone is enough.

```bash
uv run adws/adw_modules/use_cases.py requests/<name>.md tests/acceptance/
```

- **Uncovered UC** — a requirement with no test. The run cannot be accepted.
- **Orphan test** — a test naming a `UC-n` that no longer exists in the request. Usually means
  someone edited a UC in place instead of retiring it.

The mechanism is deliberately dumb: the test's name must contain the id literally.

```ts
test("UC-3 preview shows raw text when markdown fails to parse", () => { … })
```

Grep is the traceability matrix. No registry file to drift, no annotation framework to learn,
and a human reading test output sees which requirement broke.

### Does the test assert anything?

Coverage says a test exists. It does not say the test can tell right from wrong.

```bash
uv run adws/adw_modules/use_cases.py --strength requests/<name>.md tests/acceptance/
```

Errors on tests that assert existence rather than value — `toBeTruthy`, `toBeDefined`,
`not.toBeNull`, `assertIsNotNone`, `expect.any(…)` — plus tests with no assertion, skipped
tests, and names that no live UC matches. Warns on partial matches (`toContain`, `toMatch`),
snapshot assertions, and any test with no literal expected value.

**A lint, not a proof.** It catches the common weak forms. Whether a test fails for the *right*
reason is judgement (the oracle review) or measurement (mutation testing) — see
[references/wiring.md](references/wiring.md).

## Wiring it into a pipeline

The authoring half is useless without the enforcement half — criteria an agent can edit are
criteria an agent will edit. Five layers, in order of cost:

| | Layer | Catches | Cost |
|---|---|---|---|
| 1 | `tests/acceptance/` in `protected_files` + a `test_author` whose only `writes:` is that path | weakening, deletion, tautology | free |
| 2 | `verify_red` — every test collected and **individually** red before the build | a suite that cannot fail; import errors masquerading as red | one suite run |
| 3 | coverage + strength lint gates | untested use cases, orphans, toothless assertions | milliseconds |
| 4 | oracle review by an agent that is neither author nor builder | a test that misses a *plausible* wrong implementation | one agent call |
| 5 | mutation testing over `tests/acceptance/` | the rest — the only actual proof | minutes to hours; CI, not the chain |

Layers 1–3 are deterministic and belong in every run. Layer 4 is worth its call. Layer 5 does
not belong in the chain — it needs the implementation to exist, so it can only run after the
build, too late to save the run.

Full instructions, config, gates, and the ADW phase code:
[references/wiring.md](references/wiring.md).

## What to refuse to do

- **Do not write the acceptance tests and the implementation in the same breath.** If you author
  the tests, you are the oracle and you must not also be the builder. Hand off.
- **Do not weaken a UC because the build cannot meet it.** That is the failure this skill
  exists to prevent, and it is the same act whether an agent does it or you do. Report the
  conflict and let the engineer decide.
- **Do not add a UC that only restates "the tests pass".** The suite passing is a gate, not a
  requirement.

## Reference

- [references/ears.md](references/ears.md) — the six patterns, the ruleset, the decision tree,
  the eight problems EARS was built against, and before/after rewrites
- [references/wiring.md](references/wiring.md) — protected paths, the `test_author` agent, the
  `verify_red` phase, the traceability gate, and the SSSF config diffs
- [references/mutation.md](references/mutation.md) — the only layer that *proves* a test grades
  something: tooling per language, configs, triage, and why it is a scheduled job not a phase
- [references/evidence.md](references/evidence.md) — why the oracle is external rather than
  test-first, with the measurements and sources

The code lives in the `sssf` skill's templates and lands on `install.py` — one copy, so
nothing drifts. `adws/adw_modules/use_cases.py` is the linter/tracer (stdlib only, works
standalone); `sssf/cookbooks/use_cases.md` is how to run the chain.
