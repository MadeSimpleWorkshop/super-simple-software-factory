# Fresh-install intake dogfood — a real two-suite repo

**Date:** 2026-08-12
**Target:** `iotmadesimple` (Go backend + React/vitest frontend), copied to a scratchpad
**Skill under test:** `~/.claude/skills/sssf/cookbooks/intake.md` (326 lines) and
`~/.claude/skills/sssf/scripts/intake_check.py` (528 lines)
**Outcome:** intake completed and committed; acceptance is legitimately red at
`checks=1/3`. Eight findings, six of them about the cookbook or the checker.

This is the open task the previous dogfood could not do: a genuine `install.py` →
intake run against a repo with **two real test suites**, the case Step 1's plural
prompt, the block-splitting rules, and the silent-half-coverage failure were all
written for. The previous audit
(`20260812-sssf-intake-dogfood.md`) worked against SimpleLorawanStack, which was
already stamped and already known.

---

## Why this target

`~/Development/iotmadesimple` is the only local repo with two genuinely distinct
suites — two languages, two runners, two working directories:

| Suite | Command (from its own dir) | Baseline |
|---|---|---|
| Go backend | `go test ./...` | 7 packages `ok` |
| React frontend | `npx vitest run` | 13 passed, 5 skipped |

It had **no commits**, so it was copied to a scratchpad and given a baseline commit
rather than being stamped in place. The original is untouched.

Reaching a green baseline took four changes, all committed in `be3c532` and all
recorded in `scratchpad/BASELINE.md`: a stray flat protobuf layout that broke three
Go packages at setup, a `web-streams-polyfill` import that was never a declared
dependency, two missing JSDOM globals, and one `jest.requireActual` left over from
a jest→vitest migration. Five tests are skipped as pre-existing app/test mismatches,
each with an in-file comment.

### The half-coverage trap this target carries

**The Go suite has no declared command anywhere** — no Makefile, no justfile target,
no npm script. It exists only as `*_test.go` files. The frontend suite is a declared
`npm test`. An intake that reads declared scripts and stops finds one suite and
misses the other, with nothing red to show for it. That property is the whole reason
this repo was chosen.

### Known limitation

Command discovery was **partly spoiled**: finding a two-suite repo meant running both
suites, so the operator entered Step 1 already knowing the commands. Findings about
Step 1's *discovery* are therefore weak. Findings 2 and 4–8 do not depend on the
commands being unknown.

---

## Findings

### 1. The starter roster is dead on arrival on a subscription-auth pi

`sssf.config.yaml` ships four model ids across three providers — `google/gemini-3.6-flash`,
`fireworks/accounts/fireworks/models/kimi-k3`, `openai/gpt-5.6-terra`,
`openai/gpt-5.6-luna`. This machine's `pi 0.73.1` catalog is **ten models, all
`openai-codex`**, authenticated by subscription through `~/.pi/agent/auth.json`.
There is no `~/.pi/agent/models.json` at all. Not one roster model resolves.

`.env.sample` leads with "the starter roster names three providers, so it needs three
keys" and presents narrowing as the fallback. For anyone on subscription auth that
advice is a red herring — **no key exists to set**, and narrowing is the only path.
Step 2 does cover narrowing, but a reader who follows the file's own emphasis spends
their first move looking for keys that were never the problem.

Worth noting the failure mode is the good one: `agents.validate()` resolves models at
startup, so this dies immediately and loudly rather than mid-chain.

**Suggested:** Step 2 should open by asking what `pi --list-models` actually returns,
and treat "your catalog is one provider" as the common case it is on a Codex or Claude
subscription rather than as the exception.

### 2. The scout ran a build and died on a tracked binary — 288s and $0.14 gone

Step 1, run verbatim, failed:

```
✗ scout 287.9s  scout is read-only but modified 1 path(s): - backend/server — rolled back
adw_modules.permissions.PermissionBreach: scout is read-only but modified 1 path(s):
  - backend/server — rolled back
```

`backend/server` is an 18MB Mach-O executable **committed to the repo**. The scout,
asked to report build commands, ran `go build ./cmd/server`, which rewrote it.
`permissions.enforce` did exactly its job. Cost: 287.9s, 524,754 tokens, $0.1417,
phase dead.

