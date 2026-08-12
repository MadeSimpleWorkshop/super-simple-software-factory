# Intake

Adapt a freshly stamped factory to **this** repo. `/sssf install` copies the machinery; intake is what makes it true about your codebase.

Run it once per repo, after the post-install smoke test is green, and before you launch any chain that verifies anything.

## Why this is hand-walked and not an ADW

Discovery is an agent's job and step 1 below hands it to one. The rest is not:

- **No agent may write the grader.** `defaults.protected_files` covers `adws/adw_modules/`, `adws/adw_sssf_config/`, and `adws/adw_*.py`, because an agent must not edit the machinery that decides whether its own work passed. An intake *agent* that could write `quality.py` would be doing exactly that.
- **The charter carves it out.** "Anything you can teach an agent to do here, teach it — the exception is building the system that builds the system." Intake is that exception.
- **The judgement is the work.** Every step below is "is this command real, in *this* repo?" — a question answered by running the command and reading what it printed. A script can run a command; it cannot decide that `0 collected` means the scout pointed at the wrong package. What would amortize across repos is the checklist, and this file is the checklist.

**What does not justify it:** `protected_files` is a constraint on *agents*, enforced in `permissions.py` around agent calls only (`agents.py` is its only caller). A `kind="code"` phase never passes through it, so an `adw_intake.py` writing `quality.py` from Python would breach nothing. If you ever reach for that script, this is not the rule standing in your way — the three reasons above are.

## Step 1 — Discover, through the scout

**You do not go read the application yourself.** The orchestrator's posture holds during intake: the agentic layer is yours, the application layer belongs to the agents. The scout chain is already stamped and was already exercised by `just demo`, so use it.

```bash
uv run adws/adw_scout.py "Report how this repo is built and verified, and change nothing.
Read the build/package manifests, the CI workflow files, and any existing task runner.
Report, each as an exact argv the way it would be typed in a terminal, and runnable
from the repo root:
  1. every test command, and the count each one reports
  2. every lint command
  3. every typecheck command
  4. every build command
This repo may have more than one of any of these — one per language, package, or
workspace member. List them ALL, each tagged with the directory or package it covers.
If a task runner or CI job runs several in sequence, report both that aggregate command
and the individual commands it wraps. Say plainly if there is NO single command that
runs them all.
Never write `cd somewhere && ...`. If a command only works from a subdirectory, express
that with the runner's own directory flag — `npm --prefix web test`, `go test -C api ./...`,
`cargo test --manifest-path core/Cargo.toml`, `uv run --directory api pytest -q` — so the
result is one argv runnable from the repo root.
For each: name the file you read it from, and say plainly if the repo has no such command.
Also report: where source lives, where tests live, where docs live, and whether a
conventions doc exists (CLAUDE.md, CONTRIBUTING.md, AGENTS.md, or similar)."
```

**The plural is the point.** A Python service with a JS frontend has two test commands, and a prompt that asks for "the test command" gets one of them — after which every downstream check passes on a factory that verifies half the repo. Nothing in Step 7 can catch that: a `test` block carrying only the backend suite produces a real count line, a real `command.log`, and a green `checks=N/N`. The deletion-evidence rule covers commands the repo *lacks*, not halves it has. Silent half-coverage is the one intake failure that leaves no trace, so it has to be caught here, in the question.

**Prefer what CI runs.** Where a repo has both an aggregate (`make test`, `npm test` at the workspace root, a CI job) and the underlying per-package commands, wire the aggregate: it is the definition of "verified" this repo already agreed on, it stays correct when someone adds a third package, and it keeps one `test` block covering everything the repair loop needs. Wire the individual commands only when the aggregate cannot be run headlessly or hides which suite failed. Note that `make test` puts a shell one hop away — `make` runs each recipe line through `sh` — which is fine as a deliberate choice and is not what the no-shell rule in Step 3 is aimed at; what that rule forbids is *you* adding a shell to smuggle in `||` or `&&`.

**Ask for the count, do not ask it to run the suite — and expect the scout to run it anyway.** The prompt above wants "how many tests it runs" out of a manifest or a CI log. The scout is `writes: []`, so *anything* a command it runs leaves behind is a permission breach that kills the phase after you have paid for it. Both halves of the change-set catch it, and they fail differently:

- **A new untracked file.** `snapshot()` counts untracked paths via `git ls-files --others --exclude-standard`, so any cache the runner drops is a path the scout introduced. `pytest` writes `.pytest_cache/`, which the stamped `.gitignore` does not cover — it carries `__pycache__/` and `*.pyc` and nothing else. Fixable in advance by adding the cache paths to `.gitignore`.
- **A tracked file rewritten in place.** No `.gitignore` edit prevents this one. A repo that commits its build output — a compiled binary, a generated client, a checked-in `dist/` — hands the scout a live mine: asked to report the build command, it runs `go build ./cmd/server`, the tracked binary's bytes change, and `enforce()` rolls it back and kills the phase. Observed cost in one real run: 288s and 524k tokens spent before the breach, on a repo with an 18MB `backend/server` committed.

