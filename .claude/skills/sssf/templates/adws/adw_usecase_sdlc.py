#!/usr/bin/env -S uv run
# /// script
# dependencies = ["pydantic", "python-dotenv", "pyyaml", "rich"]
# ///
"""ADW Use-Case SDLC — prove the oracle grades, THEN build against it.

Usage:
    uv run adws/adw_usecase_sdlc.py requests/<name>.md [--config <path>] [--adw-id <id>]

Phases: engineer(request) -> planner -> test_author
        [-> code(oracle_lint) -> code(verify_red) -> oracle_reviewer
         -> test_author(oracle_fix) ... bounded 2]
        -> builder [-> code(test) -> builder(fix) ... bounded 3]
        -> code(quality) -> reviewer -> git(commit) -> documenter

Do not make the agents do TDD. Make the acceptance criteria external, executable, and
immutable to the agents that must satisfy them. TDD as an agent workflow has been
measured and does not pay — no quality gain, several times the tokens, and agents skip
or fake the red step. What holds up is an oracle the agent cannot edit. The value was
never the red-green ritual; it is the independence of the grader.

So: the acceptance suite is written first, by an agent that has not seen an
implementation, into `tests/acceptance/` — which is in `protected_files`, so the builder
cannot touch the thing that grades it.

Then the oracle must survive three questions before a single builder token is spent,
each answering what the one before it cannot:

    oracle_lint    do the assertions pin a VALUE, or merely an existence?   code, ms
    verify_red     does every test fail INDIVIDUALLY, right now?            code, one run
    oracle_review  would it fail against a WRONG build, or only no build?   agent

None is sufficient alone. A test asserting `not.toBeNull()` passes verify_red and fails
the lint. A perfect assertion in a file with a bad import passes the lint and fails
verify_red. A test pinning the wrong value passes both and fails the review.

An exhausted oracle loop fails the run BEFORE the build — the cheapest possible failure,
against discovering the same weakness after paying for the implementation.

Requires: a `## Use cases` section in the request (see the `use-cases` skill), the
`test_author` and `oracle_reviewer` agents in the roster, `tests/acceptance/` in
`protected_files` AND tracked by git, and `quality.acceptance` wired to a runner that
emits JUnit XML.
"""

import argparse
import sys

from adw_modules import agents, gates, git_helper, quality, session, utils
from adw_modules.data_types import (AcceptanceOutput, AgentCall, BuildOutput, DocumentOutput,
                                    OracleReviewOutput, PhaseParams, PlanOutput, ReviewOutput)

REQUIRED_AGENTS = ["planner", "test_author", "oracle_reviewer", "builder", "reviewer",
                   "documenter"]
MAX_FIX_LOOPS = 3
MAX_ORACLE_LOOPS = 2