The cookbook does warn about this at Step 1 — but only about **untracked** artifacts:

> `pytest` writes `.pytest_cache/`, which the stamped `.gitignore` does not cover […]
> so `enforce()` rolls the cache back and kills the phase.

That framing points the reader at `.gitignore`. It does not cover the case here, which
is a **tracked file rewritten in place**. No `.gitignore` edit prevents it; the only
prevention is the scout not running the command. And the prompt already says "change
nothing" — the scout ran builds and suites anyway, reporting "succeeds locally",
"fails locally with TS errors", "Reported count (local run)".

Two things kept this from being a total loss, both accidental: `scout_findings.md`
lands under `sessions/`, which is runtime and not subject to rollback, so the findings
survived the phase that produced them; and the breach was one file, so the rollback
was clean.

**Suggested:** Step 1's warning should be generalized from "the runner drops a cache
your `.gitignore` misses" to "**the scout will run the commands it is asked to
describe**, and any build artifact it overwrites — tracked or not — kills the phase
after you have paid for it." Committed binaries, generated clients, and `dist/`
directories checked into the tree are all in range.

### 3. The plural prompt worked — this part of the design is validated

Despite dying, the scout found **both** suites, each tagged with the directory it
covers, plus a CI workflow the operator had not looked at:

```
### Tests
1. `cd backend && go test ./...`     Source: .github/workflows/ci.yml:42-46, go.work:3
2. `cd frontend && npm test`         Source: frontend/package.json:22-27
3. `cd frontend && npm test -- --watchAll=false`   Source: .github/workflows/ci.yml:63-67
```

It correctly reported no lint command, correctly identified that the only typecheck is
embedded in the frontend build, and correctly found both builds. The half-coverage
trap did not catch it. Step 1's insistence on the plural is doing real work.

### 4. …but the scout returns `cd X && …`, which Step 3 says is unusable

Step 1's prompt asks for commands "as an exact argv the way it would be typed in a
terminal, and **runnable from the repo root**". Every command the scout returned was
a `cd`-prefixed shell string. Not one was repo-root-runnable, and `cd backend && go test ./...`
cannot be expressed as an argv at all.

Step 3's rule 4 anticipates the problem and gives the fix (`npm --prefix frontend test`,
`go test -C backend ./...`) — so the cookbook is not wrong, but Step 1 reliably asks
for something it does not get, and the operator does the translation by hand every
time. Verified from the repo root:

| Scout reported | Actually works from repo root |
|---|---|
| `cd backend && go test ./...` | `go test -C backend ./...` |
| `cd frontend && npm test` | `npm --prefix frontend test` |
| `cd backend && go build ./cmd/server` | `go build -C backend -o /dev/null ./cmd/server` |

For the record, plain `go test ./...` from the repo root **fails** here —
`pattern ./...: directory prefix . does not contain modules listed in go.work` — so
the directory flag is mandatory, not stylistic.