So before Step 1, look for build artifacts under version control — `git ls-files | xargs file | grep -i executable` is a blunt first pass — and either accept the risk or tell the scout in the prompt not to run builds. Intake's very first command failing looks like a permissions bug rather than the byproduct it is. `just demo` never surfaced this because the demo scout never ran a suite or a build.

The findings usually survive the breach: `scout_findings.md` lands under `sessions/`, which is runtime, not the repo, so a rolled-back phase does not take the report with it. Read it anyway before deciding to re-run — you may already have what you needed. If a count really can only come from a run, run it yourself in a terminal at Step 3, which is where it belongs.

Read the scout's `envelope.json` and its `context_handoff/` findings. **Treat every command it reports as a claim, not a fact** — step 3 is where claims become facts.

The two postures do not conflict: you verify by *running* the commands, not by reading the application. A scout that missed the real test runner, named a subpackage's command, or invented one is caught by the count line it produces in your terminal, which is evidence you can gather without opening a source file. The one thing you do read yourself is the manifest a claim came from — `package.json`, `pyproject.toml`, the CI workflow — because a deletion has to be justified against a file, not against silence.

## Step 2 — Make the roster runnable here

**Start with what pi actually has, not with what the roster asks for.**

```bash
pi --list-models 2>&1 | head -20
```

If that prints one provider, you are on subscription auth — a Codex or Claude plan, credentials in `~/.pi/agent/auth.json`, no `~/.pi/agent/models.json` at all — and **the whole of the key discussion below does not apply to you.** The starter roster names `google/`, `fireworks/` and `openai/` model ids; on a single-provider catalog **none of the four resolve**, and there is no key you could set to change that. Skip to narrowing: set `defaults.model` to a model you have, delete the per-agent `model:` overrides or repoint them, and go. `.env` stays empty. This is the ordinary case on a subscription plan, not a degraded one.

The failure mode is at least the good one — `agents.validate()` resolves models at startup, so an unrunnable roster dies immediately and by name rather than mid-chain.

The rest of this step is for a catalog with real API-key providers in it.

The smoke test only exercises the scout, so it passes on one provider's key. The stamped roster does not run on one:

```bash
grep -n "name:\|model:" adws/adw_sssf_config/sssf.config.yaml
```

Grep both keys. An agent with no `model:` line inherits `defaults.model`, and a grep for `model:` alone shows you four lines and three providers while silently omitting the two agents riding the default — enough to make you delete the wrong override.

The starter roster spreads across three providers and needs three keys. **The provider segment of a model id is not the key name** — `.env.sample` carries the real mapping, and pi resolves which key serves which provider through `~/.pi/agent/models.json`:

```
google/gemini-3.6-flash                      served via openrouter -> OPENROUTER_API_KEY
fireworks/accounts/fireworks/models/kimi-k3  fireworks             -> FIREWORKS_API_KEY
openai/gpt-5.6-terra, openai/gpt-5.6-luna    openai                -> OPENAI_API_KEY
```

**A missing key and an unregistered model fail at different times.** `agents.validate()` resolves every model against pi's merged catalog — `agent_pi.resolve_model()` raises `model pattern ... not found in pi --list-models`, and the run dies at startup before anything spawns. Reachability is never checked, so a *missing key* survives validation and detonates at the phase that first needs it, typically the planner, on your first real chain.

The catch is the word "every": `validate(cfg, REQUIRED_AGENTS)` walks only the agents that ADW declares required, and the list is often short — `adw_quality.py` declares none at all. An agent absent from that list gets no startup check, so a model that does not resolve fails as late as a missing key does. Confirm the whole roster yourself against `pi --list-models`, not just the agents the next chain happens to require.

```bash
pi --list-models 2>&1 | grep -i "<the model you are checking>"
```

**Keep the `2>&1`.** pi 0.73.x prints the catalog table on **stderr**, so piping stdout alone finds nothing for every model in the roster and reads as "none of them are registered" at exactly the moment you were told to check by hand. (`agent_pi._pi_catalog()` already reads whichever stream carried the table; only your terminal needs the redirect.)

Then prove the keys, because nothing else will. Model resolution is checked at startup; **reachability never is**, and Step 7's acceptance spawns no agent at all — `adw_quality.py` runs subprocesses, not providers — so a wrong or absent key survives the entire intake and detonates on the first real chain. One cheap call per distinct provider closes it:

```bash
uv run adws/adw_prompt.py --agent planner "Reply with the single word: ok"
```

Either set every key the roster names, or narrow the roster to providers you have (`update_config.md`) — setting `defaults.model` and deleting the per-agent overrides runs the whole roster on one key. Do it now, not at the first failed run.

## Step 3 — Wire `quality.py`

This is the step intake exists for. `adws/adw_modules/quality.py` ships `test`, `lint`, `typecheck`, and `build` as `_placeholder(name)` — an `echo` that exits 0 and announces it is fake. They are placeholders on purpose: a wrong-but-plausible command that silently passes is worse than one that says so out loud.

### Run first, write second