def main(prompt: str, config: str = "adws/adw_sssf_config/sssf.config.yaml",
         adw_id: str | None = None) -> int:
    cfg = agents.load_config(config)
    agents.validate(cfg, REQUIRED_AGENTS)
    run = session.ensure(cfg, adw_id)

    use_case_ids = gates.use_case_ids(prompt)
    if not use_case_ids:
        # Fail here rather than degrade to adw_plan_build_test: this chain's entire
        # value is enforcing use cases, and quietly running without any would produce a
        # green run that proved nothing while looking like it proved everything.
        run.console.note("no UC-n lines in the request. This chain has nothing to enforce "
                         "— add a `## Use cases` section, or run adw_plan_build_test.")
        return run.finish(accepted=False, reason="the request declares no use cases")
    covered = gates.use_cases_covered(prompt)

    def record(ph, result) -> None:
        passed = sum(1 for check in result.checks if check.passed)
        ph.log(passed=result.passed, checks=f"{passed}/{len(result.checks)}",
               artifacts=", ".join(result.artifacts))

    with run.phase(PhaseParams(name="request", kind="engineer", owner=run.engineer,
                               description="Capture the ask and pin the use cases every "
                                           "later phase is measured against")) as ph:
        ph.log(input=prompt, use_cases=", ".join(use_case_ids))

    with run.phase(PhaseParams(name="use_case_lint", kind="code", owner="quality",
                               description="Check the use cases are testable before anyone "
                                           "plans against them — a vague SHALL is a green "
                                           "run that proved nothing")) as ph:
        form = quality.use_case_lint(run, prompt)
        record(ph, form)
        if not form.passed:
            raise RuntimeError("the use cases are not testable as written:\n"
                               + "\n".join(form.failures))

    with run.phase(PhaseParams(name="plan", kind="agent", owner="planner",
                               description="Turn the request into an implementable plan, "
                                           "carrying every use case id through")) as ph:
        plan = ph.call(AgentCall(output_type=PlanOutput, prompt=prompt,
                                 gates=[gates.artifacts_exist, gates.files_non_empty]))

    with run.phase(PhaseParams(name="acceptance", kind="agent", owner="test_author",
                               description="Write one executable test per use case, before "
                                           "any implementation exists to mirror")) as ph:
        oracle = ph.call(AgentCall(output_type=AcceptanceOutput, prompt=prompt, previous=plan,
                                   gates=[gates.artifacts_exist, gates.files_non_empty,
                                          covered]))

    for i in range(1, MAX_ORACLE_LOOPS + 1):
        # Cheapest question first: milliseconds, and it rejects the whole class of
        # assertions that would otherwise sail through the suite run underneath it.
        with run.phase(PhaseParams(name=f"oracle_lint_{i}", kind="code", owner="quality",
                                   description="Reject assertions that pin existence rather "
                                               "than value — they go red before the feature "
                                               "exists and green after it exists wrongly")) as ph:
            strength = quality.assertion_strength(run, prompt)
            record(ph, strength)
            if not strength.passed:
                raise RuntimeError("the acceptance suite asserts existence, not behavior:\n"
                                   + "\n".join(strength.failures))

        with run.phase(PhaseParams(name=f"verify_red_{i}", kind="code", owner="quality",
                                   description="Prove every acceptance test fails on its own "
                                               "before anything is built — a test that passes "
                                               "against an unbuilt feature is testing the "
                                               "wrong thing")) as ph:
            quality.run_acceptance(run)
            collected, red, not_red = quality.red_report(run)
            # An invariant use case pins behavior that already exists, so its test is
            # SUPPOSED to pass here. The author declares which ones; this phase checks
            # the claim in both directions.
            invariant = {u.split(":", 1)[0].strip() for u in oracle.already_passing}
            def _uc(name):
                return next((u for u in use_case_ids if u in name), None)
            unexpected_green = [n for n in not_red if _uc(n) not in invariant]
            broken_invariant = [u for u in invariant
                                if not any(u in n for n in not_red)]
            ph.log(collected=collected, red=red, expected=len(use_case_ids),
                   invariant=", ".join(sorted(invariant)) or "none")
            if collected == 0:
                raise RuntimeError("the acceptance suite did not run — a collection or import "
                                   "error, not a red test. Nothing was proven. (Is "
                                   "quality.acceptance wired, and emitting JUnit XML?)")
            if collected < len(use_case_ids):
                raise RuntimeError(f"{collected} test(s) collected for {len(use_case_ids)} use "
                                   "case(s) — the suite is incomplete or a file failed to load")
            if unexpected_green:
                raise RuntimeError("these passed or were skipped before the implementation "
                                   "exists, so they assert nothing: "
                                   + ", ".join(unexpected_green))
            if broken_invariant:
                raise RuntimeError("declared as already-passing but RED right now, so the "
                                   "invariant is broken before anyone built anything: "
                                   + ", ".join(sorted(broken_invariant)))
            if red == 0:
                raise RuntimeError("no test is red — every use case was declared an "
                                   "invariant, so this run would build nothing and grade "
                                   "nothing")

        with run.phase(PhaseParams(name=f"oracle_review_{i}", kind="agent",
                                   owner="oracle_reviewer",
                                   description="Invent a plausible wrong build for each use "
                                               "case and check the test would fail against "
                                               "it — red on no code proves less than red on "
                                               "wrong code")) as ph:
            verdict = ph.call(AgentCall(output_type=OracleReviewOutput, prompt=prompt,
                                        previous=oracle,
                                        gates=[gates.verdict_consistent, covered]))
            ph.log(approved=verdict.approved,
                   weak=", ".join(f.requirement for f in verdict.findings if not f.met))

        if verdict.approved:
            break

        if i == MAX_ORACLE_LOOPS:
            return run.finish(accepted=False,
                              reason=f"the oracle was still weak after {MAX_ORACLE_LOOPS} "
                                     "strengthening pass(es) — no builder token was spent")

        # Back to the AUTHOR, never the builder: the finding is about the oracle, and the
        # builder must never be handed a reason to touch tests/acceptance/.
        with run.phase(PhaseParams(name=f"oracle_fix_{i}", kind="agent", owner="test_author",
                                   retries=1,
                                   description="Strengthen the assertions the review showed "
                                               "would pass against a wrong build")) as ph:
            oracle = ph.call(AgentCall(output_type=AcceptanceOutput, prompt=prompt,
                                       previous=verdict, gates=[covered]))

    with run.phase(PhaseParams(name="build", kind="agent", owner="builder",
                               description="Implement the plan until the acceptance suite "
                                           "goes green, without touching the suite")) as ph:
        previous = ph.call(AgentCall(output_type=BuildOutput, prompt=prompt, previous=oracle,
                                     gates=[gates.artifacts_exist,
                                            gates.acceptance_tests_untouched]))

    test = None
    for i in range(1, MAX_FIX_LOOPS + 1):
        with run.phase(PhaseParams(name=f"test_{i}", kind="code", owner="quality",
                                   description="Run the full suite — acceptance plus every "
                                               "existing test, so the oracle cannot be "
                                               "satisfied by breaking something else")) as ph:
            test = quality.run_tests(run)
            record(ph, test)

        if test.passed:
            break

        with run.phase(PhaseParams(name=f"fix_{i}", kind="agent", owner="builder", retries=1,
                                   description="Repair what the suite reported, from its "
                                               "verbatim output, without touching the "
                                               "acceptance tests")) as ph:
            previous = ph.call(AgentCall(output_type=BuildOutput, prompt=prompt,
                                         previous=quality.as_envelope(test, "tests"),
                                         gates=[gates.artifacts_exist,
                                                gates.acceptance_tests_untouched]))

    green = test is not None and test.passed
    approved = False

    if green:
        with run.phase(PhaseParams(name="quality", kind="code", owner="quality",
                                   description="Lint, typecheck, and build — the checks a "
                                               "passing suite does not cover")) as ph:
            checks = quality.run_quality(run)
            record(ph, checks)
        green = checks.passed

    if green:
        with run.phase(PhaseParams(name="review", kind="agent", owner="reviewer",
                                   description="Rule on each use case by id: is the behavior "
                                               "the request asked for actually there")) as ph:
            review = ph.call(AgentCall(output_type=ReviewOutput, prompt=prompt,
                                       previous=previous,
                                       gates=[gates.verdict_consistent, covered]))
            approved = review.approved

    if green and approved:
        with run.phase(PhaseParams(name="commit", kind="code", owner="git",
                                   description="Land the work only once the oracle is green "
                                               "and the reviewer has ruled on every use "
                                               "case")) as ph:
            message = previous.commit_message or f"sssf({run.adw_id}): {previous.summary}"
            ph.log(sha=git_helper.commit_all(message), message=message)

        with run.phase(PhaseParams(name="document", kind="agent", owner="documenter",
                                   description="Write up what shipped, use case by use "
                                               "case")) as ph:
            ph.call(AgentCall(output_type=DocumentOutput, prompt=prompt, previous=previous,
                              gates=[gates.artifacts_exist]))

    return run.finish(
        accepted=green and approved,
        reason=(f"the suite still failed after {MAX_FIX_LOOPS} fix attempt(s)" if not green
                else "the reviewer did not approve every use case"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", help="inline text or a path to a request file")
    parser.add_argument("--config", default="adws/adw_sssf_config/sssf.config.yaml")
    parser.add_argument("--adw-id", default=None, help="join or pin an existing session")
    args = parser.parse_args()
    sys.exit(main(utils.resolve_prompt(args.prompt), args.config, args.adw_id))
