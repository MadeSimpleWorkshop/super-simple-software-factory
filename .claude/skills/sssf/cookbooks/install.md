# Install

`/sssf install` — stamp the entire factory out of the skill and into the current working directory.

## Run it

```bash
uv run .claude/skills/sssf/scripts/install.py
```

Run from the **target repo root** — the cwd is where everything lands. If the skill lives in your user scope, the path is `~/.claude/skills/sssf/scripts/install.py`.

## What gets stamped

`install.py` copies `templates/` into the cwd:

| Stamped | From | Tracked? |
|---|---|---|
| `adws/adw_sssf_config/sssf.config.yaml` | `templates/sssf.config.yaml` | yes — the agent roster |
| `.env.sample` | `templates/env.sample` | yes |
| `adws/adw_*.py` | `templates/adws/` | yes — the twelve starter ADWs |
| `adws/adw_modules/` | `templates/adws/adw_modules/` | yes — all low-level logic |
| `adws/adw_data/prompt_engineering/{planner,builder,scout,reviewer,documenter}/` | `templates/prompt_engineering/` | yes — **the user-owned home for prompts** |
| `adws/adw_data/harness_engineering/` | `templates/harness_engineering/` | yes — **the user-owned home for pi extensions** |
| `justfile` | `templates/justfile` | yes — starter recipes: `just demo`, the workflows, the trace reads, `just obs` |
| `adws/adw_data/sessions/`, `adws/adw_data/sssf.db` | created at runtime | no — gitignored |

The two `*_engineering` dirs mirror the two config keys of the same name: `prompt_engineering` is what an agent is told, `harness_engineering` is what its harness can do. Both are yours the moment they are stamped. Edit them in `adws/adw_data/`, never back inside the skill.

`harness_engineering/` ships with `subagents.ts` — the pi extension backing `subagent_create` / `_continue` / `_list` / `_remove`, wired to the planner and scout in the starter roster.

## Idempotency

Re-running is safe. `install.py` skips **every** file that already exists — your config, your prompts, and previously stamped code alike — and reports what it skipped, so a second run doubles as a drift check. To refresh stamped code (`adw_modules/`, the starter `adw_*.py`) to the skill's current version, run with `--force`.

### What `--force` will not touch

Four paths are **yours** once stamped, and `--force` holds them back rather than overwriting:

| Held | Who writes it after install |
|---|---|
| `adws/adw_modules/quality.py` | intake Step 3, wiring the four blocks to real argv |
| `adws/adw_sssf_config/sssf.config.yaml` | intake Step 2, narrowing the roster to models you resolve |
| `justfile` | a two-suite repo adding its own aggregate `test` target |
| `adws/adw_data/prompt_engineering/` | you, tuning what each agent is told |
| `adws/adw_*.py` | you, composing chains — pruning the starter twelve, retargeting the documenter, adding gates |

That last row is the one that is easy to get wrong, and it is only `adws/adw_*.py` at that one level — not the `adw_modules/`, `adw_data/`, `adw_sssf_config/` directories that share the prefix. A chain script is *seeded* by the skill and *composed* by the repo, which is a different thing from machinery. Measured against a real stamped repo, holding only the first four rows still deleted three custom phases from one chain — a coverage floor, a browser e2e gate, and a visual-baseline gate, 52 lines across two commits — while dutifully holding the `quality.py` that still defined the `run_coverage` / `run_e2e` / `run_visual` those phases called. The functions survived with nothing calling them. The gates did not fail; they stopped existing, and the chain went on reporting success without them.

`adws/adw_modules/` stays force-safe, `quality.py` excepted. That is the real machinery, and taking a fix to it is what the flag is for.

This is not a nicety. Measured against a fully intaken repo, the old unconditional `--force` destroyed all three intake outputs in one run — `quality.py` back to echo placeholders, the narrowed roster back to a starter resolving **zero** models, the justfile's two-suite aggregates deleted — in order to deliver one wanted line of `.env.sample`. With nothing held, the flag had two modes and no third: without it nothing lands, because after the first install every file exists; with it everything reverts.

