from __future__ import annotations

import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "reference"
DAY26 = ROOT / "experiments" / "day26"
sys.path.insert(0, str(REFERENCE))
sys.path.insert(0, str(DAY26))

from profile_lifecycle import (  # noqa: E402
    LifecycleError,
    calculate_directional_bound_ms,
    calculate_secure_directional_bound_ms,
    validate_canonical_message_size,
)
from secure_bound_simulator import boundary_cases, secure_bound_ms, transport_bound_ms  # noqa: E402
from run_secure_bound_study import profiles  # noqa: E402


def guarantee_profile(profile):
    return {
        "maxConsecutiveLossesIR": profile.max_consecutive_losses,
        "maxConsecutiveLossesRI": profile.max_consecutive_losses,
        "retryIntervalMsIR": profile.retry_interval_ms,
        "retryIntervalMsRI": profile.retry_interval_ms,
        "maxOneWayDelayMsIR": profile.max_one_way_delay_ms,
        "maxOneWayDelayMsRI": profile.max_one_way_delay_ms,
        "maxReceiverProcessingTimeMsIR": profile.max_processing_ms,
        "maxReceiverProcessingTimeMsRI": profile.max_processing_ms,
        "maxClockSkewMs": profile.max_clock_skew_ms,
        "maxSenderSecurityProcessingTimeMsIR": profile.max_security_processing_ms,
        "maxSenderSecurityProcessingTimeMsRI": profile.max_security_processing_ms,
        "maxCanonicalMessageBytesIR": profile.max_canonical_message_bytes,
        "maxCanonicalMessageBytesRI": profile.max_canonical_message_bytes,
        "securityProfileId": "RDINP-JWS-ES256-JCS-2026A",
        "signatureFormat": "JWS-COMPACT-DETACHED",
        "signatureAlgorithm": "ES256",
        "cryptoTimingEvidenceId": "conformance-finite-domain",
        "keyResolutionMode": "PRELOADED_OR_BOUNDED",
        "assuranceClass": "LOWER_LAYER_DETERMINISTIC",
        "eligibleForDeterministicAdmission": True,
        "validUntil": "2026-09-10T00:00:00Z",
    }


class SecureTimingConformanceTests(unittest.TestCase):
    def test_reference_formulas_match_all_2916_profiles(self):
        for _, profile in profiles():
            gp = guarantee_profile(profile)
            self.assertEqual(transport_bound_ms(profile), calculate_directional_bound_ms(gp, "IR"))
            self.assertEqual(secure_bound_ms(profile), calculate_secure_directional_bound_ms(gp, "IR"))

    def test_secure_equality_and_h_minus_one(self):
        for _, profile in profiles():
            exact, short, *_ = boundary_cases(profile)
            self.assertEqual("DELIVERED_AND_PROCESSED", exact["outcome"])
            self.assertEqual("REJECTED_BEFORE_SIGN", short["outcome"])

    def test_legacy_formula_fails_for_every_positive_s_profile(self):
        failures = 0
        for _, profile in profiles():
            legacy = boundary_cases(profile)[2]
            if profile.max_security_processing_ms > 0:
                self.assertEqual("TIME_BUDGET_EXCEEDED", legacy["reasonCode"])
                failures += 1
        self.assertEqual(1944, failures)

    def test_message_size_equality_is_inclusive_and_plus_one_rejects(self):
        for _, profile in profiles():
            exact, too_large = boundary_cases(profile)[4:6]
            self.assertEqual(1, exact["successClaim"])
            self.assertEqual("MESSAGE_SIZE_LIMIT_EXCEEDED", too_large["reasonCode"])
            gp = guarantee_profile(profile)
            validate_canonical_message_size(gp, "IR", profile.max_canonical_message_bytes)
            with self.assertRaisesRegex(LifecycleError, "MESSAGE_SIZE_LIMIT_EXCEEDED"):
                validate_canonical_message_size(gp, "IR", profile.max_canonical_message_bytes + 1)

    def test_security_and_network_plus_one_cases_fail_closed(self):
        for _, profile in profiles():
            for row in boundary_cases(profile)[3:4] + boundary_cases(profile)[6:]:
                self.assertEqual("ASSUMPTION_BOUND_EXCEEDED", row["reasonCode"])
                self.assertEqual(0, row["successClaim"])
                self.assertEqual(0, row["deadlineViolation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
