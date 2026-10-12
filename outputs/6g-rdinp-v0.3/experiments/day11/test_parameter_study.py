from __future__ import annotations

import unittest

from run_parameter_study import (
    METHOD_BASELINE,
    METHOD_RDINP,
    deterministic_boundary_sweep,
    simulate_network_run,
    simulate_resource_run,
)


class ParameterStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boundary = deterministic_boundary_sweep()

    def test_all_boundary_profiles_match_prediction_and_budget(self):
        self.assertEqual(48, len(self.boundary))
        self.assertTrue(all(row["boundMatch"] for row in self.boundary))
        self.assertTrue(all(row["budgetMatch"] for row in self.boundary))
        self.assertTrue(all(row["deadlineMet"] for row in self.boundary))

    def test_short_deadline_is_rejected_before_transmission(self):
        result = simulate_network_run(METHOD_RDINP, 10001, 0.15, 250)
        self.assertEqual("REJECTED", result["outcome"])
        self.assertEqual(0, result["physicalTransmissions"])
        self.assertEqual(1, result["deterministicDecision"])

    def test_admissible_methods_share_same_channel_realization(self):
        for seed in range(10001, 10051):
            rdinp = simulate_network_run(METHOD_RDINP, seed, 0.30, 302)
            baseline = simulate_network_run(METHOD_BASELINE, seed, 0.30, 302)
            self.assertEqual(rdinp["confirmed"], baseline["confirmed"])
            self.assertEqual(rdinp["physicalTransmissions"], baseline["physicalTransmissions"])

    def test_rdinp_never_oversells_in_contention_grid(self):
        for agents in (2, 4, 8, 12):
            for seed in range(20001, 20101):
                result = simulate_resource_run(METHOD_RDINP, seed, agents)
                self.assertEqual(0, result["oversold"])
                self.assertLessEqual(result["committedAmount"], result["capacity"])

    def test_baseline_exposes_oversell_at_high_contention(self):
        outcomes = [simulate_resource_run(METHOD_BASELINE, seed, 12) for seed in range(20001, 20101)]
        self.assertTrue(all(row["oversold"] for row in outcomes))


if __name__ == "__main__":
    unittest.main(verbosity=2)

