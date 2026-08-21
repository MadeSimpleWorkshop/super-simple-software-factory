# Acceptance Task

## Variables

### prompt

{{prompt}}

### previous_envelope

{{previous_envelope}}

### context_handoff_dir

{{context_handoff_dir}}

## Task

Write the acceptance suite for the use cases in `prompt`, before any implementation exists.

1. Read the `## Use cases` section of `prompt`. Each `UC-n` line is one test. Read
   `<context_handoff_dir>/plan.md` if it exists — the plan names the files and the existing
   behavior, which tells you what to import and how to set up.
2. Read the existing test suite and match its conventions, helpers, and setup.
3. Write one test per use case under `tests/acceptance/`, each named starting with its `UC-n` id.
   Assert concrete values. Do not implement anything.
4. Emit your `Report` JSON.

Every use case must end up in exactly one of `covered` or `untestable`. A use case in neither is
a gate failure and comes straight back to you.

Separately, list in `already_passing` any covered use case whose behavior EXISTS TODAY — an
invariant or regression guard. Its test is supposed to pass before the build. Get this wrong in
either direction and the next phase fails the run.

## Report

Respond with ONLY valid JSON matching `AcceptanceOutput` — no prose before or after:

```json
{
  "status": "success",
  "summary": "<one sentence: N use cases covered by M tests, K untestable>",
  "test_files": ["tests/acceptance/view-modes.test.ts"],
  "covered": ["UC-1", "UC-2", "UC-3"],
  "untestable": ["UC-4: names no observable outcome — 'handle theme switching gracefully'"],
  "already_passing": ["UC-2: the 404 path exists today; this test guards it"],
  "artifacts": ["tests/acceptance/view-modes.test.ts"],
  "commit_message": "test(acceptance): cover UC-1..UC-3 for split-view editing",
  "notes_for_next_agent": "<what the builder must make true, and where the tests import from>"
}
```

`status` is `success` when you finished writing tests — it is not a claim about whether they
pass. The next phase runs them and requires every test to be red EXCEPT the ones you declared
in `already_passing`, which must be green.
