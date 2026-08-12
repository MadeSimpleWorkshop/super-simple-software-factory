#!/usr/bin/env -S uv run
# /// script
# dependencies = []
# ///
"""/install — stamp the SSSF factory from the skill into the cwd. Idempotent.

Usage:
    uv run <skill>/scripts/install.py [--force] [--diff-owned]

Stamps: adws/ (modules + starter ADWs), adws/adw_data/prompt_engineering/
(4 starter agents), adws/adw_sssf_config/sssf.config.yaml, .env.sample,
justfile, .gitignore entries.

Existing files are skipped unless --force. Files in OWNED are never overwritten,
with or without --force — see the note there.
"""

import argparse
import filecmp
import difflib
import shutil
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

# Repo-relative paths whose content belongs to the target repo, not to the skill.
# `--force` will not overwrite these. A trailing slash means "this prefix".
#
# Why this list exists: before it, install.py had exactly two modes and no third.
# Without --force nothing landed, because every stamped file exists by definition
# after the first install; with --force everything reverted. Measured against a
# fully intaken repo, one --force destroyed all three intake outputs — quality.py
# back to echo placeholders, the narrowed roster back to a starter that resolved
# zero models, and the justfile's two-suite `test`/`build` aggregates deleted — in
# order to deliver one wanted line of .env.sample.
#
# The split is by who authors the file after installation:
#   quality.py        intake Step 3 wires the four blocks to real argv
#   sssf.config.yaml  intake Step 2 narrows the roster to models you can resolve
#   justfile          a repo with two suites adds its own aggregate target here
#   prompt_engineering/  the agent prompts are meant to be tuned per repo
#
# Everything else — adw_modules/ except quality.py, the starter adw_*.py, the
# harness_engineering references, .env.sample — is the skill's, and --force is
# how you take a fix to it. That is the point of the flag; keep this list short
# enough that it stays true.
#
# quality.py used to be the uncomfortable one: it mixed machinery with the four
# wired blocks, so holding it meant machinery fixes never reached a stamped repo
# by copy. That is fixed rather than tolerated now — the machinery moved to
# quality_engine.py, which is NOT held and which --force updates like any other
# module. What is left in quality.py is only what one repo can answer: which
# argv, and which blocks run. --diff-owned still exists for the rest.
OWNED = (
    "adws/adw_modules/quality.py",
    "adws/adw_sssf_config/sssf.config.yaml",
    "justfile",
    "adws/adw_data/prompt_engineering/",
)

# The ADW chain scripts — `adws/adw_*.py`, and only at that one level, not the
# adw_modules/ adw_data/ adw_sssf_config/ directories that share the prefix.
#
# These are seeded by the skill and composed by the repo, which is a different
# thing from machinery. A chain is a sequence of phases chosen for one codebase:
# repos prune the starter twelve, retarget the documenter's output directory, and
# add gates of their own. Measured against a real stamped repo, --force with these
# unheld deleted three custom phases from one chain — a coverage floor, a browser
# e2e gate, and a visual-baseline gate, 52 lines and two commits of judgement —
# while holding the quality.py that still defined run_coverage/run_e2e/run_visual.
# The functions survived with nothing calling them, so the gates did not fail;
# they stopped existing, and the chain went on reporting success without them.
#
# adw_modules/ stays force-safe, quality.py excepted. That is the real machinery
# and taking a fix to it is what --force is for.
def is_adw_script(rel: str) -> bool:
    parts = rel.split("/")
    return (len(parts) == 2 and parts[0] == "adws"
            and parts[1].startswith("adw_") and parts[1].endswith(".py"))

GITIGNORE_ENTRIES = [
    "adws/adw_data/sessions/",
    "adws/adw_data/sssf.db*",
    ".env",
    # The ADWs are Python, so importing adw_modules writes bytecode next to it.
    # Chains that end in a commit phase call `git add -A`, so without this a
    # stamped repo commits its own .pyc files — 15 of them showed up in the
    # first repo that was ever installed into from scratch.
    "__pycache__/",
    "*.pyc",
]


def is_owned(rel: str) -> bool:
    if is_adw_script(rel):
        return True
    return any(rel == o or (o.endswith("/") and rel.startswith(o)) for o in OWNED)


def stamp(src: Path, dest: Path, root: Path, force: bool,
          stamped: list, skipped: list, held: list) -> None:
    if src.is_dir():
        for child in sorted(src.iterdir()):
            if child.name == "__pycache__":
                continue
            stamp(child, dest / child.name, root, force, stamped, skipped, held)
        return
    if dest.exists():
        rel = dest.relative_to(root).as_posix()
        # Owned files are held whether or not --force was passed. A fresh install
        # still stamps them, because the branch above only fires once they exist.
        if is_owned(rel):
            held.append((rel, src, dest))
            return
        if not force:
            skipped.append(str(dest))
            return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    stamped.append(str(dest))


