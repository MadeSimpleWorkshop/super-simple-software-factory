# Oracle Review Task

## Variables

### prompt

{{prompt}}

### previous_envelope

{{previous_envelope}}

### context_handoff_dir

{{context_handoff_dir}}

## Task

Judge the acceptance suite in `previous_envelope.test_files` against the use cases in `prompt`.

1. Read the `## Use cases` section of `prompt`, and read every file in
   `previous_envelope.test_files`.
2. For each `UC-n`, write down a **plausible wrong implementation** — the mistake a competent
   engineer might actually make on this use case.
3. Decide whether the test that names `UC-n` fails against it. Name the assertion that catches
   it, or say what is missing.
4. Write the review to `<context_handoff_dir>/oracle_review.md`, then emit your `Report` JSON.

One `findings` entry per use case in the request. A use case the author reported as
`untestable` is `met: false` — an untested requirement is not a satisfied one.

## Report

Respond with ONLY valid JSON matching `OracleReviewOutput` — no prose before or after:

```json
{
  "status": "success",
  "approved": false,
  "summary": "<one sentence: N of M tests would catch a plausible wrong build>",
  "findings": [
    {
      "requirement": "UC-1",
      "met": true,
      "wrong_implementation": "cycleMode returns edit → preview → split, the two middle modes swapped",
      "evidence": "tests/acceptance/view-modes.test.ts:4 — expect(cycleMode('edit')).toBe('split') fails"
    },
    {
      "requirement": "UC-2",
      "met": false,
      "wrong_implementation": "the preview renders once on mode switch and never updates as the writer types",
      "evidence": "the only assertion is toContain('hi') after a single render — it never types a second time, so a non-live preview passes"
    }
  ],
  "blocking": ["UC-2: assert the preview text after a second input event, not just the first render"],
  "artifacts": ["<context_handoff_dir>/oracle_review.md"],
  "notes_for_next_agent": "<what the test author must strengthen, assertion by assertion>"
}
```

`status` is `success` when the review completed — it is not the verdict. The verdict is
`approved`, true only when no finding is unmet and `blocking` is empty.
