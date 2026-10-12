from __future__ import annotations

import unittest
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
DAY20 = HERE.parents[0] / "day20"
sys.path.insert(0, str(DAY20))

from burst_slack_simulator import PROFILES, make_randomness, materialize_channel, MAX_ATTEMPTS  # noqa: E402
from adaptive_slack_simulator import (  # noqa: E402
    ADAPTIVE_POLICY,
    choose_slack_ms,
    predict_commit_bad_probability,
    run_adaptive_trial,
)


class AdaptiveSlackTests(unittest.TestCase):
    def test_threshold_policy_has_three_predeclared_levels(self):
        self.assertEqual(30, choose_slack_ms(0.05))
        self.assertEqual(50, choose_slack_ms(0.15))
        self.assertEqual(65, choose_slack_ms(0.50))

    def test_posterior_is_a_probability(self):
        tape = make_randomness(101)
        packets = materialize_channel(PROFILES[1], tape.initial_ir, tape.ir_attempts)
        value = predict_commit_bad_probability(PROFILES[1], packets[:1])
        self.assertGreaterEqual(value, 0.0)
        self.assertLessEqual(value, 1.0)

    def test_decision_does_not_read_future_commit_draws(self):
        first = make_randomness(202)
        changed = type(first)(
            initial_ir=first.initial_ir,
            initial_ri=first.initial_ri,
            ir_attempts=first.ir_attempts[:MAX_ATTEMPTS] + tuple(
                type(draw)(1.0 - draw.transition, 1.0 - draw.loss, 1.0 - draw.delay_fraction)
                for draw in first.ir_attempts[MAX_ATTEMPTS:]
            ),
            ri_attempts=first.ri_attempts,
            revoke_draw=first.revoke_draw,
            signing_margin_ms=first.signing_margin_ms,
            primary_demand=first.primary_demand,
            competitor_demand=first.competitor_demand,
        )
        a = run_adaptive_trial(profile=PROFILES[2], seed=202, randomness=first)
        b = run_adaptive_trial(profile=PROFILES[2], seed=202, randomness=changed)
        self.assertEqual(a["posteriorBad"], b["posteriorBad"])
        self.assertEqual(a["slackMs"], b["slackMs"])

    def test_adaptive_rows_are_never_deterministic_claims(self):
        for profile in PROFILES:
            for seed in range(300, 350):
                row = run_adaptive_trial(profile=profile, seed=seed)
                self.assertEqual(ADAPTIVE_POLICY, row["policy"])
                self.assertEqual("EMPIRICAL_PROBABILISTIC", row["assuranceClass"])
                self.assertEqual(0, row["eligibleForDeterministicAdmission"])

    def test_adaptive_uses_more_than_one_level(self):
        chosen = {
            int(run_adaptive_trial(profile=profile, seed=seed)["slackMs"])
            for profile in PROFILES
            for seed in range(500, 900)
        }
        self.assertGreaterEqual(len(chosen), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
