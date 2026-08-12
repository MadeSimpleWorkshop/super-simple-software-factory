# Dogfooding `cookbooks/intake.md` against SimpleLorawanStack

**Date:** 2026-08-12
**Subject:** the first real-repo validation of the SSSF intake cookbook
**Target repo:** `SimpleLorawanStack` (branch `operator-auth-plane`)
**Outcome:** one live vulnerability closed, four gaps folded back into the cookbook, one code fix to the starter justfile

---

## Why this audit happened

`cookbooks/intake.md` was written from reading the SSSF templates, red-teamed by two outside
models (14 of 21 findings survived), then reviewed by two more. At that point four models had
read it and zero repos had been through it. Every finding so far had come from reading code,
which is a good way to find defects in what the code *says* and a poor way to find defects in
what a procedure *does*.

The plan was to install the factory into a real repo and walk the cookbook end to end.

## The premise was wrong, and that turned out to be better

SimpleLorawanStack already had the factory. `adws/` was stamped at commit `8798b7d`, and
`quality.py` had **zero** remaining `_placeholder` calls — it had been intaked by hand, months
before the cookbook existed.

That makes it a natural experiment rather than a dogfood: two independent attempts at the same
problem, one by a person working from the templates, one by a cookbook written from the same
templates. Where they agree, the cookbook is grounded. Where they differ, one of them is wrong,
and finding out which is the whole value.

It is also the only kind of validation the repo could have offered. A fresh install here would
have been theatre: Steps 1 and 3 are "discover the commands, then run them before you believe
them", and the commands were already known. **A discovery procedure can only be tested on a repo
whose answers you do not have.**

## What the repo had, measured

| File | Divergence from template | What it is |
|---|---|---|
| `adws/adw_modules/quality.py` | **353 lines** (519 vs 240) | four wired blocks plus http probes, a Playwright `e2e` block, and `coverage` |
| `adws/adw_plan_build_test_quality.py` | 52 lines | a browser commit gate |
| `adws/adw_sssf_config/sssf.config.yaml` | 18 lines | 11 `protected_files` entries, each with its reasoning |
| `prompt_engineering/*/system.md` | planner 21→63, builder 13→71, reviewer 16→50, documenter 17→40, scout 20→41 | grounded in `docs/coding-standards.md`, `CONTEXT.md`, `docs/adr/` |

Roughly 420 committed lines of repo-specific judgement. Worth stating plainly because the
alternative on the table was re-stamping — and `install.py --force` reverts `adw_modules/`
silently, which would have destroyed all of it to rebuild something strictly smaller. The
cookbook stops at four blocks and has nothing to say about browser gates or coverage floors.

## What the cookbook got right

`quality.py` opens with this helper:

```python
def _pnpm(*script: str) -> list[str]:
    """A pnpm script in the `app/` workspace, addressed from the git root.

    `--dir` rather than a `cd`, because these blocks run with cwd=repo_root and
    argv must stay a list — a shell string is where the quoting bugs live.
    """
    return ["pnpm", "--dir", "app", "run", *script]
```

A rule added to intake.md the day before — derived from reading `_run`'s `cwd=run.repo_root` and
noticing `QualityCheckSpec` has no `cwd` field — arrived at independently here, with the same
reasoning and nearly the same words. That is the strongest evidence available that the rule is
real and not an artifact of one reader's model of the code.

## Three defects found, all of one kind

| Defect | Where | Effect |
|---|---|---|
| `always_writable()` granted all of `adws/adw_data/` | `permissions.py` | every agent could rewrite every agent's system prompt |
| `QualityOperation` had no `"test"` member | `data_types.py` | every vitest run traced as a build |
| `coverage` block carried a workaround comment for the above | `quality.py:350` | stale once the enum was widened |

The first is the serious one. `adws/adw_data/` holds `prompt_engineering/` and
`harness_engineering/` — **tracked repo files** carrying each agent's system and user prompt,
including the reviewer's. Because `permitted()` checks `always_writable` *first*, that grant
outranked `protected_files` entirely: the builder could soften the standards it was about to be
judged against, and no config entry could have stopped it. So could the scout, `writes: []`
notwithstanding.

**All three are template-vintage, not intake mistakes.** `permissions.py` had zero local
customisation — every one of its 27 differing lines was the template being *newer* than the
stamp. The hand-intake did not get these wrong; it stamped from a version that had the bug.

That distinction decided the whole approach. The intake was sound and the machinery under it was
stale, and those need opposite treatments: keep the first, replace the second. Patch, do not
re-stamp.

### Verification

Closed in `SimpleLorawanStack@ecfa44c`, verified by running `permitted()` over a 19-case matrix
rather than by reading it: both prompt trees now barred to scout and builder alike; session
runtime, `sssf.db` and its `-wal` sidecar still writable for read-only agents; all 11 existing
protections intact; builder still able to write ordinary source. 19/19.

## Four gaps in the cookbook, now closed

Each of these came from something the repo did that the cookbook had no words for.

