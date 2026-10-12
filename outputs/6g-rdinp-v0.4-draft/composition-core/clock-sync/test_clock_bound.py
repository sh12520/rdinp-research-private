#!/usr/bin/env python3
from __future__ import print_function

import json
import pathlib
import sys
import unittest

from clock_bound import derive_certificate, derive_sample_interval


HERE = pathlib.Path(__file__).resolve().parent


def sample(sequence, base, theta, request_delay, response_delay, processing=200000):
    c1 = base
    s2 = c1 + request_delay + theta
    s3 = s2 + processing
    c4 = s3 - theta + response_delay
    return {
        "sequence": sequence,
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


class ClockBoundTests(unittest.TestCase):
    def test_positive_interval_contains_true_offset(self):
        theta = 3000000
        raw = sample(1, 1000000000, theta, 2000000, 3000000)
        lower, upper, valid = derive_sample_interval(raw, 5000000, 100000)
        self.assertTrue(valid)
        self.assertLessEqual(lower, theta)
        self.assertGreaterEqual(upper, theta)

    def test_positive_certificate_and_drift_allowance(self):
        samples = [
            sample(1, 1000000000, 3000000, 2000000, 3000000),
            sample(2, 1100000000, 3000000, 3500000, 1500000),
            sample(3, 1200000000, 3000000, 2500000, 2500000),
        ]
        cert = derive_certificate(samples, contract("clock-positive"))
        self.assertTrue(cert["valid"])
        self.assertEqual(cert["driftAllowanceNs"], 20000)
        self.assertLessEqual(cert["certifiedAbsoluteOffsetAtExpiryNs"], 10000000)
        self.assertEqual(cert["errors"], [])

    def test_offset_above_profile_is_rejected(self):
        samples = [sample(1, 1000000000, 15000000, 2500000, 2500000)]
        cert = derive_certificate(samples, contract("clock-offset-fail"))
        self.assertFalse(cert["valid"])
        self.assertIn("profile-clock-offset-bound-exceeded", cert["errors"])

    def test_inconsistent_timestamps_are_rejected(self):
        raw = sample(1, 1000000000, 3000000, 2000000, 3000000)
        raw["clientReceiveNs"] = raw["clientSendNs"] - 1
        cert = derive_certificate([raw], contract("clock-order-fail"))
        self.assertFalse(cert["valid"])
        self.assertTrue(any("non-monotonic" in item for item in cert["errors"]))

    def test_cross_sample_empty_intersection_is_rejected(self):
        samples = [
            sample(1, 1000000000, -8000000, 100000, 100000),
            sample(2, 1100000000, 8000000, 100000, 100000),
        ]
        cert = derive_certificate(samples, contract("clock-intersection-fail", 20000000))
        self.assertFalse(cert["valid"])
        self.assertIn("empty-cross-sample-intersection", cert["errors"])


def write_examples():
    target = HERE / "examples"
    target.mkdir(exist_ok=True)
    positive = derive_certificate([
        sample(1, 1000000000, 3000000, 2000000, 3000000),
        sample(2, 1100000000, 3000000, 3500000, 1500000),
        sample(3, 1200000000, 3000000, 2500000, 2500000),
    ], contract("clock-positive"))
    excessive = derive_certificate([
        sample(1, 1000000000, 15000000, 2500000, 2500000)
    ], contract("clock-offset-fail"))
    (target / "clock-certificate-valid.json").write_text(
        json.dumps(positive, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (target / "clock-certificate-offset-rejected.json").write_text(
        json.dumps(excessive, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_examples()
    unittest.main(verbosity=2)