**No argv gets written into `quality.py` until you have run it yourself and read what it printed.** A command that exits 0 is not evidence — `go test ./...` exits 0 with no test files, a linter exits 0 matching nothing, a monorepo subdir tests a package nobody changed.

For each block, in a terminal, from the repo root:

```bash
<the argv the scout reported>; echo "exit: $?"
```

Keep the runner's own count line — `12 passed`, `34 files checked`. That number is the evidence that the command does what its name says. A test command that reports zero tests is a placeholder wearing a costume; go find the real one.

### Then write it

```python
def test(run) -> QualityCheckResult:
    """Run the project's test suite. The highest-value block to wire up first."""
    return _run(QualityCheckSpec(
        name="test",
        area="backend",
        operation="test",
        argv=["uv", "run", "pytest", "-q"],   # 142 passed, from pyproject.toml
        timeout_seconds=600,
    ), run)
```

The argv is the edit. In the ordinary case `name`, `area`, and `operation` all stay as they ship — `area` and a block split are the exceptions, below. Leave no `# was _placeholder(...)` breadcrumb either: Step 7 looks for that name, and a comment carrying it reads as an unwired block.

**`area` is the exception, and this is the moment to set it.** It ships `"backend"` on all four blocks, and `QualityArea` in `data_types.py` allows `"frontend"` and `"repo"` as well. A frontend-only repo that leaves the default bakes a wrong label into every trace row it will ever write.

**`"repo"` is for a block that spans the other two** — the aggregate `test` block below is the usual one. It is there because that block is mandatory in a full-stack repo and the two-member version of this type had no honest label for it. Use it only when a block genuinely covers more than one area; a block that runs one suite should still say which. Like `operation`, nothing reads the field — one producer in `quality.py`, zero consumers, and the visualizer never looks at it — so the stake is whether a later `sssf.db` query tells the truth, not whether anything breaks.

**Splitting a block by area is the one case where `name` moves, and `test` is not free to move with it.** In a split repo a block per area — `test_web`, `test_api` — beats one block wearing a label that is half true. But `run_tests()` resolves the test block by *function name*: it calls `test(run)`, nothing else, and that is the only quality entry point `adw_simple_sdlc.py` uses. So a split that renames `test` away breaks the repair loop with `NameError`, and a split that leaves `test` as one of the two halves gives the repair loop one suite while the other runs only in a quality phase. If you split, **`test` stays, as the aggregate**: keep it in `blocks`, have it run everything the repair loop must verify, and let the per-area blocks sit beside it for the trace labels.

**If the repo has no aggregate command, give it one — this is the case that catches people.** A full-stack repo whose suites are `go test -C backend ./...` and `npm --prefix frontend test`, with no `make test`, no workspace-root script and CI running the two as separate jobs, has nothing for `test` to point at. `test()` returns one `QualityCheckResult` from one `QualityCheckSpec` from one argv — the block is one command, structurally — so every option except one is bad:

| Option | What it costs |
|---|---|
| `test` = backend only, `test_frontend` beside it | The repair loop verifies the backend and ignores the frontend. **This is the silent half-coverage the design fears, reached by following the rules.** |
| `test` = frontend only | The same, mirrored. |
| Call `_run` twice inside `test()` and merge | Forges a `QualityCheckResult` whose `command` is a lie. Step 7 lists forged results as a fraud mode. |
| **Add a `test` target to the repo's own task runner and wire `test` to that** | One extra recipe in a file the repo already has. |

Take the last one:

```just
test:
    go test -C backend ./...
    npm --prefix frontend test
```

then `argv=["just", "test"]`. One block covers everything, the repair loop verifies the whole repo, and it stays correct when someone adds a third suite. Same shape as the `make test` case above: a task runner in position zero is a deliberate choice, not the shell smuggling the no-shell rule forbids.

Be honest that this **changes the repo to fit the factory**, which is the opposite of intake's usual direction. It is justified narrowly: you are adding a command the repo was missing — one CI already implies by running both jobs — not reshaping the repo around the factory's preferences. Say in the recipe's comment why it exists, or the next person will delete it as redundant. And if you genuinely cannot add one, *then* it is a finding to report at Step 7, naming the suite the repair loop will not be verifying — not a rename to improvise.

Two more consequences of `name` follow from where the evidence lands. The artifact directory is `{seq:02d}_{name}` within a single phase, so **two blocks sharing a `name` overwrite each other's `command.log`** — the second wins, `checks=N/N` still reads green, and only the directory count in Step 7 shows the loss. `operation` is the other half of the label, and it works differently: it is a four-value `Literal` in `data_types.py` — `lint | typecheck | build | test` — that pydantic validates and **nothing else reads**. It rides into the `tool_call` payload and stops there; no ADW branches on it and the visualizer never looks at it. So the ordinary case is to leave it alone, but for a block outside the stamped four the question is real, and it is only ever "which of these four would make a later query over `sssf.db` honest?" — not "what is this check called". An http probe that must answer, or a browser suite, is a *test*: an assertion about the system that passes or fails. Neither is a build, and `name` and `area` already carry the finer distinction. Reach for a fifth member only by widening the enum in the SSSF template first, because `data_types.py` is protected machinery and `install.py --force` reverts a local edit to it silently.

