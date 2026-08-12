#!/usr/bin/env -S uv run
# /// script
# dependencies = ["pydantic", "python-dotenv", "pyyaml"]
# ///
"""intake_check — the mechanical half of intake acceptance. Reads; never writes.

Usage:
    uv run <skill>/scripts/intake_check.py [--repo .] [--adw-id a1b2c3d4]
        [--config adws/adw_sssf_config/sssf.config.yaml] [--no-models]

Checks five facts that a person reading the file gets wrong, because each one
has a way of looking true:

  1. `_placeholder` is still wired somewhere — found through the syntax tree, so
     the banner and the `def` are invisible and no whitespace spelling hides a
     call site. `grep -c` cannot do this: it reads 6 on a fresh stamp and 1 on a
     perfectly wired file whose author tidied the dead helper away.
  2. A shell, or an absolute path, in argv position zero. `["bash", "-lc", ...]`
     satisfies the argv-list rule textually and defeats it entirely.
  3. `test` is defined and is in `run_quality()`'s blocks — the repair loop calls
     `test(run)` by name, three times, and then declares success.
  4. One artifact directory per block, under one sequence number — of the run
     you name with `--adw-id`, because which run was the acceptance run is your
     knowledge, not something a mtime can be trusted to guess. A joined
     `--adw-id` leaves the previous run's PLACEHOLDER logs in the same directory.
  5. Every model in the roster resolves. `validate()` only checks the agents an
     ADW declares required, and `adw_quality.py` declares none.

What it deliberately does NOT do: parse a count line, judge whether a deleted
block was honestly deleted, or print a bare PASS. Those are the judgement, they
are the operator's, and a checker that took them over would become the grader.

Exit: 1 if any defect, 2 if a check could not run, 0 otherwise — and 0 is not a
passed intake. See the closing block it prints.
"""

from __future__ import annotations

import argparse
import ast
import os
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

# A shell here means the argv list is a shell string with extra steps, and
# `|| true` is one edit away. The rule is about position zero only: a runner
# that shells out internally (`make`, `npm run`) is a deliberate choice.
SHELLS = {"bash", "sh", "zsh", "fish", "dash", "ksh", "csh", "tcsh"}

DEFECT, NOTE, OK = "DEFECT", "note", "ok"

# What the checker cannot see, printed on every run including a clean one.
JUDGEMENT = [
    ("whether each block's count line is real",
     "read command.log — exit 0 is not evidence"),
    ("whether a deleted block is a fact about this repo",
     "name the file that proves it; silence from the scout is not proof"),
    ("whether `test` covers every suite this repo has",
     "the one intake failure that leaves no artifact behind"),
    ("whether the argv does what the block's name says",
     "`pytest -q` over zero collected tests exits 0"),
]


@dataclass
class Section:
    """One check's findings. `blocked` set means it could not run at all."""

    title: str
    subject: str
    findings: list[tuple[str, str, str]] = field(default_factory=list)  # level, where, what
    blocked: str = ""

    def add(self, level: str, where: str, what: str) -> None:
        self.findings.append((level, where, what))


# ── quality.py, through the syntax tree ──────────────────────────────────────

@dataclass
class Spec:
    """A QualityCheckSpec(...) call site, read statically."""

    func: str                       # the block function it sits in
    line: int
    name: str | None = None         # spec `name=`, which is what the artifact dir is called
    argv_kind: str = "missing"      # literal | placeholder | dynamic | empty | missing
    argv_head: str = ""             # argv[0] when statically known
    argv_via: str = ""              # the helper it came through, if any
    argv_note: str = ""
    has_timeout: bool = False