**Suggested:** either teach the Step 1 prompt the directory-flag forms directly ("if a
command needs a working directory, express it with the runner's own flag —
`--prefix`, `-C`, `--manifest-path` — not with `cd`"), or drop the repo-root demand
from Step 1 and own the translation as Step 3's job.

### 5. Headline: the two-suite case has no wiring answer, and the cookbook does not name the one that works

This is what the target was chosen to expose.

`run_tests()` calls `test(run)` and nothing else. `test()` returns exactly one
`QualityCheckResult`, which `_run` produces from exactly one `QualityCheckSpec`, which
holds exactly one argv. So **the `test` block is one command, structurally.**

The cookbook's rule (Step 3, on splitting by area):

> If you split, **`test` stays, as the aggregate**: keep it in `blocks`, have it run
> everything the repair loop must verify […] If the two suites genuinely cannot be run
> by one command, that is a finding to report at Step 7, not a rename to improvise.

In this repo the two suites genuinely cannot be run by one command. There is no
`make test`, no workspace-root script, no `just` target; CI runs them as two separate
jobs. So the rule points at nothing, and the escape hatch says *report it* — but the
operator still has to wire something into `test`, and every option is bad:

- `test` = Go only, plus a `test_frontend` block → the repair loop verifies the
  backend and ignores the frontend. This is precisely the silent half-coverage the
  design fears, arrived at by following the rules.
- `test` = frontend only → the same failure, mirrored.
- Fabricate a combined result by calling `_run` twice inside `test()` → forges a
  `QualityCheckResult` whose `command` is a lie, and Step 7 lists forged results as a
  fraud mode.

**What actually works is a fifth option the cookbook never mentions: create the
aggregate in the repo's own task runner and point `test` at that.** Added to the
justfile:

```just
test:
    go test -C backend ./...
    npm --prefix frontend test
```

then `argv=["just", "test"]`. This satisfies the rule, keeps one block covering
everything, and stays correct when a third suite is added. It is also blessed by
precedent — Step 3 already accepts `make test` putting "a shell one hop away […] as a
deliberate choice".

The catch worth stating: this **modifies the repo** to fit the factory, which is the
opposite of intake's stated direction. That is a real tension and the cookbook should
resolve it explicitly rather than leaving the operator to invent the move.

**Suggested:** add the option by name, with the caveat: "If the repo has no aggregate,
the right fix is usually to give it one — a `test` target in whatever task runner the
repo already uses — and wire `test` to that. You are adding a command the repo was
missing, not bending the repo to the factory. If you cannot add one, say so at Step 7
and name the suite the repair loop will not be verifying."

### 6. `QualityArea` cannot honestly label the aggregate the previous finding requires

```python
QualityArea = Literal["frontend", "backend"]
```

A `test` block that runs both suites is neither. The field is required, so the operator
must pick a half-truth — `area="backend"` here, with a comment admitting it.

This is the same shape as the `operation` finding from the previous session, and it was
checked the same way: `area` has **one producer and zero readers**. The only mentions
anywhere in `adws/` are `quality.py:108` writing it into the `tool_call` payload and
`quality.py:124` copying it into the result; the visualizer never reads it. So the cost
is a dishonest row in `sssf.db`, not wrong behaviour.

But it is sharper than the `operation` case. There, one of the four members always
fits. Here **no member fits**, and the block that cannot be labeled is the one the
cookbook's own rule *requires* you to build. A full-stack repo that follows Step 3
correctly is guaranteed to write a false `area`.

**Suggested:** either widen `QualityArea` in the SSSF template (a third member —
`"repo"`, `"all"` — for aggregates), or have Step 3 say plainly that an aggregate's
`area` is a label of convenience, that nothing reads it, and that `name` is where the
real distinction lives. The same "widen the template first, never edit `data_types.py`
locally" caveat applies, since `install.py --force` reverts it silently.

### 7. `intake_check.py` cannot tell a green acceptance from a red one

The acceptance run failed. Two of three blocks were red and `adw_quality.py` raised
`RuntimeError: quality failed: typecheck: … exited 2; build: `just build` exited 2`.

The checker, run against that same `--adw-id`:

```
0 defect(s), 0 note(s). 5 of 5 checks ran.
```

Exit 0. It never reads the `exit:` line that `_run` writes as the second line of every
`command.log`, and never touches `returncode` — grepping the script for
`exit:|returncode|passed` matches one docstring and nothing else.

Step 7 lists four checks, and the **first** is:

```bash
uv run adws/adw_quality.py "intake acceptance"          # must exit 0
```

The script mechanizes checks 2–4 and skips check 1, the cheapest and most basic of
them. Its closing "This is not an intake verdict" is honest about judgement calls —
count lines, deletion evidence, suite coverage — but a red acceptance is not a
judgement call. It is the one mechanical fact in Step 7 the script declines to state.

The risk is concrete: exit 0 from a tool that prints "0 defects" is exactly what an
operator in a hurry treats as a pass.

**Suggested:** add a check that reads `exit:` from each `command.log` and reports any
non-zero as a defect, worded so it reads as a fact about the repo rather than an
intake mistake — "block `typecheck` exited 2; a red block is a finding to report, not
necessarily an intake error." That keeps the script's no-verdict posture while closing
the gap.

### 8. `npm exec --prefix <dir>` resolves the binary but does not set the working directory

Step 3's rule 4 gives `npm --prefix frontend test` as the pattern for a subdirectory
command. That works: npm runs the *script* with the subdir as cwd.

The `exec` form does not generalize. Both of these resolve `tsc` out of
`frontend/node_modules` but run it with cwd at the repo root, where there is no
`tsconfig.json`:

```
npm exec --prefix frontend -- tsc --noEmit     exit 1, 0 errors reported
npx --prefix frontend tsc --noEmit             exit 1, 0 errors reported
```

Both print tsc's **help text** and exit 1. A block wired that way is a trap of the
precise kind Step 3 exists to prevent, and it is worse than the usual one: it exits
*non-zero*, so it looks like a working typecheck catching real errors, while
type-checking nothing at all. The reverse of "exits 0 without doing anything", and
invisible to every Step 7 check — `command.log` shows a plausible command and a
plausible failure.

The working form needs the project path explicitly:

```
npm exec --prefix frontend -- tsc -p frontend/tsconfig.json --noEmit    exit 2, 8 errors
```

**Suggested:** rule 4 should distinguish the two. `--prefix` with a *script*
(`npm --prefix X test`, `npm --prefix X run build`) sets the working directory;
`--prefix` with `exec`/`npx` only sets binary resolution, and the tool still needs to
be told where its config lives. The general form of the warning is already in the
cookbook — "verify it from the repo root […] not from inside the subdirectory" — this
is a case where doing that produces a *confidently wrong* result rather than an
obvious failure.

---

## Step 7 report, as the cookbook asks for it

**Acceptance run `adw_id`: `5d0b4e0c`** — `checks=1/3`, with `test` among them.

| Block | Command | Exit | Count line, copied from `command.log` |
|---|---|---|---|
| `test` | `just test` | 0 | Go: 7 packages `ok` (all `(cached)`), 9 `[no test files]`. Frontend: `Test Files 9 passed \| 1 skipped (10)`, `Tests 13 passed \| 5 skipped (18)` |
| `typecheck` | `npm exec --prefix frontend -- tsc -p frontend/tsconfig.json --noEmit` | 2 | 8 × `error TS`, all in `frontend/src/polyfills.ts` |
| `build` | `just build` | 2 | Go build passes; `npm --prefix frontend run build` fails at `tsc` with the same 8 errors |

**What `test` covers:** both suites the repo has — the Go backend
(`backend/internal/**`, `backend/pkg/middleware/**`) and the React frontend
(`frontend/src/**`). Nothing is left out.

**What it does not cover:** the 5 skipped frontend tests, which are pre-existing
app/test mismatches parked at baseline, not intake decisions. Also worth flagging:
the Go half reported `(cached)` on this run — honest, since Go invalidates on change,
but a weaker count line than a timed one.

**Block deleted:** `lint`. Proof: `frontend/package.json` declares exactly
`{dev, build, serve, test}` and no lint script; there is no eslint or golangci-lint
config anywhere in the tree; `.github/workflows/ci.yml` has no lint step. The only
lint-adjacent files are under `vendor/`, which is third-party.

**Blocks red, and why:** `typecheck` and `build`, both from one root cause —
`frontend/src/polyfills.ts` uses Node globals (`util`, `global`) and `@types/node` is
not a dependency. **Pre-existing**: the untouched upstream repo fails identically
(7 errors there vs 8 here; the two added lines are the ResizeObserver polyfill from
the baseline work). Not fixed, per Step 7: *"report it, do not fix it by choosing a
command that reports something."*

**Steps that passed clean:** Step 6 — all starter recipes present, and
`just --evaluate viz` prints `/Users/stevenmiller/.claude/skills/sssf/apps/visualizer`,
which exists. Step 2 (after narrowing) — all 5 roster models resolve live through the
repo's own `agent_pi`.

---

## Repo-truth findings (about `iotmadesimple`, not the cookbook)

Discovered in passing; worth passing to whoever owns that repo:

- **CI's frontend test step is broken.** `.github/workflows/ci.yml` runs
  `npm test -- --watchAll=false`; vitest 4 rejects `--watchAll` and the process
  crashes. A jest leftover.
- **CI's frontend job has a wrong working directory** — `./iotmadesimple/frontend`,
  a path that does not exist in the layout (the repo root *is* `iotmadesimple`).
- **`backend/server`, an 18MB compiled binary, is committed.** This is what killed
  the scout phase.
- **The flat `backend/api/*.pb.go` files were strays** that broke three packages at
  setup; every `.proto` declares the per-service subdir layout.

## Corrected from the prep notes

The baseline notes recorded `npm test` = `vitest` as a watch-mode trap that would hang
a non-interactive gate. **That was wrong** — vitest 4 detects a non-TTY stdout and
runs once, exiting 0 in ~5s. Measured, not assumed, and corrected in
`scratchpad/BASELINE.md`. The real frontend trap was in CI, above.

## Postscript — finding 4's fix, verified by execution

Five of the seven fixes made in response to this audit were documentation-only and so
were unverified by execution. The highest-value one to check was finding 4's: the new
Step 1 clause that forbids `cd X && …` and names the directory-flag forms instead.
Re-ran Step 1 against the same target, same scout, new prompt. Run `9d693b4f`,
160.3s, 714,129 tokens, $0.1823.

**The clause works.** Every command returned is one argv, runnable from the repo root.
Not one `cd`.

### Controlling for contamination

The obvious trap: this target has already been through intake, and commit `4a33a7e`
wrote a `justfile` with `go test -C backend ./...` and `npm --prefix frontend test`
in it — the exact argv under test. A scout reading that file reports our own writing
back to us, and `just test` proves nothing.

The control is `.github/workflows/ci.yml`, which is baseline-only (`git log --
.github/workflows/ci.yml` → `be3c532` alone). It expresses working directories with
GitHub Actions' `defaults.run.working-directory` and bare commands, so the scout had to
translate rather than transcribe:

| CI, as written (not root-runnable) | Scout reported |
|---|---|
| `go test ./...` @ `working-directory: ./iotmadesimple/backend` | `go test -C backend ./...` |
| `npm test -- --watchAll=false` @ `./iotmadesimple/frontend` | `npm --prefix frontend test -- --watchAll=false` |
| `go build ./cmd/server` | `go build -C backend ./cmd/server` |
| `npm run build` | `npm --prefix frontend run build` |

It also dropped CI's stale `iotmadesimple/` path segment (see the repo-truth findings)
rather than carrying it into the flag, which is judgement about the real layout and not
mechanical substitution.

Claims verified as facts, from the repo root, per Step 3:

- `go test -C backend ./...` → exit 0, 7 packages `ok`, 9 `[no test files]`
- `npm --prefix frontend test` → exit 0, `13 passed | 5 skipped (18)`, matching the
  scout's reported count exactly
- `npm --prefix frontend test -- --watchAll=false` → **exit 1**, vitest CAC option
  parse error. The scout reported this command as broken and was right; it is CI's,
  not one to wire.

### The tracked-binary carve-out held

Step 1's pre-flight (`git ls-files | xargs file | grep -i executable`) fires on this
repo — `backend/server`, 17M Mach-O, tracked. Per the cookbook the prompt got an
explicit "do NOT run any build command; this repo commits a build artifact" clause.
The scout reported all four build commands from the manifests, ran none of them, and
the phase passed with a clean change-set. That is the same repo, the same scout, and
the same prompt shape that cost 288s and $0.14 to a `PermissionBreach` in finding 2 —
the difference is one sentence.

### New finding — re-running an intake step on an intaken repo reads back your own work

Not a cookbook defect, but a trap for anyone verifying intake changes this way. Once
Step 3 has wired `quality.py` and (in the two-suite case) added a task-runner target,
the repo *contains* the answers Step 1 is being asked to derive. Any re-run must name
which of its sources predate the intake, or it measures nothing. Here that was one
file, established with `git log -- <path>`.

## Artifacts

- Target repo: `scratchpad/dogfood-iotmadesimple`, commits `be3c532` (baseline) and
  `4a33a7e` (intake). Tree clean.
- Baseline record: `scratchpad/BASELINE.md`
- Runs: `e7b78266` (smoke, green), `19fd7b8e` (Step 1 scout, PermissionBreach),
  `5d0b4e0c` (acceptance, `checks=1/3`), `9d693b4f` (Step 1 re-run for the postscript,
  green)
- Total spend across the dogfood: ~$0.16, ~589k tokens; the postscript re-run added
  $0.18 and 714k more.