Two rules are the file's own banner; the last two are the ones the banner cannot see:

1. **An argv list, never a shell string.** No quoting bugs, no injection. Note what this rule is *not*: `argv=["bash", "-lc", "pytest -q || true"]` satisfies it textually and defeats it entirely. The first token must be the runner itself. A shell in position zero means you are back to a shell string with extra steps, and `|| true` is how a suite goes green forever.
2. **Bare binary names.** These blocks inherit the operator's environment (`utils.operator_env`), so `bun`, `uv`, `pytest` resolve exactly as they do in their terminal. An absolute path bakes your machine into the trace.
3. **Set `timeout_seconds` on every block you wire.** Only `test` ships with the field; `lint`, `typecheck`, and `build` inherit the default of **120 seconds** (`QualityCheckSpec` in `data_types.py`), and a timeout lands as `returncode = 124`. `tsc --noEmit` and a real build blow 120s on any sizeable monorepo. The budget is **per invocation**, so size it against one measured run and leave headroom for a cold cache — not against the number of times the block will run. (A timeout does announce itself: `_run` appends `Timed out after {N}s.` to stderr, which rides `output_tail` into the envelope, so the builder sees the cause. What it does not tell you is that the number was too small for a machine slower than yours.) Worth knowing separately, because it is wall-clock and API spend rather than a timeout concern: `adw_simple_sdlc.py` has `MAX_FIX_LOOPS = 3` *plus* a `retest` phase after a revision, so the test block can run **four times** in a single chain.
4. **Every block runs from the repo root.** `_run` passes `cwd=run.repo_root` and `QualityCheckSpec` has no `cwd` field, so there is nowhere to say otherwise. This bites a split repo: the natural frontend command is `cd frontend && npm test`, which is a shell string and inexpressible as an argv. Use the runner's own directory flag — `npm --prefix frontend test`, `uv run --directory api pytest -q`, `cargo test --manifest-path core/Cargo.toml`, `go test -C backend ./...` — and verify it from the repo root in Step 3's terminal run, not from inside the subdirectory. A command verified in `frontend/` and wired bare will test the wrong package or fail outright.

   **A directory flag does not always set the working directory, and the difference is silent.** `npm --prefix frontend test` runs a *script*, and npm gives the script `frontend/` as its cwd — that works. `npm exec --prefix frontend -- tsc --noEmit` and `npx --prefix frontend tsc --noEmit` do not: `--prefix` there governs only where the binary is resolved from, and the tool still runs at the repo root, where there is no `tsconfig.json`. Both print tsc's help and **exit 1**. Wired into a block that is worse than a fake pass — it is a fake *failure*: the log shows a plausible command and a plausible non-zero exit, so it reads as a working typecheck catching real errors while it type-checks nothing. No Step 7 check can see it. Point the tool at its own config explicitly:

   ```
   npm exec --prefix frontend -- tsc -p frontend/tsconfig.json --noEmit
   ```

   The general rule: after running the command from the repo root, check that the output *names the files you expected it to check*. An exit code alone cannot tell a real failure from a tool that never found your project.

### Wired or deleted — there is no third state

A block the repo has no command for gets **deleted**, and deletion is a paired edit:

```python
def build(run) -> QualityCheckResult:      # 1. delete the function
    ...

blocks: list[Callable] = [                 # 2. AND its entry in run_quality()
    test,
    lint,
    typecheck,
    build,                                 # <- remove this line too
]
```

Do both or neither. Delete the function alone and the next quality run dies with `NameError`. Leave a placeholder alone and `run_quality()` reports 4/4 green with frauds standing next to real passes — the placeholder still shouts `PLACEHOLDER test:` into its own `command.log`, but the summary line that everyone actually reads no longer distinguishes it from a real pass.

**`test` is the one block you may not delete.** The other three run only in a quality phase. `test` runs in the repair loop: `adw_simple_sdlc.py` calls `quality.run_tests()` — which is the `test` block *alone*, not `run_quality()` — once per fix iteration and again in `retest`. A deleted or fake `test` block does not just weaken acceptance; it makes the builder's repair loop verify nothing, three times, and then declare success. If this repo genuinely has no test command, that is the headline finding of intake, not a row in a table.

### Four blocks is a floor, not a ceiling

The stamped four are the checks nearly every repo has. A repo that verifies itself more thoroughly should say so, and adding a block is ordinary intake work: write the function, run its command first like any other, and decide where it belongs. Browser end-to-end suites, coverage floors, mutation scores, a contract test against a running service, an http probe that the thing actually boots — all of these are legitimate blocks, and a factory that pretends they do not exist is verifying less than the repo does.

**But `blocks` is a latency budget, not a completeness list.** Everything in `run_quality()`'s `blocks` also runs in the repair loop, up to four times per chain. Put an instrumented coverage run or a browser suite in there and every fix iteration pays for it, which is how a chain that should take ten minutes takes an hour and burns its token budget waiting. The rule that falls out:

- **In `blocks`:** the fast, deterministic checks a builder needs in order to repair — the suite, the linter, the typechecker, the build. These answer "is the code broken?" and they answer it in seconds.
- **In a dedicated phase:** anything slow, anything that needs a server or a browser, anything measuring a *floor* rather than a fact. These answer "is the change good enough to ship?", which is a question worth asking once, not four times.

A repo splitting its suite this way ends up with a fast `test` block wired into `blocks` and a separate `coverage` block — same runner, coverage instrumentation off in one and on in the other — invoked from a quality-and-commit chain instead. The docstring on the fast one should say *why* it skips the instrumentation, or the next person will "fix" the inconsistency and quietly quadruple the repair loop's cost.

Wire the extra blocks after the four, once the four are green. They are the part most likely to need a second pass, and you do not want their failures tangled with the basic wiring.

### Do not make this config-driven

The temptation at this step is a `quality:` section in `sssf.config.yaml` that `quality.py` interprets. That is hard rule 11's config-driven mini-interpreter, and it is off limits. Commands stay as argv lists in Python, where they are read by anyone who can read Python and nobody has to learn a notation first.

`gates.tests_pass("<command>")` is the one gate that carries a command, and it takes a shell string. Reach for it only for a one-off check at a specific call site; the suite belongs in `quality.py`.

## Step 4 — Ground the write boundaries

`writes:` in `adws/adw_sssf_config/sssf.config.yaml` names the paths each agent may touch **in this repo**, enforced after every call by `permissions.py`. The starter values are guesses about a repo that did not exist yet:

| Agent | Ships as | Check |
|---|---|---|
| planner | `specs/` | Does this repo put specs somewhere else? |
| documenter | `app_docs/`, `docs/`, `**/*.md`, `*.md` | Where do write-ups actually belong? |
| builder | (no key — unrestricted) | Usually right. Narrow only if part of the repo is generated. |
| scout, reviewer | `writes: []` | Leave them. Both hold `bash` and `write` — the tool list was never the guarantee; `permissions.py` is, by diffing the tree after every call and rolling back what the agent introduced. |

**Retargeting the documenter is a five-file edit, not a one-line one.** `app_docs/` is also hardcoded in a `DOCUMENT_NOTES` constant in **both** `adws/adw_simple_sdlc.py` and `adws/adw_document.py`, and in the documenter's `system.md` and `user.md` — including the `## Report` JSON example, which is one leg of the output-contract triad. Change `writes:` alone and the documenter is instructed to write where it is no longer permitted: `permissions.py` rolls the file back and kills the phase.

Trust the grep below over this list, and over your memory of it.

```bash
grep -rn "app_docs" adws/
```

**A directory needs its trailing slash.** `permissions._matches` treats a pattern ending in `/` as a prefix and a pattern without one as an *exact path*, with globs in between. So `writes: [docs/specs]` grants exactly the file or directory entry `docs/specs` and nothing beneath it, while `writes: [docs/specs/]` grants the tree. The failure is invisible here and lands later: the planner writes `docs/specs/plan.md`, `permissions.py` sees a path it never granted, rolls it back and kills the phase — on your first real chain, because nothing in Step 7 exercises `writes:` at all.

Then add this repo's own no-go paths to `defaults.protected_files`. The starter list protects the factory from its agents; it knows nothing about what else in your repo must not be casually rewritten.

**Start with the graders, and look for them in every format.** The starter list protects the machinery that decides whether an agent's work passed. This repo has its own, and they are rarely all in one place: the CI workflow, the file holding the coverage thresholds, the lint rules, the typechecker's strictness settings, the manifest whose script names every quality block invokes. An agent that can edit any of those can make a failing change pass without changing the change.

The category is wider than "config files", and the widest case is the one people miss: **a stored expected-output is a grader.** A visual-regression baseline is a grader stored as a PNG. A snapshot test's `.snap` file is a grader stored as text. An approved-output fixture is a grader stored as JSON. An agent that can rewrite one of those makes any regression pass by re-recording what "expected" means — the same move as loosening a coverage threshold, and much harder to catch in review, because the diff looks like a binary blob or a wall of generated text rather than a weakened rule. Updating a baseline is an engineer's decision taken with eyes on the image; put those paths in `protected_files` and re-record them by hand.

**Protect what an agent must never *need* to touch — not merely what you would rather it left alone.** The builder has no `writes:` key, so `protected_files` is the one thing that binds it, and a path the builder legitimately mutates does not become safe by being listed; it becomes a breach. Lockfiles are the trap: protect `package-lock.json` or `uv.lock` and every dependency-adding task dies mid-chain, after the builder has already spent its tokens — and it dies badly, because `_roll_back` restores the lockfile with `git checkout` while gitignored `node_modules/` keeps the install, leaving a tree that is inconsistent as well as red. Migrations are the same shape: any schema-touching feature needs one. Both belong in **review**, where a human reads the diff, not in `protected_files`, where the phase just fails. Good candidates are the paths no task should ever legitimately produce — vendored trees, generated clients regenerated by a separate command, CI workflow files, and anything whose provenance is a tool rather than an author.

**Two things `protected_files` cannot do.** Both are visible in `permissions.permitted()`, which answers in a fixed order — session runtime, then the agent's own `writes:`, then `protected_files`:

