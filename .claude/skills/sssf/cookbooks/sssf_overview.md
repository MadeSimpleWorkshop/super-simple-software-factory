# SSSF Overview

The system map the orchestrator reads on startup — what SSSF is, how a stamped repo is laid out, and which cookbook to load next.

## What SSSF is

Super Simple Software Factory builds repeatable **agents plus code** workflows. Deterministic Python (an ADW script) owns sequencing, retries, and acceptance; agents are bounded nodes inside that graph. Agent proposes, code disposes.

Your job as orchestrator: **run the system, observe the system, help the engineer interact with it.** You do not do the work an ADW exists to do.

## Why this shape

A software factory exists for exactly one reason: **it gives the engineer more leverage on their prompt.** How much leverage is not a property of the models — it is a property of what has been invested in the ADWs. A chain of two agents and some config is the low end. A system of agents plus code that runs without the engineer, and lands the work about as well as they would, is the high end.

Everything in this skill is downstream of that, and three properties are what make the leverage compound. When you change the factory, you are answerable to all three:

- **Observable** — every phase, prompt, tool call, gate result, and cost lands in the trace db while the run is still going. If you cannot measure an agent you cannot improve it, so a change that makes a run harder to read is a regression even when it works.
- **Customizable** — model, thinking, tools, prompts, and harness are per agent, and the chain is per ADW. The starter roster, gates, and plan quality are a starting point to be replaced, never a default to be preserved.
- **Reusable** — the same factory stamps into any repo and the same ADW runs a hundred times. Anything that only works for this request, this repo, or this run belongs in the prompt, not in the machinery.

Three actors create the value, and the phase kinds are exactly those three: the **engineer**, the **code** that executes, and the **agent**. The design is not "run more agents"; it is spend each actor where it is strongest.

**Judge every choice at the thousandth run, not the first.** A single request is nearly always cheaper to hand to one capable agent, and saying so is honest. The factory earns its keep when the system is large enough that validation is the only way forward, and it is paid for in cost, speed, and consistency across every later run — not in the first one.

**Teach the agent to operate it.** Agentic access is the point of this skill: the engineer can drive the ADWs by hand, but they should not have to. Anything you can teach an agent to do here, teach it — the exception is building the system that builds the system, which is what the engineer is here for.

## Layout of a stamped repo

```
adws/
├── adw_sssf_config/
│   └── sssf.config.yaml         the agent roster — one agent, one prompt, one purpose
├── adw_prompt.py                smallest ADW: one agent, one prompt, traced end-to-end
├── adw_plan.py, adw_scout.py, adw_build.py, adw_plan_build.py, adw_build_test.py, adw_plan_build_test.py
├── adw_build_review.py          build → review: is this what was asked for? (not testing)
├── adw_document.py              write up the work just done, from git diff vs main
├── adw_simple_sdlc.py           plan → build → test → review → document; commits each product
├── adw_modules/                 ALL low-level logic — ADW scripts stay thin
│   ├── data_types.py            AgentCall, PhaseParams, Phase, Envelope + one output type per agent call
│   ├── agents.py                load_config, validate, resolve entry → interface + model + thinking
│   ├── runner.py                the Run object: run.phase(PhaseParams) → ph.call(AgentCall)
│   ├── agent_pi.py              Pi interface (v1)   ·   agent_cc.py  Claude Code (v2, stubbed)
│   ├── gates.py                 gate(envelope, run) -> GateReport — one check per item verified
│   ├── changes.py               git diff vs a resolved base → ChangeSet → envelope for the documenter
│   ├── prompts.py, session.py, tracer.py, console.py, git_helper.py, utils.py
└── adw_data/
    ├── prompt_engineering/{agent}/{system.md,user.md}   tracked — edit prompts HERE, never in the skill
    │                                planner · builder · scout · reviewer · documenter
    ├── sessions/{adw_id}/                               gitignored runtime
    │   ├── agent_map.json       agent → coding-agent session_id + model
    │   ├── context_handoff/     the one place agents write files for the agents that follow
    │   └── {agent}/{prompts/, raw_output.jsonl, envelope.json}
    └── sssf.db                  gitignored SQLite trace db the visualizer polls
```

**v1 runs Pi only.** `coding_agent: pi`, default model `gemini-3.6-flash`, thinking `medium`. `claude_code` is specced in the config and stubbed in the interface — it lands in v2.

## The phase model

Every ADW run is a sequence of **phases**, each one `with run.phase(PhaseParams(...))`. Three kinds, three swim lanes:

