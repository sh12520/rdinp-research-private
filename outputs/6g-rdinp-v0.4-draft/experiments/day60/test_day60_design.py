#!/usr/bin/env python3
"""Regression gates for the Day60 composition design freeze."""

from __future__ import print_function

import unittest
from collections import Counter

from composition_oracle import (
    BASE_CLIENT_PORT,
    expected_pcap_records,
    expected_trials,
    summarize,
    validate_rows,
)


class Day60DesignTests(unittest.TestCase):
    def setUp(self):
        self.rows = expected_trials()

    def test_exactly_72_unique_trials_and_ports(self):
        self.assertEqual(72, len(self.rows))
        self.assertEqual(72, len(set(row["trialId"] for row in self.rows)))
        self.assertEqual(
            list(range(BASE_CLIENT_PORT, BASE_CLIENT_PORT + 72)),
            [row["clientPort"] for row in self.rows],
        )

    def test_factor_balance(self):
        self.assertEqual({0: 24, 1: 24, 2: 24}, dict(Counter(
            row["B"] for row in self.rows
        )))
        self.assertEqual(
            {"BEFORE_RESERVE": 36, "AFTER_RESERVE": 36},
            dict(Counter(row["epochChangePosition"] for row in self.rows)),
        )
        self.assertEqual(
            {"REQUEST": 36, "RESPONSE": 36},
            dict(Counter(row["lossDirection"] for row in self.rows)),
        )
        self.assertEqual(
            {"IN_BOUND": 36, "B_PLUS_ONE": 36},
            dict(Counter(row["contractCase"] for row in self.rows)),
        )
        self.assertEqual(
            {1: 24, 2: 24, 3: 24},
            dict(Counter(row["replicate"] for row in self.rows)),
        )

    def test_terminal_distribution(self):
        self.assertEqual(
            {
                "RESOURCE_COMMITTED": 18,
                "RESOURCE_REJECTED": 18,
                "ASSUMPTION_BOUND_EXCEEDED": 36,
            },
            summarize(self.rows)["byOutcome"],
        )

    def test_resource_effect_distribution(self):
        self.assertEqual(
            {
                "REJECT_ONCE": 27,
                "RESERVE_COMMIT_ONCE": 18,
                "NONE": 18,
                "RESERVE_EXPIRE_ONCE": 9,
            },
            summarize(self.rows)["byResourceEffect"],
        )

    def test_b_plus_one_never_commits_or_leaves_orphan(self):
        breach_rows = [
            row for row in self.rows if row["contractCase"] == "B_PLUS_ONE"
        ]
        self.assertEqual(36, len(breach_rows))
        for row in breach_rows:
            self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", row["expectedOutcome"])
            self.assertNotEqual("RESERVE_COMMIT_ONCE", row["expectedResourceEffect"])

    def test_request_breach_does_not_fake_server_agreement(self):
        unaware = [
            row for row in self.rows
            if row["contractCase"] == "B_PLUS_ONE"
            and row["lossDirection"] == "REQUEST"
        ]
        self.assertEqual(18, len(unaware))
        self.assertTrue(all(
            row["serverObservationRequired"] == "false" for row in unaware
        ))
        self.assertTrue(all(row["agreementRequired"] == "false" for row in unaware))

    def test_in_bound_requires_agreement_and_deliberate_replay(self):
        bounded = [row for row in self.rows if row["contractCase"] == "IN_BOUND"]
        self.assertEqual(36, len(bounded))
        self.assertTrue(all(row["agreementRequired"] == "true" for row in bounded))
        self.assertTrue(all(row["expectedIntentReplayCount"] == 1 for row in bounded))

    def test_epoch_transition_reachability(self):
        self.assertEqual(
            {"true": 63, "false": 9},
            summarize(self.rows)["epochTransitions"],
        )

    def test_exact_pcap_formulas_and_aggregate(self):
        self.assertEqual(8, expected_pcap_records(0, "BEFORE_RESERVE", "REQUEST", "IN_BOUND"))
        self.assertEqual(14, expected_pcap_records(2, "BEFORE_RESERVE", "RESPONSE", "IN_BOUND"))
        self.assertEqual(18, expected_pcap_records(2, "AFTER_RESERVE", "REQUEST", "IN_BOUND"))
        self.assertEqual(22, expected_pcap_records(2, "AFTER_RESERVE", "RESPONSE", "IN_BOUND"))
        self.assertEqual(3, expected_pcap_records(2, "BEFORE_RESERVE", "REQUEST", "B_PLUS_ONE"))
        self.assertEqual(9, expected_pcap_records(2, "AFTER_RESERVE", "RESPONSE", "B_PLUS_ONE"))
        summary = summarize(self.rows)
        self.assertEqual(648, summary["expectedAggregatePcapRecords"])
        self.assertEqual({0: 168, 1: 216, 2: 264}, summary["pcapRecordsByBound"])

    def test_timing_formula(self):
        for row in self.rows:
            self.assertEqual(70 + 50 * row["B"], row["responseGuardMs"])
            self.assertEqual(90 + 50 * row["B"], row["terminalDeadlineMs"])

    def test_exact_oracle_accepts_frozen_plan(self):
        self.assertEqual([], validate_rows(self.rows))

    def test_exact_oracle_rejects_mutation(self):
        mutated = [dict(row) for row in self.rows]
        mutated[0]["expectedPcapPacketCount"] += 1
        errors = validate_rows(mutated)
        self.assertTrue(errors)
        self.assertTrue(any("expectedPcapPacketCount" in error for error in errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)