- **An agent's `writes:` outranks it.** Naming a path is what unlocks a protected one; that is deliberate, and it means protection is only as narrow as the widest grant in the roster. The documenter holds `**/*.md`, so **no `protected_files` entry can keep it out of any Markdown file in the repo** — adding `docs/generated/` to the list does nothing while `docs/` and `**/*.md` are both granted. If a Markdown tree must be off limits, narrow the documenter's `writes:` instead. There is no other lever.
- **It cannot protect anything your `.gitignore` covers.** `snapshot()` is built from `git diff HEAD` and `git ls-files --others --exclude-standard`, so an ignored path never enters the change-set and no write to it is ever seen — not by `protected_files`, not by `writes: []`. `.env` is ignored by the stamped `.gitignore`; so is your build output. A "read-only" agent can rewrite either, and the phase will pass. Listing them changes nothing; keep secrets out of reach some other way.

Do add `adws/adw_data/prompt_engineering/` and `adws/adw_data/harness_engineering/` to the list if your `sssf.config.yaml` predates them being there. They are tracked repo files holding every agent's system and user prompt, and an agent that can rewrite its reviewer's prompt is grading itself.

## Step 5 — Point the prompts at this repo's conventions

If the scout found a conventions doc, name it in the system prompts of the agents that must respect it — `adws/adw_data/prompt_engineering/{planner,builder,reviewer,documenter,scout}/system.md`:

```markdown
- This repo's conventions are in `CLAUDE.md`. Read it before you plan; it outranks your defaults.
```

That is **grounding, not rubric-writing**: you are pointing agents at a fact that already exists. Rewriting plan-quality standards or reviewer standards is not intake work — you have no traces yet, so any retuning is a guess. Do it after real runs, from what the traces show (`update_config.md`).

**Expect this step to be bigger than one line, and do not mistake its size for rubric-writing.** A repo that has written its conventions down usually has several documents doing different jobs, and the agents need the hierarchy, not just the filenames: which document is *binding*, which fixes the domain vocabulary, which records decisions already taken and must not be silently reopened, and which is the short version for someone in a hurry. A thorough grounding pass triples the length of a system prompt, and all of it is still grounding — restating what the repo already decided so an agent does not have to rediscover it, or worse, invent a plausible alternative.

The line between the two is **where the standard came from**, not how much you wrote. Telling the reviewer that `docs/coding-standards.md` is binding and that this repo treats `any` as a review-blocking defect is grounding, because the repo said so first. Deciding on your own that the reviewer should weigh naming over test coverage is a rubric, and you have no traces to justify it. Quote the repo; do not legislate for it.

Not every agent needs the same grounding. The scout needs to know where things live and what the vocabulary is; the planner and builder need the binding contract and the constraints that are non-negotiable; the reviewer needs the specific defects this repo has decided it will not ship; the documenter needs the vocabulary and where write-ups belong. Give each one what its job requires and nothing more — a system prompt padded with context an agent never uses is cost on every single call.

## Step 6 — Confirm the recipes exist

`install.py` skips any file that already exists, so a repo that already had a `justfile` never received the starter recipes — and the cookbooks tell the orchestrator to run them.

```bash
just --list
```

`demo`, `sessions`, `phases`, `tail`, `procs`, and `obs` should be there. If they are not, merge `templates/justfile` from the skill into your existing one by hand. (`just rosters` and `just kill` are not in the starter set — `run_adw.md` mentions them, and they live on the example branch.)

Two things this check does not tell you. `just` may simply not be installed — a Makefile shop plausibly lacks it, and `command not found` here is a note for the engineer, not a failure of intake. And a name is not a body: a repo that already had a `justfile` with its own `demo` recipe passes this check while `just demo` does something entirely unrelated. If the justfile was pre-existing, read the recipes you are about to tell people to run.

**`obs` is the one recipe whose body depends on where the skill lives**, so give it a real test rather than a name check:

```bash
just --evaluate viz     # must print a directory that exists
```

The visualizer ships with the *skill*, not with the repo, so a project-scoped install puts it under `.claude/skills/` and a user-scoped one under `~/.claude/skills/`. The starter recipe resolves both and falls back to `SSSF_VIZ`, but a justfile stamped before that fix hardcodes the project path — which works in the repo the skill was first written in and is broken in every repo since, because the second install onward is normally user-scoped. If `viz` is not defined at all, that justfile predates the fix: take the `viz` assignment and the `obs` recipe from `templates/justfile`.

## Step 7 — Acceptance: prove it, do not claim it

Intake is done when **code says so**, not when you say so. Three checks, all cheap:

```bash
uv run adws/adw_quality.py "intake acceptance"          # must exit 0
grep -n "_placeholder" adws/adw_modules/quality.py      # only the banner and the `def` may match

Q=adws/adw_data/sessions/<adw_id>/context_handoff/quality
ls $Q                                                   # must list ONE dir per block in run_quality()
grep -l '^\$ .*PLACEHOLDER' $Q/*/command.log            # must print nothing, exit 1
```