- **engineer** — the human lane; today the system-input phase (who asked, and for what).
- **agent** — `ph.call(AgentCall(...))`: prompt in → typed envelope out → gates verified.
- **code** — deterministic steps that stand alone (git branch, git commit, migrate). Never buried inside an agent phase.

**Success must be earned — every phase defaults to `fail`.** A clean exit flips it to success; agent phases additionally require the envelope to parse and all gates to come back green. A raise keeps it failed, records an error event, and aborts the run. `retries=N` on an agent phase buys extra gate-correction rounds through the same session before that raise happens.

## Envelopes

Agents have exactly two output channels: reference files written into `context_handoff/`, and a **final valid-JSON response** parsed against the output type the call declared. Code persists it as `envelope.json` and injects it into the next agent's `user.md` via `{{previous_envelope}}`. Bad JSON is never a restart — the harness re-prompts the *same session, context intact*, until it parses (bounded). See `references/handoff.md`.

**The output contract is a synced triad**: the type in `data_types.py` ↔ the `## Report` JSON example in the agent's `user.md` ↔ `output_type=` at the call site. Editing any one of the three means editing all three in the same change — drift between them taxes every call with correction retries.

## Running an ADW

```bash
uv run adws/adw_plan.py "add a /health endpoint"
uv run adws/adw_plan_build.py requests/health.md --adw-id a1b2c3d4
```

The prompt is inline text or a file path. `--adw-id` is optional on every ADW: given one, the run joins that session (same dirs, same `context_handoff/`, agents resume their existing context windows); omitted, a fresh id is minted and printed.

## Known limits (v1)

Real gaps, not oversights. Name them when they matter rather than letting the engineer discover them mid-run:

- **A run happens on the current branch, in the working tree.** No starter ADW branches, and none sandboxes or isolates the agent. `git_helper.create_branch()` exists and nothing calls it. A write-capable chain therefore commits onto whatever branch is checked out — see the pre-launch check in `run_adw.md`.
- **There is no merge step.** Isolation and merge are the obvious next build-out, and they are the engineer's to design.
- **There is no human-in-the-loop pause.** A chain runs to completion or fails; approval between phases does not exist yet. The seam for it is a phase boundary.
- **Code phases do not re-execute.** `retries=N` buys gate-correction rounds on *agent* phases only; a bounded fix loop (`update_adw.md`) is how a failing test gets another pass.
- **`claude_code` is stubbed.** `coding_agent: pi` is the only interface that runs.
- **Verification ships inert.** A freshly stamped `quality.py` has `test`, `lint`, `typecheck`, and `build` as `echo` placeholders that exit 0 and say so. Until intake wires them (`intake.md`), every test phase is theatre — and `just demo` passes anyway, because it only exercises the read-only scout.
- **Permission has two holes that are by design, and one that was not.** By design: an agent's own `writes:` is checked *before* `protected_files`, so naming a path unlocks it — the documenter's `**/*.md` therefore reaches every Markdown file in the repo, whatever the protected list says. Also by design, and easier to forget: `snapshot()` is built from git, so nothing under `.gitignore` — `.env`, build output — can be protected at all. Not by design, now fixed: `always_writable()` granted the whole of `data_dir`, which made every agent's own system prompt unconditionally writable; it is now scoped to `{data_dir}/sessions/` plus the trace db.

## When you have finished reading this

You are done with startup. List the ADWs (`ls adws/adw_*.py`, plus each `Phases:` docstring line) as a table, and **wait for the engineer's request.**

Do not survey anything else — not the trace db, not the config, not past runs, not the repo tree. You do not yet know what the request is, so anything you gather now is a guess about what will matter, spent from the context the real work needs. Every cookbook and reference below is lazy-loaded, one per request, and that is the whole design.

## Where to go next

Load one cookbook per request — this overview is the only one you read up front.

| Request | Cookbook |
|---|---|
| Turn a request into the prompt an ADW gets | `how_to_prompt_for_the_eng.md` — **read before every launch** |
| Set the system up in a repo | `install.md` |
| Adapt a stamped factory to this repo — wire quality commands, ground `writes:` | `intake.md` — **the factory is not trustworthy until this is done** |
| Write a new ADW script | `create_adw.md` |
| Change an existing ADW chain | `update_adw.md` |
| Generate `sssf.config.yaml` | `create_config.md` |
| Add or retune an agent | `update_config.md` |
| Add low-level logic or a gate | `update_modules.md` |
| Run and monitor a workflow | `how_to_prompt_for_the_eng.md`, then `run_adw.md` |

References, loaded when you need the spec: `references/config.md` (full config schema), `references/handoff.md` (envelope + session layout), `references/observability.md` (events, db tables, polling).