def _callee(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _string(node: ast.expr | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _argv_of(value: ast.expr, funcs: dict[str, ast.FunctionDef]) -> tuple[str, str, str, str]:
    """(kind, head, via, note) for an argv expression.

    Follows exactly one level of indirection — a helper whose body returns a
    list literal, the `_pnpm("test")` shape a real repo arrives at on its own.
    Anything deeper is reported as unreadable rather than guessed at, because a
    checker that guesses is worse than one that says it cannot tell.
    """
    if isinstance(value, ast.List):
        if not value.elts:
            return "empty", "", "", ""
        head = _string(value.elts[0])
        if head is None:
            return "dynamic", "", "", "argv[0] is not a string literal"
        return "literal", head, "", ""
    if isinstance(value, ast.Call):
        callee = _callee(value.func)
        if callee == "_placeholder":
            return "placeholder", "", "", ""
        helper = funcs.get(callee)
        if helper is not None:
            for node in ast.walk(helper):
                if isinstance(node, ast.Return) and isinstance(node.value, ast.List) and node.value.elts:
                    head = _string(node.value.elts[0])
                    if head is not None:
                        return "literal", head, callee, ""
        return "dynamic", "", callee, f"argv is built by {callee}() and cannot be read here"
    return "dynamic", "", "", "argv is not a list literal"


@dataclass
class Quality:
    """Everything read statically out of quality.py."""

    specs: dict[str, Spec] = field(default_factory=dict)
    blocks: list[str] = field(default_factory=list)
    refs: list[int] = field(default_factory=list)       # surviving `_placeholder` line numbers
    placeholder_defined: bool = False                   # def'd here OR imported — either resolves
    placeholder_imported: bool = False                  # and it came in by import, not by def
    owner: dict[int, str] = field(default_factory=dict)  # line -> enclosing top-level function
    error: str = ""


def read_blocks(run_quality: ast.FunctionDef | None) -> list[str]:
    """The block names run_quality() runs, in order — in either shape it takes.

    Two shapes, because the template has had both. Before the `quality_engine`
    split it named the list — `blocks: list[Callable] = [...]`, then looped. After
    it, the loop moved into `collect()` and the list became that call's second
    argument, unnamed. Reading only the named form is how this check silently
    stopped running against every repo stamped from the current template: not a
    defect, not an error, just `COULD NOT RUN` at the bottom of a report whose
    headline still said `0 defect(s)`.

    That matters more than the two lines it costs. A blocked `blocks` check takes
    the `test`-is-wired check and the colliding-artifact-name check with it, and
    it demotes the artifact comparison to a bare directory listing — the three
    findings this script exists to make.
    """
    if run_quality is None:
        return []
    for node in ast.walk(run_quality):
        # `blocks = [...]` / `blocks: list[Callable] = [...]` — the named form.
        targets = ([node.target] if isinstance(node, ast.AnnAssign)
                   else node.targets if isinstance(node, ast.Assign) else [])
        if any(isinstance(t, ast.Name) and t.id == "blocks" for t in targets):
            value = node.value
        # `collect(run, [...])`, keyword or positional — the current form.
        elif isinstance(node, ast.Call) and _callee(node.func) == "collect":
            value = next((kw.value for kw in node.keywords if kw.arg == "blocks"),
                         node.args[1] if len(node.args) > 1 else None)
        else:
            continue
        if isinstance(value, ast.List):
            return [e.id for e in value.elts if isinstance(e, ast.Name)]
    return []


def read_quality(path: Path) -> Quality:
    try:
        tree = ast.parse(path.read_text(), filename=str(path))
    except (OSError, SyntaxError) as error:
        return Quality(error=str(error))

    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    owner = {line: name for name, node in funcs.items()
             for line in range(node.lineno, (node.end_lineno or node.lineno) + 1)}

    # `_placeholder` through Name nodes, not text. A docstring mentioning it is
    # not a reference; `argv = _placeholder("test")` with any spacing is.
    #
    # "Defined" has to mean *resolvable*, not *def'd here*. Since the
    # `quality_engine` split it arrives by `from .quality_engine import
    # _placeholder`, and reading only for a FunctionDef made a freshly stamped
    # quality.py report "this file raises NameError" — a DEFECT about the one
    # file intake is read against, stated with certainty, and false. An import is
    # not a Name node, so it adds no reference of its own.
    placeholder_def = funcs.get("_placeholder")
    imported = any(alias.name == "_placeholder" or alias.asname == "_placeholder"
                   for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                   for alias in node.names)
    inside_def = {id(n) for n in ast.walk(placeholder_def)} if placeholder_def else set()
    refs = sorted(n.lineno for n in ast.walk(tree)
                  if isinstance(n, ast.Name) and n.id == "_placeholder"
                  and id(n) not in inside_def)

    specs: dict[str, Spec] = {}
    for fname, fnode in funcs.items():
        for node in ast.walk(fnode):
            if not (isinstance(node, ast.Call) and _callee(node.func) == "QualityCheckSpec"):
                continue
            spec = Spec(func=fname, line=node.lineno)
            for kw in node.keywords:
                if kw.arg == "name":
                    spec.name = _string(kw.value)
                elif kw.arg == "argv":
                    (spec.argv_kind, spec.argv_head,
                     spec.argv_via, spec.argv_note) = _argv_of(kw.value, funcs)
                elif kw.arg == "timeout_seconds":
                    spec.has_timeout = True
            specs[fname] = spec
            break

    return Quality(specs=specs, blocks=read_blocks(funcs.get("run_quality")), refs=refs,
                   placeholder_defined=placeholder_def is not None or imported,
                   placeholder_imported=imported and placeholder_def is None, owner=owner)


def check_placeholders(q: Quality, rel: str) -> Section:
    section = Section("placeholders", rel)
    if q.refs:
        for line in q.refs:
            block = q.owner.get(line, "")
            section.add(DEFECT, f"{rel}:{line}",
                        f"`_placeholder` is still referenced"
                        f"{f' — block `{block}`' if block else ''}")
        if not q.placeholder_defined:
            section.add(DEFECT, rel,
                        "and `_placeholder` is no longer defined — this file raises NameError")
    elif q.placeholder_imported:
        # Wired, and the import is now unused. Left deliberately as `ok`, not a
        # note: the template carries `# noqa: F401` on that line, so no linter
        # will ever mention it, and it costs nothing.
        section.add(OK, rel, "no `_placeholder` reference survives — every block is wired "
                             "(the `quality_engine` import of it is now unused, which is fine)")
    else:
        section.add(OK, rel, "no `_placeholder` reference survives"
                             + ("" if q.placeholder_defined else " (and the dead helper is gone)"))
    return section


def check_argv(q: Quality, rel: str) -> Section:
    section = Section("argv", rel)
    checked = 0
    # Every spec in the file, not just the ones in `blocks`. A block sitting out
    # of the list still runs: run_tests() calls test(run) by name, and a block
    # kept back for a dedicated phase is invoked from an ADW.
    ordered = q.blocks + [name for name in sorted(q.specs) if name not in q.blocks]
    for name in ordered:
        spec = q.specs.get(name)
        if spec is None:
            continue
        where = f"{rel}:{spec.line}"
        if spec.argv_kind == "placeholder":
            continue                                    # already a defect above
        if spec.argv_kind == "empty":
            section.add(DEFECT, where, f"block `{name}`: argv is an empty list")
            continue
        if spec.argv_kind in {"dynamic", "missing"}:
            section.add(NOTE, where,
                        f"block `{name}`: {spec.argv_note or 'no argv keyword found'} — read it yourself")
            continue
        checked += 1
        what = "helper" if name.startswith("_") else "block"
        head, via = spec.argv_head, f" (via {spec.argv_via}())" if spec.argv_via else ""
        if head in SHELLS:
            section.add(DEFECT, where,
                        f"{what} `{name}`: argv[0] is `{head}`{via} — a shell in position zero is "
                        f"a shell string with extra steps, and `|| true` goes green forever")
        elif head.startswith("/"):
            section.add(DEFECT, where,
                        f"{what} `{name}`: argv[0] is the absolute path `{head}`{via} — "
                        f"that bakes this machine into every trace row")
        if not spec.has_timeout:
            section.add(NOTE, where,
                        f"{what} `{name}`: no timeout_seconds — inherits 120s, and a timeout "
                        f"lands as exit 124")
    if not checked and not section.findings:
        section.add(NOTE, rel, "no block has a readable argv — nothing here is wired yet")
    elif checked and not any(f[0] == DEFECT for f in section.findings):
        section.add(OK, rel,
                    f"argv[0] is a bare runner in all {checked} statically readable spec(s)")
    return section


def check_blocks(q: Quality, rel: str) -> Section:
    section = Section("blocks", rel)
    specs, blocks = q.specs, q.blocks
    if not blocks:
        section.blocked = ("run_quality() names no block list literal — neither "
                           "`collect(run, [...])` nor `blocks = [...]`. If it builds "
                           "the list at runtime, nothing here can read it")
        return section

    for name in blocks:
        if name not in specs:
            section.add(DEFECT, rel,
                        f"`{name}` is in blocks but no such function builds a spec in this file — "
                        f"run_quality() raises NameError, or the block runs nothing")

    if "test" not in specs:
        section.add(DEFECT, rel,
                    "no `test` function — run_tests() calls test(run) by name, so the repair "
                    "loop in adw_simple_sdlc.py raises NameError")
    elif "test" not in blocks:
        section.add(DEFECT, rel,
                    "`test` is defined but absent from blocks — run_quality() never runs the suite")

    # A leading underscore is a spec-building helper (`_playwright(...)`,
    # `_reachable(...)`), not a block that forgot to be listed. Reporting those
    # as omissions is how a checker teaches people to ignore it.
    for name, spec in sorted(specs.items()):
        if name not in blocks and name != "test" and not name.startswith("_"):
            section.add(NOTE, rel,
                        f"block `{name}` is defined but not in blocks — deliberate if it belongs "
                        f"in a dedicated phase, a mistake if it was meant to run")

    seen: dict[str, str] = {}
    for name in blocks:
        spec = specs.get(name)
        if spec is None or spec.name is None:
            continue
        if spec.name in seen:
            section.add(DEFECT, f"{rel}:{spec.line}",
                        f"blocks `{seen[spec.name]}` and `{name}` share the spec name "
                        f"'{spec.name}' — their artifact directories collide and the second "
                        f"overwrites the first's command.log, while checks=N/N still reads green")
        else:
            seen[spec.name] = name

    if not section.findings:
        section.add(OK, rel, f"{len(blocks)} block(s), `test` among them, all defined, "
                             f"no colliding artifact names")
    return section


# ── artifacts ────────────────────────────────────────────────────────────────

def check_artifacts(repo: Path, data_dir: str, adw_id: str, q: Quality) -> Section:
    specs, blocks = q.specs, q.blocks
    sessions = repo / data_dir / "sessions"
    section = Section("artifacts", f"{data_dir}/sessions")

    # No guessing which session was the acceptance run. Most-recent is wrong
    # often enough to matter — any chain with a quality phase writes here, and
    # comparing one of those against run_quality()'s blocks reports a pile of
    # confident nonsense. Which run was the acceptance run is the operator's
    # knowledge, so ask for it.
    if not adw_id:
        candidates = sorted(
            (d for d in sessions.glob("*/context_handoff/quality") if d.is_dir()),
            key=lambda p: p.stat().st_mtime, reverse=True) if sessions.is_dir() else []
        if not candidates:
            section.blocked = (f"no session under {data_dir}/sessions/ has a "
                               f"context_handoff/quality/ directory — run "
                               f"`uv run adws/adw_quality.py \"intake acceptance\"` first, "
                               f"with a FRESH adw_id")
        else:
            recent = ", ".join(p.parent.parent.name for p in candidates[:5])
            section.blocked = (f"--adw-id is required: only you know which run was the "
                               f"acceptance run, and the most recent session is any chain "
                               f"that happened to have a quality phase. Sessions with "
                               f"quality artifacts, newest first: {recent}")
        return section

    quality_dir = sessions / adw_id / "context_handoff" / "quality"
    section.subject = str(quality_dir.relative_to(repo))
    if not (sessions / adw_id).is_dir():
        # A typo'd id and a run that wrote nothing look identical from here, and
        # only one of them is a finding about the factory.
        section.blocked = f"no session {adw_id!r} under {data_dir}/sessions/ — check the adw_id"
        return section
    if not quality_dir.is_dir():
        section.add(DEFECT, str(quality_dir.relative_to(repo)),
                    "the session exists but has no quality artifacts at all — a green quality "
                    "phase that wrote no command.log ran no commands")
        return section

    dirs = sorted(d.name for d in quality_dir.iterdir() if d.is_dir())
    by_seq: dict[str, list[str]] = {}
    for entry in dirs:
        seq, _, name = entry.partition("_")
        by_seq.setdefault(seq, []).append(name)

    # `adw_quality.py` is engineer(request) -> code(quality), so its acceptance
    # run writes under exactly one sequence. More than one means either a joined
    # --adw-id carrying the pre-wiring run's logs, or a longer chain that also
    # has a test phase. Compare against the last sequence — that is this
    # quality phase — and say plainly that the others are still sitting there,
    # because they are what makes a bare `ls $Q` over-count and a bare grep for
    # PLACEHOLDER match a correctly wired file.
    last_seq = max(by_seq) if by_seq else ""
    if len(by_seq) > 1:
        stale = {seq: names for seq, names in sorted(by_seq.items()) if seq != last_seq}
        section.add(NOTE, adw_id,
                    f"quality artifacts under {len(by_seq)} phase sequences; comparing against "
                    f"the last ({last_seq}). Also present: "
                    + "; ".join(f"{seq} = {', '.join(sorted(names))}" for seq, names in stale.items())
                    + ". A fresh `adw_quality.py` run has exactly one — these will make "
                      "`ls $Q` over-count and a grep for PLACEHOLDER match anyway")

    expected = {specs[b].name or b for b in blocks if b in specs} if blocks else set()
    found = set(by_seq.get(last_seq, []))

    if expected:
        for name in sorted(expected - found):
            section.add(DEFECT, adw_id,
                        f"block '{name}' produced no artifact directory under sequence {last_seq}")
        for name in sorted(found - expected):
            section.add(DEFECT, adw_id,
                        f"artifact directory '{last_seq}_{name}' matches no block in run_quality()")
        if expected == found:
            section.add(OK, adw_id,
                        f"one directory per block under sequence {last_seq}: "
                        f"{', '.join(sorted(found))}")
    else:
        section.add(NOTE, adw_id,
                    f"blocks list unreadable, so nothing to compare against; "
                    f"{len(dirs)} artifact director(ies): {', '.join(dirs) or '(none)'}")

    if not dirs:
        section.add(DEFECT, adw_id,
                    "the quality directory exists but is empty — run_quality() returned "
                    "without running a block. checks=0/0 exits 0 and is a failed intake")
    return section


# ── exit codes ───────────────────────────────────────────────────────────────

def check_exits(repo: Path, data_dir: str, adw_id: str) -> Section:
    """Step 7's FIRST check: did the acceptance run actually pass?

    Everything else here inspects the wiring. This reads the result. `_run` writes
    `exit: {returncode}` as the second line of every command.log, so a red block is
    a mechanical fact sitting in the artifact — not a judgement call, and not
    something to leave to an operator reading a wall of green `ok` lines.

    Without it the script reports `0 defect(s)` and exits 0 on a run where two of
    three blocks failed and `adw_quality.py` raised, which is exactly what someone
    in a hurry treats as a passed intake.
    """
    quality_dir = repo / data_dir / "sessions" / adw_id / "context_handoff" / "quality"
    section = Section("exit codes", str(quality_dir.relative_to(repo)))

    if not adw_id:
        section.blocked = "no --adw-id, so there is no acceptance run to read"
        return section
    if not quality_dir.is_dir():
        section.blocked = "no quality artifacts for this adw_id — see the artifacts check"
        return section

    by_seq: dict[str, list[Path]] = {}
    for entry in sorted(quality_dir.iterdir()):
        if entry.is_dir():
            by_seq.setdefault(entry.name.partition("_")[0], []).append(entry)
    if not by_seq:
        section.blocked = "the quality directory is empty — see the artifacts check"
        return section

    # Same sequence choice as check_artifacts: the last one is this quality phase.
    for block_dir in by_seq[max(by_seq)]:
        name = block_dir.name.partition("_")[2]
        log = block_dir / "command.log"
        if not log.is_file():
            section.add(DEFECT, name, f"no command.log in {block_dir.name} — the block wrote "
                                      f"a directory but never ran")
            continue
        code = None
        for line in log.read_text(errors="replace").splitlines()[:5]:
            if line.startswith("exit:"):
                code = line.partition(":")[2].strip()
                break
        if code is None:
            section.add(DEFECT, name, f"{block_dir.name}/command.log has no `exit:` line — "
                                      f"_run always writes one, so this log was not written by it")
        elif code == "0":
            section.add(OK, name, "exit 0")
        elif code == "124":
            section.add(DEFECT, name, "exit 124 — TIMED OUT, not a test failure. Raise "
                                      "`timeout_seconds` on this block and measure it again")
        elif code == "127":
            section.add(DEFECT, name, "exit 127 — the binary was not found. Check argv[0] "
                                      "resolves in the operator's environment")
        else:
            section.add(DEFECT, name, f"exit {code} — this block FAILED, so the acceptance run "
                                      f"did not pass. Whether that is a fact about the repo or a "
                                      f"mistake in the wiring is yours to say; either way Step 7 "
                                      f"is not satisfied until you have said which, in the report")
    return section


# ── roster ───────────────────────────────────────────────────────────────────

def check_models(repo: Path, config: str) -> Section:
    """Resolve every roster model through the repo's OWN agent_pi, not a copy.

    validate() only walks the agents an ADW declares required — adw_quality.py
    declares none — so a model that does not resolve can survive the whole intake
    and die on the first chain that happens to need that agent.
    """
    section = Section("roster models", config)
    sys.dont_write_bytecode = True                  # leave no __pycache__ behind
    sys.path.insert(0, str(repo / "adws"))
    try:
        from adw_modules import agent_pi, agents    # noqa: PLC0415 — repo-local by design
    except Exception as error:                      # noqa: BLE001 — any import failure is the same answer
        section.blocked = f"could not import adws/adw_modules: {error}"
        return section

    try:
        cfg = agents.load_config(config)
    except Exception as error:                      # noqa: BLE001
        section.blocked = f"could not load {config}: {error}"
        return section

    if not agent_pi._pi_catalog():
        section.blocked = ("pi printed no model catalog — pi is not on PATH, or "
                           "`pi --list-models` failed. This is not a pass")
        return section

    for agent in cfg.agents:
        try:
            provider, model_id = agent_pi.resolve_model(agent.model)
        except ValueError as error:
            section.add(DEFECT, agent.name, str(error))
        else:
            section.add(OK, agent.name, f"{agent.model} -> {provider}/{model_id}")
    if not cfg.agents:
        section.add(DEFECT, config, "the roster is empty")
    return section


# ── report ───────────────────────────────────────────────────────────────────

def report(sections: list[Section]) -> int:
    defects = notes = blocked = 0
    for section in sections:
        print(f"\n{section.title}  ·  {section.subject}")
        if section.blocked:
            blocked += 1
            print("  COULD NOT RUN")
            for chunk in textwrap.wrap(section.blocked, width=72):
                print(f"          {chunk}")
            continue
        for level, where, what in section.findings:
            defects += level == DEFECT
            notes += level == NOTE
            print(f"  {level:<6}  {where}")
            for chunk in textwrap.wrap(what, width=72):
                print(f"          {chunk}")

    ran = len(sections) - blocked
    print(f"\n{'─' * 78}")
    print(f"{defects} defect(s), {notes} note(s). {ran} of {len(sections)} checks ran.")
    print("\nThis is not an intake verdict. It checked what a machine can check.")
    print("Still yours, and not automatable:")
    for claim, how in JUDGEMENT:
        print(f"  · {claim}\n      {how}")
    print("\nReport them the way Step 7 asks: the checks=N/N line, each block's command")
    print("and its count line copied out of command.log, and what `test` does not cover.")

    return 1 if defects else (2 if blocked else 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="repo root of the stamped factory")
    parser.add_argument("--config", default="adws/adw_sssf_config/sssf.config.yaml")
    parser.add_argument("--adw-id", default="",
                        help="the acceptance run whose artifacts to check — required for "
                             "that check, and it must be a FRESH id, not a joined session")
    parser.add_argument("--no-models", action="store_true",
                        help="skip the pi catalog lookup")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    if not (repo / "adws").is_dir():
        print(f"no adws/ under {repo} — is this a stamped repo?", file=sys.stderr)
        return 2
    # Everything in the factory is repo-root-relative: load_config, the prompt
    # paths it validates, data_dir. Read from where the ADWs read.
    os.chdir(repo)

    quality_path = repo / "adws" / "adw_modules" / "quality.py"
    rel = "adws/adw_modules/quality.py"
    print(f"intake check  ·  {repo}")

    if not quality_path.is_file():
        print(f"\nquality.py  ·  {rel}\n  COULD NOT RUN  no such file")
        return 2

    q = read_quality(quality_path)
    if q.error:
        print(f"\nquality.py  ·  {rel}\n  COULD NOT RUN  {q.error}")
        return 2

    sections = [
        check_placeholders(q, rel),
        check_argv(q, rel),
        check_blocks(q, rel),
    ]

    data_dir = "adws/adw_data"
    try:
        import yaml  # noqa: PLC0415
        raw = yaml.safe_load((repo / args.config).read_text()) or {}
        data_dir = (raw.get("defaults") or {}).get("data_dir", data_dir)
    except Exception:                               # noqa: BLE001 — the default is the stamped one
        pass

    sections.append(check_artifacts(repo, data_dir, args.adw_id, q))
    sections.append(check_exits(repo, data_dir, args.adw_id))
    if not args.no_models:
        sections.append(check_models(repo, args.config))

    return report(sections)


if __name__ == "__main__":
    sys.exit(main())
