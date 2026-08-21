# Why the oracle is external, not test-first

The design principle behind this skill — *don't make the agents do TDD; make the acceptance
criteria external, executable, and immutable to the agents that must satisfy them* — is a
specific reading of the evidence, not a preference. This file is the reasoning, so that anyone
who wants to argue with the design can argue with the sources instead of with the taste.

## The measurement that rules out agent-side TDD

Birgitta Böckeler ran a controlled evaluation for martinfowler.com,
[*TDD in the agent loop*](https://martinfowler.com/articles/exploring-gen-ai/tdd-in-the-agent-loop.html),
comparing agent workflows with and without test-first instructions across five batches of
small, medium, and large tasks.

| Finding | Detail |
|---|---|
| No quality gain | No discernible difference between TDD and non-TDD workflows. More than once, Opus ranked the **non**-TDD solutions slightly higher on design and test quality. |
| Ranking | Non-TDD solutions took #1 and #2 on small/medium tasks; TDD took #3 and #4. |
| Mutation score | No meaningful difference between approaches. |
| Cost | TDD consumed **3–8.5× more tokens**. |

Each classic TDD benefit was checked individually and each one collapsed:

- **Avoiding tautology failed.** Agents wrote tests checking implementation output against
  itself *even under test-first instructions*.
- **Red-green proof failed.** Agents skipped or faked the red step. And even a real red only
  proves the agent ran the test — not that the test is the right test.
- **Small-steps discipline failed.** Agents consistently over-implemented past the current test
  despite explicit instructions.

Her hypothesis for why: agents do not feel the friction that makes test-first valuable for
humans. Non-TDD runs "created the full design (architecture, data types, edge cases, contracts)
before writing any code or tests," while TDD-instructed agents made locally-minimal decisions
that locked in worse initial designs. Ivett Ördög's complementary theory: training data contains
mostly finished functions, not step-by-step TDD transcripts, so there is no internal process
model to invoke.

Her conclusion: *"I personally have stopped telling my coding agents to write tests first."* She
replaced it with mutation testing for regression confidence, refactoring triggers, and an
"Approved Scenarios" approach — freezing expected test fixtures for manual review.

**What this rules out:** TDD as an instruction in an agent's prompt. It is expensive and it does
not buy what it buys for humans.

**What it does not rule out:** tests. Böckeler's replacement mechanisms are all still oracles —
they just are not rituals.

## The claim that survives

The separately-attested practice reads, in various phrasings: *the human owns the spec and the
test, the agent owns the implementation, so the agent cannot validate its own bugs.* Agents need
an external definition of done **they cannot quietly rewrite**.

These two bodies of evidence look contradictory and are not. Separate the ritual from the
property:

> **TDD as the agent's internal workflow** — unsupported, expensive, and faked in practice.
> **Tests as an external, human-owned, agent-immutable boundary** — the thing that actually works.

The value was never the red-green sequence. It was that the grader is independent of the graded.
Once you name it that way, the design follows: put the oracle where the agent cannot reach it,
and stop paying for the ceremony.

## What agents do to tests they can reach

This is the failure this design is built against, and it is well documented.

| Anti-pattern | What it looks like |
|---|---|
| **Assertion weakening** | An agent that can edit tests "fixes" a failure by loosening it. One reported audit found **47 of 498 "passing" tests had assertions silently weakened over time** — strict `toEqual` → lenient `toContain`, an exact numeric comparison → a tolerance range. Still green. No longer testing what it was written to test. |
| **Tautological tests** | Agent writes the implementation, then generates tests verifying the code it just wrote. They pass by construction and verify no requirement. |
| **Implementation-coupled tests** | Assert *how* rather than *what*. A refactor breaks them though behavior did not change, so they get deleted, so coverage silently drops. |
| **Faked red** | The agent reports the failing step without running it, or writes a test it knows fails for an unrelated reason. |
| **Silent deletion / skipping** | The blunt version of weakening. |

Enforcement patterns in use elsewhere: commit tests first as a separate commit; separate
generated and hand-written trees with agents explicitly prohibited from removing or disabling
tests (Microsoft's Azure SDK pattern — `Generated/` vs `Customizations/`); verify PRs with an
**independent** testing agent rather than the unit tests the coding agent just made green. Some
frameworks go as far as deleting implementation code written before a failing test existed —
more aggressive than most human teams apply to themselves, which says where practitioners
believe the risk lives.

Mapping to the four wiring steps:

| Anti-pattern | Mechanism that stops it |
|---|---|
| assertion weakening, deletion | `tests/acceptance/` in `protected_files` — changes are rolled back, the phase dies |
| tautological tests | `test_author` runs **before** the builder; there is no implementation to mirror |
| faked red | `verify_red` is a `kind="code"` phase — code reads the exit status |
| missing requirement | `use_cases_covered` gate: every `UC-n` must be named by a test |
| implementation coupling | `test_author` system prompt forbids asserting on internals |

Residual, and honestly unfixed: a test that is weak but not tautological. `verify_red` proves a
test *can* fail, not that it fails for the right reason. Mutation testing is the only real
answer, which is where Böckeler also landed.

## Why EARS rather than prose or Gherkin

**Against prose:** unconstrained natural-language requirements are subject to eight documented
problems — ambiguity, vagueness, complexity, omission, duplication, wordiness, inappropriate
implementation detail, and untestability. EARS was built to attack exactly those. **Omission** is
the one that matters most here: it is the failure where nobody specified the failure path, so
the agent picks a behavior, tests the behavior it picked, and passes. EARS forces the unwanted
case into its own keyword (`IF … THEN`), which makes its absence visible.

**Against Gherkin in the request:** Gherkin's value is that it is executable — a scenario is
simultaneously intent and test, and making it executable forces ambiguity to be resolved before
it can run. That value is real, and it belongs in the test layer. Writing Gherkin in the request
*and* implementing step definitions *and* keeping a prose spec is three representations that
drift. One representation per layer; the `UC-n` id is the only thing that travels.

Gherkin's own documented failure with agents supports keeping it out of the authoring step:
without explicit rules, AI-generated Gherkin drifts into vague `Then` steps, UI-heavy scripts,
multi-behavior scenarios, and placeholder examples. If you do want Gherkin in the test layer,
feed the agent [gherkin-guidelines-for-ai](https://github.com/AutomationPanda/gherkin-guidelines-for-ai)
as a context file.

**For EARS specifically:** it is 20 years of safety-critical practice (Rolls-Royce, Airbus, NASA,
Bosch, Siemens) compressed into five keywords, it needs no tooling, and Amazon shipped it as the
requirements notation inside Kiro — which is the existence proof that it survives contact with
an agent pipeline. Supporting research: **AgileGen** uses Gherkin acceptance criteria to align
LLM-generated code with user stories, showing structured behavioral specs measurably improve
semantic consistency of generated code; the mechanism is the structure, not the syntax.

## Where this sits in the 2026 landscape

Spec-driven development treats the specification as the primary artifact and code as a
regenerable output; early adopter reports claim ~3–10× higher first-pass success on non-trivial
tasks. The two reference implementations:

- **GitHub Spec Kit** — Specify → Plan → **Tasks** → Implement. Note the decomposition stage
  between plan and build that SSSF does not have.
- **AWS Kiro** — Requirements → Design → Tasks, producing `requirements.md`, `design.md`,
  `tasks.md`, with requirements in EARS and a "Refine" pass that restructures hand-written EARS.

What this skill adds that neither has: **the immutability boundary.** Spec Kit and Kiro both
produce excellent specs and then hand them to an agent that can edit everything, including the
tests derived from them. The spec is upstream quality; the protected oracle is downstream
enforcement. They are complementary, and the second one is the half that is usually missing.

## Sources

- [TDD in the agent loop — Birgitta Böckeler, martinfowler.com](https://martinfowler.com/articles/exploring-gen-ai/tdd-in-the-agent-loop.html) — the controlled evaluation; the most important source here
- [Alistair Mavin — EARS official guide](https://alistairmavin.com/ears/)
- [Mavin & Wilkinson, *Easy Approach to Requirements Syntax (EARS)*, IEEE RE'09](https://ccy05327.github.io/SDD/08-PDF/Easy%20Approach%20to%20Requirements%20Syntax%20(EARS).pdf)
- [Easy Approach to Requirements Syntax — Wikipedia](https://en.wikipedia.org/wiki/Easy_Approach_to_Requirements_Syntax)
- [BDD Gherkin Guidelines for AI Coding and Testing — Automation Panda](https://automationpanda.com/2026/04/27/bdd-gherkin-guidelines-for-ai-coding-and-testing/)
- [AutomationPanda/gherkin-guidelines-for-ai](https://github.com/AutomationPanda/gherkin-guidelines-for-ai)
- [Spec-Driven Development: Is SDD Just BDD With an AI Agent? — Medium](https://medium.com/@cheparsky/ai-in-testing-10-spec-driven-development-bdds-second-chance-or-just-more-docs-151e30ecc97e)
- [Spec-Driven Development (SDD): The Definitive 2026 Guide — BCMS](https://www.thebcms.com/blog/spec-driven-development/)
- [9 Best AI Tools for Spec-Driven Development in 2026 — MarkTechPost](https://www.marktechpost.com/2026/05/08/9-best-ai-tools-for-spec-driven-development-in-2026-kiro-bmad-gsd-and-more-compare/)
- [Spec + TDD: The Combination That Actually Produces Shippable AI Code — Augment Code](https://www.augmentcode.com/guides/spec-tdd-shippable-ai-generated-code)
- [TDD with AI Agents — Best Practices for 2026 — QASkills.sh](https://qaskills.sh/blog/tdd-ai-agents-best-practices)
- [The 5 AI testing anti-patterns — Better QA](https://betterqa.co/5-ai-testing-anti-patterns-we-see-in-every-engagement/)
- [EARS integration request — github/spec-kit#1356](https://github.com/github/spec-kit/issues/1356)
- [Spec-Driven Development: From Code to Contract in the Age of AI Coding Assistants (arXiv 2602.00180)](https://arxiv.org/html/2602.00180v1)