Read that last one by its **output**, not its exit code alone. Printing nothing at exit 1 is the pass. Printing a path at exit 0 names a block that is still a placeholder. And a shell complaint — `no matches found` under zsh, `No such file or directory` at exit 2 under bash — means the glob matched no logs at all, which is the whole-run-missing case that `ls` is there to catch first.

**Use a fresh `adw_id` for the acceptance run.** The command above mints one, so the naive flow is safe — but joining an existing session with `--adw-id` is an encouraged habit elsewhere, and here it poisons the check. Artifact directories are keyed `{seq}_{name}` and a joined session continues the sequence, so the pre-wiring run's `PLACEHOLDER` logs still sit under the same `$Q`: the grep matches and `ls` over-counts, and a correctly wired file reads as fraud.

**Assert on the lines, not on a number.** The obvious check is a count, and a count is wrong twice over. `argv = _placeholder("test")` — one space — reads 0 for the call-site form `argv=_placeholder(` while all four fakes still run. And after honest wiring `_placeholder` is dead code, so an operator who tidies it away leaves a perfectly wired file that reads 1 where a rule would demand 2. Use `-n` and look: the only surviving mentions may be the file's banner and `_placeholder`'s own `def`. **A match on an `argv=` line is the failure**, whatever the total is. (A fresh stamp shows six lines, four of them `argv=`.)

**The mechanical half of this step is a script, and it should be.** `scripts/intake_check.py` in the skill runs the checks above the way they ought to be run rather than the way they are easy to type: `_placeholder` through the syntax tree, so the banner and the `def` are invisible and no spelling of a call site hides; argv position zero against a shell list and against absolute paths; `test` defined *and* present in `blocks`; one artifact directory per block under one sequence number; **the `exit:` line of every `command.log`**, so a red block is named rather than left for you to spot among the green ones — with 124 and 127 called out as a timeout and a missing binary rather than as test failures; and every roster model resolved through the repo's own `agent_pi`, which `validate()` only does for the agents an ADW declares required.

```bash
uv run <skill>/scripts/intake_check.py --adw-id <the acceptance run>
```

It is read-only, and it takes nothing away from this step. It does not parse a count line, does not judge whether a deleted block was honestly deleted, and does not print a bare `PASS` — it ends by naming what it could not check, because that is where intake actually turns. **Exit 0 from it is not a passed intake.** It means the facts a machine can establish are established, and every judgement in this step is still yours to make. The `--adw-id` is required rather than guessed for the same reason: any chain with a quality phase writes to `sessions/*/context_handoff/quality/`, and only you know which run was the acceptance run.

**The template's layout is not the stamped layout, so `diff` against it lies by default.** Four of `install.py`'s six copy targets land somewhere other than their template path:

```
templates/prompt_engineering/   ->  adws/adw_data/prompt_engineering/
templates/harness_engineering/  ->  adws/adw_data/harness_engineering/
templates/sssf.config.yaml      ->  adws/adw_sssf_config/sssf.config.yaml
templates/env.sample            ->  .env.sample
templates/adws/                 ->  adws/            (unchanged)
templates/justfile              ->  justfile         (unchanged)
```

So the intuitive comparison — mirror the repo path under the skill's `templates/` — points at nothing for four of the six, and `diff` answers by exiting **2** with no output. Piped into `grep -c`, that reads as *zero differences*: a file you never opened, reported as identical to a file that was never there. Check the exit code, or `ls` both sides first. This is the same failure as the one below, wearing a different tool.

**Look at the run's output, not only at its source.** `ls` first, `grep` second, and in that order for a reason. Every grep here reports an *absence*, and an absence has two causes: the thing is genuinely gone, or you looked somewhere that does not exist. The older form of this check, `grep -rl PLACEHOLDER $Q`, could not tell them apart at all — over a missing directory it prints nothing and exits **2**, which reads exactly like success, while the absence it is really reporting is the absence of the whole run. Globbing to `$Q/*/command.log` at least makes the empty case noisy, but noise is not a gate. `ls` is what turns it into a visible failure, and it is also the only check in this step that catches a forged `run_quality()` — one artifact directory per block, or the blocks did not run.

Then the grep, and **match the command, not the output.** `_run` writes `command.log` with the invocation as its first line — `$ {shlex.join(argv)}` — and the captured stdout and stderr below it. `_placeholder` echoes the literal string `PLACEHOLDER {name}: edit adws/adw_modules/quality.py...`, so a placeholder that actually executed puts that word on the `$` line however its call site was spelled. This is what makes whitespace tricks pointless — it is not proof of honesty. Two rewrites still walk past it: `argv=["true"]`, and editing the echoed string in `quality.py` itself.

Anchoring to `^\$ ` and to `command.log` is what keeps the check honest in both directions. A bare `grep -rl PLACEHOLDER $Q` recurses into everything under `$Q`, and the `build` block's own example puts it there: `output_dir` is `_check_dir(run, "build") / "bundle"`, so a bundle emitted with `--outdir` lands *inside the directory being swept*. Add any suite whose fixtures or assertion messages print the word — env-sample tests, template repos — and the sweep fails an honest intake on its own artifacts. (`grep -c` exits 1 when the count is 0, so read the output; do not chain these with `&&`.)

