# EARS — the full notation

Easy Approach to Requirements Syntax. Developed by Alistair Mavin and colleagues at Rolls-Royce
while analysing airworthiness regulations for a jet engine control system; first published at
IEEE RE'09 (2009). In use at Airbus, Bosch, Dyson, Honeywell, Intel, NASA, Rolls-Royce, and
Siemens. Since 2025 it is the requirements notation inside Amazon's Kiro IDE, which is how it
arrived in the AI-agent world.

It is not a formal language. It is a constrained clause order plus five keywords, which is
exactly the amount of formality that survives contact with people who did not want to learn a
notation.

## The generic template

```
While <precondition(s)>, when <trigger>, the <system name> shall <system response>
```

Every pattern is this sentence with parts omitted. The clause order is fixed and follows
temporal logic: the state you are in, then the thing that happens, then who acts, then what
they do.

## The ruleset

A requirement contains:

- **zero or many** preconditions
- **zero or one** trigger
- **exactly one** system name
- **one or many** system responses

"One or many responses" is the notation's own allowance, but for a pipeline oracle, hold it to
one — see § One outcome per line.

## The six patterns

| Pattern | Template | Use when |
|---|---|---|
| **Ubiquitous** | `The <system> shall <response>` | always true, no trigger, no state |
| **Event-driven** | `WHEN <trigger>, the <system> shall <response>` | something happens |
| **State-driven** | `WHILE <precondition>, the <system> shall <response>` | true for the duration of a state |
| **Optional feature** | `WHERE <feature is included>, the <system> shall <response>` | behavior exists only in some builds/configs/plans |
| **Unwanted behaviour** | `IF <trigger>, THEN the <system> shall <response>` | failure, invalid input, limit, denial |
| **Complex** | `WHILE <precondition>, WHEN <trigger>, the <system> shall <response>` | genuinely both — use sparingly |

Capitalising the keywords is a house convention, not part of EARS. Do it anyway: it makes the
pattern visible at a glance and makes the lines greppable.

`WHEN` vs `IF` is the distinction people get wrong. Both are conditions; the difference is
intent. `WHEN` is the expected path — the thing the feature is *for*. `IF` is the unwanted
path — malformed input, a failure, a limit, a denial. Keeping them separate is what makes the
absence of `IF` lines visible as a gap, which is most of the value.

## Choosing the pattern

```
Is the behavior always true, with no trigger and no state?
├─ yes → Ubiquitous:        The <system> SHALL …
└─ no
   ├─ Does it exist only in some builds, plans, or configurations?
   │  └─ yes → Optional feature:  WHERE <feature>, the <system> SHALL …
   ├─ Is the condition an error, an invalid input, a limit, or a denial?
   │  └─ yes → Unwanted:      IF <trigger>, THEN the <system> SHALL …
   ├─ Is it true for the *duration* of a state (not a moment)?
   │  └─ yes → State-driven:  WHILE <state>, the <system> SHALL …
   └─ Does a discrete event trigger it?
      └─ yes → Event-driven:  WHEN <trigger>, the <system> SHALL …

Need two of these at once? → Complex. Need three or more preconditions? → split it,
or use a table.
```

## The eight problems it is built against

Unconstrained natural-language requirements suffer from: **ambiguity, vagueness, complexity,
omission, duplication, wordiness, inappropriate implementation detail, and untestability.**

Worth naming when teaching this, because each EARS rule maps to one of them and the rules stop
looking arbitrary. Omission is the one that matters most for agent pipelines — it is the failure
where the agent picks a behavior nobody specified, writes a test for the behavior it picked, and
passes.

## Before / after

| Problem | Before | After |
|---|---|---|
| vagueness | "The system should be fast" | `The API SHALL return a response within 2 seconds at p95.` |
| ambiguity | "Handle user input appropriately" | `WHEN the user presses Enter, the form SHALL validate the input.` |
| untestability | "Prevent crashes" | `IF invalid data is received, THEN the parser SHALL reject it and return a 400.` |
| omission | "Users can upload avatars" | `WHEN a user submits an image under 5MB, the service SHALL store it and return its URL.`<br>`IF the image exceeds 5MB, THEN the service SHALL reject the upload and return 413.` |
| implementation detail | "The system shall call `saveDraft()` on a 300ms debounce" | `WHILE the editor has unsaved changes, the editor SHALL persist the draft within 1 second of the last keystroke.` |
| compound | "WHEN the user logs in, the system SHALL load their profile and send a welcome email and record the login" | three use cases |

## Authoring failures, and what each costs

| Failure | Looks like | Cost in an agent pipeline |
|---|---|---|
| **Wrong modal** | should / must / will / can / may | An agent reads a non-`shall` as optional and skips it. `must` reads as mandatory to a human but is not the EARS keyword — the linter flags it because consistency is what makes the block scannable. |
| **Compound** | two outcomes joined by "and" | One assertion for two requirements. Half can fail while the test passes. |
| **Vague adverb** | quickly, gracefully, appropriately, properly, normally, adequately, as needed | Untestable, so the agent invents the threshold and tests its own invention. |
| **Implementation detail** | names a function, a library, a debounce | Freezes the design. The builder cannot find a better way, and a refactor breaks the requirement. |
| **Negation** | "SHALL not display an error" | Hard to assert. Absence of one thing is not presence of the right thing. |
| **3+ preconditions** | `WHILE a AND b AND c, WHEN d …` | Ambiguity creeps back in through the clause order. Split, or use a decision table. |
| **Missing `IF`** | every line is `WHEN` | The failure path is unspecified, so it is untested, so it is broken. The most common defect by far. |
| **Restating the suite** | "the tests SHALL pass" | Circular. That is a gate, not a requirement. |

## Non-functional requirements

EARS is unsuitable for requirements that cannot be expressed as conditional behavior, or that
are better represented as mathematical formulas, decision tables, or state diagrams. Do not
force those. Either reference the artifact from a UC —

```
UC-7  WHEN a request exceeds the quotas in docs/limits.md, the API SHALL return 429.
```

— or accept that the criterion is a reviewer's judgement rather than a test, and put it in the
request prose instead of the `## Use cases` block. Mixing untestable lines into the block is
what makes a coverage report lie.

## Tooling note

There is no official EARS validator. Kiro ships a "Refine" function that restructures
hand-written EARS. GitHub's spec-kit has an open feature request for EARS templates, a
clarification pass that suggests EARS reformulations, and a conversion command producing a
traceability matrix — closed with no maintainer commitment, so the notation is not yet native
anywhere except Kiro. `scripts/uc_trace.py --lint` in this skill is a deliberately small
substitute: it enforces the mechanically checkable rules and stays quiet about the rest.

## Sources

- [Alistair Mavin — EARS official guide](https://alistairmavin.com/ears/) — the canonical templates and ruleset
- [Mavin & Wilkinson, *Easy Approach to Requirements Syntax (EARS)*, IEEE RE'09](https://ccy05327.github.io/SDD/08-PDF/Easy%20Approach%20to%20Requirements%20Syntax%20(EARS).pdf) — the original paper
- [Easy Approach to Requirements Syntax — Wikipedia](https://en.wikipedia.org/wiki/Easy_Approach_to_Requirements_Syntax) — adoption, limitations
- [EARS Notation: Write Clear, Testable Requirements — Modern Requirements](https://www.modernrequirements.com/blogs/ears-notation-the-practical-guide/)
- [Writing clear requirements with EARS — TraceUnified](https://www.traceunified.com/guides/writing-clear-requirements-ears)
- [EARS integration request — github/spec-kit#1356](https://github.com/github/spec-kit/issues/1356)
