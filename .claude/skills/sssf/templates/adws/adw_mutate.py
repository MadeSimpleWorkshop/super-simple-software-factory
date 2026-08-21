#!/usr/bin/env -S uv run
# /// script
# dependencies = ["pydantic", "python-dotenv", "pyyaml", "rich"]
# ///
"""ADW Mutate — measure whether the acceptance oracle can actually detect a wrong build.

Usage:
    uv run adws/adw_mutate.py ["why this run"] [--config <path>] [--adw-id <id>]

Phases: engineer(request) -> code(mutation)

No agents. Every other check on an acceptance suite *argues* that it grades something;
this one demonstrates it. Break the implementation on purpose, re-run the suite, and
count what it fails to notice. A surviving mutant is a hole in the oracle, shown rather
than suspected.

It is NOT part of adw_usecase_sdlc, and that is structural rather than a matter of
patience:

  - it needs the implementation, so it can only run after the build — by which point the
    run it would have judged is already over. It cannot save a run, only report on the
    last one;
  - runtime is the suite times the mutant count, which is minutes to hours against a
    chain measured in seconds.

Run it nightly, or in CI, over the acceptance suite alone. Treat the score as a trend:
a drop after a run is the signal to go read what the test_author wrote, usually a test
that covers a line without asserting on it.

What it does NOT prove: that the tests assert the USE CASE. A suite can score 100%
against an implementation that solves the wrong problem correctly. This grades the tests
against the code; only the oracle review and a human grade them against the request.

Wire `quality.mutation` first — and put the threshold in the MUTATION TOOL's own config
(Stryker `thresholds.break`, PIT `mutationThreshold`, mutmut's exit code), not here. One
threshold, in the place the tool already reads, cannot drift out of step with a second.
"""

import argparse
import sys

from adw_modules import agents, quality, session, utils
from adw_modules.data_types import PhaseParams

REQUIRED_AGENTS: list[str] = []          # no agents — this chain is entirely code


def main(prompt: str, config: str = "adws/adw_sssf_config/sssf.config.yaml",
         adw_id: str | None = None) -> int:
    cfg = agents.load_config(config)
    agents.validate(cfg, REQUIRED_AGENTS)
    run = session.ensure(cfg, adw_id)

    with run.phase(PhaseParams(name="request", kind="engineer", owner=run.engineer,
                               description="Record what is being measured and why")) as ph:
        ph.log(input=prompt)

    with run.phase(PhaseParams(name="mutation", kind="code", owner="quality",
                               description="Break the implementation on purpose and count "
                                           "what the acceptance suite fails to notice — a "
                                           "surviving mutant is a hole in the oracle")) as ph:
        result = quality.run_mutation(run)
        passed = sum(1 for check in result.checks if check.passed)
        ph.log(passed=result.passed, checks=f"{passed}/{len(result.checks)}",
               artifacts=", ".join(result.artifacts))

    return run.finish(
        accepted=result.passed,
        reason="mutants survived — the acceptance suite passes against code it should "
               "have rejected. Read the survivor list: a boundary mutant means no test "
               "at the boundary, a whole function surviving means it is executed but "
               "never asserted on, and NoCoverage means the builder shipped behavior no "
               "use case asked for.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", nargs="?", default="nightly oracle strength check",
                        help="inline text or a path to a prompt file")
    parser.add_argument("--config", default="adws/adw_sssf_config/sssf.config.yaml")
    parser.add_argument("--adw-id", default=None, help="join or pin an existing session")
    args = parser.parse_args()
    sys.exit(main(utils.resolve_prompt(args.prompt), args.config, args.adw_id))