The report names each held file and whether the skill's template has moved on since you were stamped:

```
  yours — never overwritten, not even with --force: 13
    ~ adws/adw_modules/quality.py  (template has moved on)
    = adws/adw_data/prompt_engineering/scout/system.md  (matches the template)
```

`--diff-owned` then prints the upstream change for each `~`, as a unified diff against your file, so you can apply it by hand. **Nothing copies these**, so an upstream fix to a held file only reaches you when you carry it.

`quality.py` used to be the uncomfortable one, because it mixed machinery with the four wired blocks: holding it meant machinery fixes reached a stamped repo only through `--diff-owned` and a hand edit. That is now fixed rather than tolerated. The machinery — running an argv, capturing output, writing the artifact, tracing the event, assembling results — lives in `adws/adw_modules/quality_engine.py`, which is **not** held and which `--force` updates like any other module. What stays in `quality.py` is only what one repo can answer: which argv each block runs, and which blocks `run_quality()` includes.

`quality.py` imports from `quality_engine`, never the reverse. An import back would make the machinery depend on the repo it exists to be independent of, and would be a cycle besides. `as_envelope` is re-exported from `quality.py` so ADW scripts keep reaching it as `quality.as_envelope`.

`data_types.py` is **not** held. It is machinery, and `--force` reverts a local edit to it silently — which is why widening an enum there (`QualityArea`, `QualityOperation`) has to be done in the skill's template, not in the stamped copy.

Every run prints the templates directory it copied from. There is routinely more than one copy of this skill on a machine and they drift; forcing from the older one downgrades stamped modules in a way that is indistinguishable from a bug unless you can see the source path.

## Post-install checklist

1. **Env** — `cp .env.sample .env`, then set `OPENROUTER_API_KEY` in `.env`. (v1 runs Pi; `ANTHROPIC_API_KEY` / `CLAUDE_CODE_PATH` are only needed once Claude Code lands in v2.)
2. **Pi is installed and on PATH** — `pi --version`. Set `PI_PATH` in `.env` if it is not.
3. **The model resolves** — the config's default `gemini-3.6-flash` must be a registered id in `~/.pi/agent/models.json`. Check with `pi --list-models` or read the file directly; see `references/config.md` for model resolution.
4. **Gitignore** — `install.py` appends `adws/adw_data/sessions/`, `adws/adw_data/sssf.db*`, and `.env` for you; confirm they landed. All three are runtime or secrets and must never be committed.
5. **Git repo** — ADWs that end in a commit phase call `git_helper.commit_all`, which raises if the cwd is not a git repository. Run `git init` and make a first commit before using `adw_plan_build.py`, `adw_plan_build_test.py`, or `adw_simple_sdlc.py`. `adw_document.py` needs one too: it measures the change with `git diff` against a base ref (`main` by default, `--base` to override).
6. **Smoke test** — `just demo` runs two cheap read-only workflows back to back, or run the smallest ADW directly:

```bash
just demo                                                    # both, end to end
uv run adws/adw_prompt.py --agent scout "reply with a one-line summary of this repo"   # the raw form
```

Green proves the **plumbing**: config validated, session minted, Pi ran, envelope parsed, events landed in `adws/adw_data/sssf.db`. It does not prove the factory is true about this repo — `just demo` runs read-only scout work on one provider's key, while the verification blocks in `quality.py` are still `echo` placeholders that exit 0. Step 7 is what closes that gap. Verify the trace exists before trusting anything larger:

```bash
sqlite3 adws/adw_data/sssf.db "select adw_id, status from sessions order by started_at desc limit 1;"
```

If the smoke test fails, fix it before composing chains — every multi-agent ADW rides on this exact path.

7. **Intake** — `intake.md`. Installing stamped the machinery; intake makes it true about this repo: the real test/lint/typecheck/build commands written into `quality.py`, a provider key for every model the roster names, `writes:` grounded against the actual layout. **Do this before launching any chain with a test or quality phase**, or those phases pass on placeholders and a green run means nothing.
