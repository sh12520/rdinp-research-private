#!/usr/bin/env python3
from __future__ import print_function

import itertools
import json
import pathlib
import sys
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common"))

from clock_bound import derive_certificate, derive_sample_interval
from retry_budget import minimum_delivered_requests, round_trip_attempt_budget


def has_bounded_loss_run(pattern, burst_bound):
    run = 0
    for delivered in pattern:
        if delivered:
            run = 0
        else:
            run += 1
            if run > burst_bound:
                return False
    return True


def sample(sequence, base, theta, request_delay, response_delay, attempt=1, processing=200000):
    c1 = base
    s2 = c1 + request_delay + theta
    s3 = s2 + processing
    c4 = s3 - theta + response_delay
    return {
        "sequence": sequence,
        "attempt": attempt,
        "clientSendNs": c1,
        "serverReceiveNs": s2,
        "serverSendNs": s3,
        "clientReceiveNs": c4,
    }


def contract(name, max_offset=10000000):
    return {
        "certificateId": name,
        "initiatorId": "agent-a",
        "responderId": "agent-b",
        "maxOneWayDelayNs": 5000000,
        "timestampErrorNs": 100000,
        "maxRelativeDriftPpm": 20.0,
        "validForNs": 1000000000,
        "profileMaxClockOffsetNs": max_offset,
    }


class RetryBudgetTests(unittest.TestCase):
    def test_budget_values(self):
        self.assertEqual(round_trip_attempt_budget(0), 1)
        self.assertEqual(round_trip_attempt_budget(1), 4)
        self.assertEqual(round_trip_attempt_budget(2), 9)
        self.assertEqual(round_trip_attempt_budget(3), 16)

    def test_exhaustive_two_direction_guarantee_through_b2(self):
        for burst_bound in range(3):
            attempts = round_trip_attempt_budget(burst_bound)
            minimum_requests = burst_bound + 1
            for request_pattern in itertools.product((False, True), repeat=attempts):
                if not has_bounded_loss_run(request_pattern, burst_bound):
                    continue
                delivered_requests = sum(1 for item in request_pattern if item)
                self.assertGreaterEqual(delivered_requests, minimum_requests)
            for response_pattern in itertools.product((False, True), repeat=minimum_requests):
                if has_bounded_loss_run(response_pattern, burst_bound):
                    self.assertTrue(any(response_pattern))

    def test_b2_eight_attempts_are_not_sufficient(self):
        request_pattern = (False, False, True, False, False, True, False, False)
        self.assertTrue(has_bounded_loss_run(request_pattern, 2))
        self.assertEqual(sum(request_pattern), 2)
        response_pattern = (False, False)
        self.assertTrue(has_bounded_loss_run(response_pattern, 2))
        self.assertFalse(any(response_pattern))

    def test_minimum_delivered_requests(self):
        self.assertEqual(minimum_delivered_requests(9, 2), 3)


class ClockBoundTests(unittest.TestCase):
    def test_interval_contains_true_offset(self):
        theta = 3000000
        raw = sample(1, 1000000000, theta, 2000000, 3000000)
        lower, upper, valid = derive_sample_interval(raw, 5000000, 100000)
        self.assertTrue(valid)
        self.assertLessEqual(lower, theta)
        self.assertGreaterEqual(upper, theta)

    def test_certificate_and_drift_allowance(self):
        samples = [
            sample(1, 1000000000, 3000000, 2000000, 3000000, 1),
            sample(2, 1100000000, 3000000, 3500000, 1500000, 2),
            sample(3, 1200000000, 3000000, 2500000, 2500000, 1),
        ]
        cert = derive_certificate(samples, contract("clock-positive"))
        self.assertTrue(cert["valid"])
        self.assertEqual(cert["driftAllowanceNs"], 20000)
        self.assertEqual([item["attempt"] for item in cert["samples"]], [1, 2, 1])

    def test_offset_above_profile_is_rejected(self):
        cert = derive_certificate(
            [sample(1, 1000000000, 15000000, 2500000, 2500000)],
            contract("clock-offset-fail"))
        self.assertFalse(cert["valid"])
        self.assertIn("profile-clock-offset-bound-exceeded", cert["errors"])


class PackageStaticTests(unittest.TestCase):
    def test_schema_and_plan_are_json_or_present(self):
        schema = json.loads((ROOT / "common" / "bounded-clock-certificate.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["type"], "object")
        self.assertTrue((ROOT / "BOUNDED-RETRY-DERIVATION.md").is_file())

    def test_wrappers_propagate_exit_status(self):
        windows = (ROOT / "windows" / "Run-ClientOnce.ps1").read_text(encoding="utf-8")
        linux = (ROOT / "linux" / "run-server-once.sh").read_text(encoding="utf-8")
        self.assertIn("exit $finalExit", windows)
        self.assertIn('exit "$SERVER_EXIT"', linux)

    def test_server_has_all_bounded_termination_paths(self):
        server = (ROOT / "common" / "clock_probe_server.py").read_text(encoding="utf-8")
        self.assertIn("ready-timeout", server)
        self.assertIn("session-timeout", server)
        self.assertIn("finish-linger-complete", server)
        self.assertIn("SERVER_DUPLICATE_REPLAY", server)


if __name__ == "__main__":
    unittest.main(verbosity=2)