def ensure_gitignore(root: Path, stamped: list) -> None:
    gitignore = root / ".gitignore"
    existing = gitignore.read_text().splitlines() if gitignore.exists() else []
    missing = [e for e in GITIGNORE_ENTRIES if e not in existing]
    if missing:
        with gitignore.open("a") as f:
            f.write("\n# sssf runtime\n" + "\n".join(missing) + "\n")
        stamped.append(f"{gitignore} (+{len(missing)} entries)")


def report_held(held: list, diff_owned: bool) -> None:
    if not held:
        return
    drifted = [(rel, src, dest) for rel, src, dest in held
               if not filecmp.cmp(src, dest, shallow=False)]
    print(f"\n  yours — never overwritten, not even with --force: {len(held)}")
    for rel, src, dest in held:
        mark = "~" if (rel, src, dest) in drifted else "="
        note = "template has moved on" if mark == "~" else "matches the template"
        print(f"    {mark} {rel}  ({note})")
    if drifted and not diff_owned:
        print(f"\n  {len(drifted)} of them differ from the skill's current template.")
        print("  Re-run with --diff-owned to see what changed upstream, then apply")
        print("  by hand — these files carry your intake, so nothing copies them.")
    if drifted and diff_owned:
        for rel, src, dest in drifted:
            print(f"\n  ── {rel} " + "─" * max(0, 60 - len(rel)))
            print("  (- your stamped file, + the skill's template)")
            diff = difflib.unified_diff(
                dest.read_text().splitlines(keepends=True),
                src.read_text().splitlines(keepends=True),
                fromfile=f"stamped/{rel}", tofile=f"template/{rel}")
            for line in diff:
                print("  " + line.rstrip("\n"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="overwrite existing files, except those in OWNED")
    parser.add_argument("--diff-owned", action="store_true",
                        help="show what the template changed in your OWNED files")
    args = parser.parse_args()

    root = Path.cwd()
    stamped, skipped, held = [], [], []

    stamp(TEMPLATES / "adws", root / "adws", root, args.force, stamped, skipped, held)
    stamp(TEMPLATES / "prompt_engineering",
          root / "adws" / "adw_data" / "prompt_engineering",
          root, args.force, stamped, skipped, held)
    stamp(TEMPLATES / "harness_engineering",
          root / "adws" / "adw_data" / "harness_engineering",
          root, args.force, stamped, skipped, held)
    stamp(TEMPLATES / "sssf.config.yaml",
          root / "adws" / "adw_sssf_config" / "sssf.config.yaml",
          root, args.force, stamped, skipped, held)
    stamp(TEMPLATES / "env.sample", root / ".env.sample",
          root, args.force, stamped, skipped, held)
    # The recipes are part of the operating experience, and several cookbooks
    # plus the run banner tell you to use them, so a stamped repo has to have
    # them. Owned once stamped: a two-suite repo adds its aggregate here.
    stamp(TEMPLATES / "justfile", root / "justfile",
          root, args.force, stamped, skipped, held)
    ensure_gitignore(root, stamped)

    print(f"sssf installed into {root}")
    # Which copy of the skill this came from. There is routinely more than one —
    # a ~/.claude/skills/sssf and a checked-out one — and they drift. Forcing
    # from the older copy silently downgrades stamped modules, which is
    # indistinguishable from a bug unless you can see the source path.
    print(f"  from {TEMPLATES}")
    print(f"  stamped: {len(stamped)} file(s)")
    for s in stamped:
        print(f"    + {s}")
    if skipped:
        print(f"  skipped (already exist, use --force to overwrite): {len(skipped)}")
    report_held(held, args.diff_owned)
    print("\nnext steps:")
    print("  1. cp .env.sample .env   # then set the key(s) your roster needs")
    print("  2. just demo             # two cheap read-only runs, end to end")
    print("  3. just sessions         # what just happened")
    print("  4. INTAKE                # ask your agent for 'sssf intake' -- cookbooks/intake.md")
    print("     Until then quality.py's test/lint/typecheck/build blocks are echo")
    print("     placeholders that exit 0, so any test phase passes on nothing.")
    print("  5. just obs              # the trace UI, needs bun")
    print("\n  no just? the raw form of step 2 is:")
    print("     uv run adws/adw_prompt.py \"say hello\" --agent scout")
    return 0


if __name__ == "__main__":
    sys.exit(main())
