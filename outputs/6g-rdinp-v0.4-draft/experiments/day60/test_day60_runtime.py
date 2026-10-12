#!/usr/bin/env python3
"""Application/resource state-machine gates for Day60 Phase B1."""

from __future__ import print_function

import unittest
from collections import Counter

from composition_oracle import expected_trials
from composition_runtime import REQUESTED, ZERO, execute_trial, validate_result


class Day60RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = expected_trials()
        cls.results = [execute_trial(plan) for plan in cls.plans]

    def test_all_72_reference_trials_are_valid(self):
        self.assertEqual(72, len(self.results))
        invalid = [result for result in self.results if not result["valid"]]
        self.assertEqual([], invalid)

    def test_terminal_distribution_matches_freeze(self):
        self.assertEqual(
            {
                "RESOURCE_COMMITTED": 18,
                "RESOURCE_REJECTED": 18,
                "ASSUMPTION_BOUND_EXCEEDED": 36,
            },
            dict(Counter(result["terminalState"] for result in self.results)),
        )

    def test_exact_packet_oracle_is_648(self):
        self.assertEqual(648, sum(
            result["pcapPacketCount"] for result in self.results
        ))

    def test_no_trial_leaves_tentative_resources(self):
        self.assertTrue(all(result["tentative"] == ZERO for result in self.results))

    def test_only_in_bound_after_reserve_commits(self):
        committed = [result for result in self.results if result["committed"] == REQUESTED]
        self.assertEqual(18, len(committed))
        committed_ids = set(result["trialId"] for result in committed)
        expected_ids = set(
            plan["trialId"] for plan in self.plans
            if plan["contractCase"] == "IN_BOUND"
            and plan["epochChangePosition"] == "AFTER_RESERVE"
        )
        self.assertEqual(expected_ids, committed_ids)

    def test_duplicate_intent_has_one_semantic_effect(self):
        bounded = [
            result for plan, result in zip(self.plans, self.results)
            if plan["contractCase"] == "IN_BOUND"
        ]
        self.assertEqual(36, len(bounded))
        self.assertTrue(all(result["intentEffectCount"] == 1 for result in bounded))
        self.assertTrue(all(
            sum(1 for event in result["events"] if event["event"] == "DUPLICATE_INTENT_REPLAY") >= 1
            for result in bounded
        ))

    def test_duplicate_commit_has_one_commit_effect(self):
        committed = [result for result in self.results if result["terminalState"] == "RESOURCE_COMMITTED"]
        self.assertTrue(all(result["commitEffectCount"] == 1 for result in committed))
        self.assertTrue(all(
            sum(1 for event in result["events"] if event["event"] == "DUPLICATE_COMMIT_REPLAY") == 1
            for result in committed
        ))

    def test_response_breach_after_reserve_releases_once(self):
        selected = [
            result for plan, result in zip(self.plans, self.results)
            if plan["contractCase"] == "B_PLUS_ONE"
            and plan["lossDirection"] == "RESPONSE"
            and plan["epochChangePosition"] == "AFTER_RESERVE"
        ]
        self.assertEqual(9, len(selected))
        self.assertTrue(all(result["releaseEffectCount"] == 1 for result in selected))
        self.assertTrue(all(result["committed"] == ZERO for result in selected))

    def test_request_breach_server_unaware_and_no_effect(self):
        selected = [
            result for plan, result in zip(self.plans, self.results)
            if plan["contractCase"] == "B_PLUS_ONE"
            and plan["lossDirection"] == "REQUEST"
        ]
        self.assertEqual(18, len(selected))
        self.assertTrue(all(not result["serverObserved"] for result in selected))
        self.assertTrue(all(result["intentEffectCount"] == 0 for result in selected))
        self.assertTrue(all(result["committed"] == ZERO for result in selected))

    def test_validator_rejects_orphan_reservation(self):
        plan = self.plans[0]
        result = execute_trial(plan)
        result["tentative"] = dict(REQUESTED)
        self.assertIn("orphan-tentative-resource", validate_result(plan, result))

    def test_validator_rejects_false_commit(self):
        plan = next(plan for plan in self.plans if plan["contractCase"] == "B_PLUS_ONE")
        result = execute_trial(plan)
        result["committed"] = dict(REQUESTED)
        self.assertIn("unexpected-committed-resource", validate_result(plan, result))

    def test_validator_rejects_wire_mismatch(self):
        plan = self.plans[0]
        result = execute_trial(plan)
        result["pcapPacketCount"] += 1
        self.assertIn("pcap-packet-count", validate_result(plan, result))


if __name__ == "__main__":
    unittest.main(verbosity=2)