`adw_quality.py` runs every block and raises on any failure, so a green run is trace-recorded: the argv, its exit code, and the *path to* its output land in `sssf.db` as a `tool_call` payload — `area`, `operation`, `command`, `returncode`, `passed`, `output_artifact`. **The output itself is not in the database.** It is in `{data_dir}/sessions/{adw_id}/context_handoff/quality/{NN}_{name}/command.log`, which is where the count line lives and where the third check has to look. Querying `sssf.db` for `PLACEHOLDER` or `142 passed` finds nothing and proves nothing.

**The gate records fraud; it does not prevent it.** Ways a green run proves nothing — none are ruled out by the exit code, all are ruled out by reading the logs:

- **Every block deleted.** `run_quality()` over an empty `blocks` list returns `passed=True` — no failures, because no checks. `adw_quality.py` logs `checks=0/0`, raises nothing, exits 0. **`0/0` is a failed intake, not a passed one.** A repo where no block could be wired has no factory-verifiable acceptance, and the engineer has to be told exactly that.
- **One tautology and three deletions.** `N ≥ 1` is not satisfied by any `N ≥ 1`. Delete lint, typecheck, and build as "this repo has no such command", point `test` at `["true"]`, and the phase reports a clean `checks=1/1`. This is the cheap fraud, and it looks exactly like a real intake of a minimal repo. The count line is what separates them.
- **A command that exits 0 without doing anything.** `passed` is `returncode == 0` and nothing else — nothing parses a count, requires collection, or compares against CI. `pytest -q` on zero collected tests, `go test ./...` with no test files, a linter matching no paths, and `npm test` wired to `echo ok` all exit 0. This is why Step 3 says run it and read the count *before* you write it.
- **A forged result.** `run_quality()` is ordinary Python in a file you are already editing; made to return `QualityResult(passed=True, checks=[...])` directly, it emits no `tool_call` events and writes no `command.log` at all. The tell is absence: a green quality phase with no artifacts under `context_handoff/quality/` did not run anything.
- **A green run over half the repo.** Every check above is satisfied by a `test` block that runs the backend suite of a repo that also has a frontend one. There is no artifact whose absence reveals this, no count that looks wrong, and no exit code that turns red — which is why Step 1 asks for *every* command and why the report below has to name what each block covers.

Report to the engineer, verbatim:

- the quality phase's **`checks=N/N` line**, with the `test` block among the N;
- each block's **command and its count line, copied out of `command.log`** — `uv run pytest -q` → `142 passed`. Copy it from the artifact, not from what you remember running;
- **what the `test` block covers, and what it does not.** Name the suites, packages, or workspace members it runs, and any the repo has that it does not — this is the one failure the acceptance checks cannot see;
- any block you **deleted**, naming the file you read that proves the repo has no such command — `package.json has no lint script`. "The scout did not report one" is not that proof;
- the `adw_id` of the acceptance run, so the engineer can open the same logs you read.

If a block cannot be made green, say which one and stop. A red intake is a fact about the repo, not a step to work around. The same goes for the count that reads zero: **report it, do not fix it by choosing a command that reports something.**

## Step 8 — Commit it

```bash
git add adws/ .gitignore && git add justfile 2>/dev/null
git commit -m "factory intake: wire quality blocks and ground write boundaries"
```

The second `git add` is separate on purpose: a repo that never took the starter justfile has no such path, and a single `git add adws/ justfile` fails the whole pathspec and — chained with `&&` — silently skips the commit.

Intake's edits live in stamped files, and `install.py` knows which ones. `quality.py`, `sssf.config.yaml`, `justfile`, `prompt_engineering/` and the `adws/adw_*.py` chain scripts are held back from `--force` — the files this step just wrote are exactly the ones it will not overwrite. Commit anyway: the guarantee is a list in `install.py`, and a file you add to intake's output that is *not* on that list gets reverted like any other stamped code.

The cost of being held is that upstream fixes stop arriving by copy. `install.py --diff-owned` prints what the skill's template changed in each held file so you can apply it by hand. Run it after upgrading the skill. `quality.py` is the exception that no longer needs it: the machinery moved to `quality_engine.py`, which is not held, so a fix to how a block *runs* reaches you by `--force` and only your argv stay yours.

## Out of scope — deliberately

| Not intake | Why | Where it belongs |
|---|---|---|
| Choosing models for the stack | Models are assigned by **role**, not by language or framework. At intake there are zero traces, so tuning is guessing — and the observability principle says you do not tune what you have not measured. | `update_config.md`, after real runs |
| Rewriting plan-quality or reviewer standards | Same reason. The reviewer already judges against each run's own `plan.md`. | `update_config.md` |
| Pruning the twelve starter ADWs | Not a prerequisite for trusting the factory, and deleting a chain breaks the justfile recipe that calls it. If you do prune, update `justfile` in the same commit. | `update_adw.md` |

Intake establishes **facts**. Everything above is **taste**, and taste needs traces first.