**1. Four blocks is a floor, not a ceiling.** The repo runs seven. The cookbook treated the
stamped four as the whole story and never explained the constraint that governs which blocks go
where: `run_quality()`'s `blocks` list is re-run by the repair loop up to four times per chain,
so **it is a latency budget, not a completeness list**. Fast deterministic checks belong in it;
coverage instrumentation, browser suites, and anything measuring a *floor* belong in a dedicated
phase. The repo had already split its suite exactly this way — a fast `test` with instrumentation
off and a separate `coverage` with it on — and said why in a docstring.

**2. A stored expected-output is a grader.** The cookbook's Step 4 listed "generated directories,
CI workflow files" and never named the category. The repo protected its Playwright visual
baselines with the reasoning that a visual baseline is a grader stored as a PNG — an agent that
can rewrite one makes any rendering regression pass by re-recording what "expected" means. Same
move as loosening a coverage threshold, and far harder to catch in review, because the diff is a
binary blob rather than a weakened rule. Generalised in the cookbook to cover snapshots and
approved-output fixtures too.

**3. Step 5 is bigger than one line.** The cookbook suggested naming one conventions doc. The
repo named four *with a hierarchy* — which document is binding, which fixes the vocabulary, which
records decisions not to be silently reopened, which is the short version — and tripled every
system prompt doing it. The cookbook needed the line that keeps that from becoming
rubric-writing: the test is **where the standard came from**, not how much you wrote. Quoting
`docs/coding-standards.md` is grounding; inventing a reviewer priority is a rubric, and there are
no traces yet to justify one.

**4. `just obs` was broken, and Step 6 would have waved it through.** The starter recipe
hardcoded `cd .claude/skills/sssf/apps/visualizer`, a *project-scoped* skill path. The visualizer
ships with the skill, so any repo stamped from a user-scoped `~/.claude/skills/` install — which
is every install after the first — got a recipe that cannot find it. Fixed in the template rather
than documented around:

```just
viz := env_var_or_default("SSSF_VIZ", if path_exists(justfile_directory() / ".claude/skills/sssf/apps/visualizer") == "true" { justfile_directory() / ".claude/skills/sssf/apps/visualizer" } else { home_directory() / ".claude/skills/sssf/apps/visualizer" })
```

Tested in all three cases: no project-scoped skill resolves to `$HOME`, a project-scoped skill
wins when present, `SSSF_VIZ` overrides both. Step 6 gained `just --evaluate viz` as a real check.

## The methodological finding

Partway through the audit I reported that the planner, builder, and reviewer system prompts were
byte-identical to the template — that Step 5 had been skipped. It was wrong. The prompts are the
most heavily customised files in the repo.

The measurement was `diff <template-path> <repo-path> | grep -c '^[<>]'`, and the template path
did not exist. **Four of `install.py`'s six copy targets land somewhere other than their template
path** — `templates/prompt_engineering/` at `adws/adw_data/prompt_engineering/`,
`templates/harness_engineering/` at `adws/adw_data/harness_engineering/`,
`templates/sssf.config.yaml` at `adws/adw_sssf_config/sssf.config.yaml`, `templates/env.sample` at
`.env.sample`; only `templates/adws/` and `templates/justfile` keep their names. So mirroring a
repo path under `templates/` points at nothing, `diff` exits **2** with no output, and `grep -c`
counts zero — a file never opened, reported as identical to a file that was never there.

This is the failure intake.md documents in Step 7, in these words:

> `grep -r` over a directory that does not exist prints nothing and exits **2**, which reads
> exactly like success.

Written into the cookbook one day; walked into the next, on the cookbook's own material, by the
person who wrote it. Worth recording as evidence rather than embarrassment, because it is a
result about the format: **a verification rule stated in prose does not prevent the error, even
for a reader who has just written it.** The mechanical checks want to be code.

That is now the third independent argument for a read-only `scripts/intake_check.py` — after Opus
and Fable both argued for one — and it is the only one backed by an observed failure. The path
map is also written into Step 7 as its own warning.

## Changes landed

| Repo | Commit | What |
|---|---|---|
| `supersimplesoftwarefactory` | `cccb4c2` | the intake cookbook, `always_writable` scoped, test runs labelled |
| `SimpleLorawanStack` | `ecfa44c` | the security patch, verified 19/19 |
| `supersimplesoftwarefactory` | *pending* | the four audit gaps above, plus the justfile `obs` fix |

## Still open

- **`scripts/intake_check.py`** — three arguments for it now, one of them observed rather than
  reasoned. It should check mechanical facts only (`_placeholder` unreferenced via `ast`, no shell
  in argv position zero, one artifact dir per block, every roster model resolved) and must never
  parse count lines, judge deletions, or print a bare "PASS" — that is where the judgement lives,
  and automating it is how a checker becomes the grader.
- **Four `operation="build"` labels** in SimpleLorawanStack: three http probes and the `e2e`
  block. `e2e` is plainly a test run; the probes have no honest member in a four-value enum.
  A taxonomy decision, not a defect.
- **Three unverified findings** from the Fable review: environment drift between the intake
  operator's shell and the shell an ADW launches from; stale artifacts when acceptance joins an
  existing `--adw-id`; `just` recipe bodies beyond name-presence.
- **A genuine fresh-install dogfood** still has not happened, and still needs a repo with two real
  test suites — the case that Step 1's plural prompt, the block-splitting rules, and the
  half-coverage failure were all written for, and none of which this audit exercised.
