#!/usr/bin/env python3
"""Tests for canonical wire-size boundary vectors in the v3b2 candidate."""
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from build_rdinp_v3b2_wire_vectors import (
    MAX_WIRE_BYTES,
    SCHEMA,
    VALIDATOR,
    build,
    canonical_json_bytes,
    candidate_vectors,
)


HERE = Path(__file__).resolve().parent
VECTOR_PATH = HERE / "rdinp-v3b0-finalize-transfer-v3b2-wire-vectors-v1-20260924.json"


class WireVectorTests(unittest.TestCase):
    def test_schema_is_valid_and_exactly_ten_message_types_are_covered(self):
        Draft202012Validator.check_schema(SCHEMA)
        result = build()
        self.assertEqual(result["messageTypeCount"], 10)
        self.assertEqual(set(result["messages"]), {
            "B0_FINALIZE_BEGIN", "B0_FINALIZE_BEGIN_ACK",
            "B0_FINALIZE_SAMPLE", "B0_FINALIZE_SAMPLE_ACK",
            "B0_FINALIZE_COMMIT", "B0_FINALIZE_COMMIT_ACK",
            "B0_CERTIFICATE_GET", "B0_CERTIFICATE_CHUNK",
            "B0_FINALIZE_ABORT", "B0_FINALIZE_ABORT_ACK",
        })

    def test_every_candidate_vector_is_schema_valid_and_within_udp_payload_bound(self):
        for vector in candidate_vectors():
            with self.subTest(type=vector["type"]):
                body = canonical_json_bytes(vector)
                self.assertTrue(VALIDATOR.is_valid(vector))
                self.assertLessEqual(len(body), MAX_WIRE_BYTES)

    def test_generated_size_ledger_matches_canonical_vector_bytes(self):
        data = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
        self.assertTrue(data["allAtOrBelowLimit"])
        self.assertEqual(data["maximumUdpPayloadBytes"], MAX_WIRE_BYTES)
        for message_type, item in data["messages"].items():
            encoded = canonical_json_bytes(item["maxVector"])
            self.assertEqual(len(encoded), item["maximumCanonicalUtf8Bytes"])
            self.assertLessEqual(len(encoded), MAX_WIRE_BYTES, message_type)

    def test_identity_fields_reject_non_ascii_even_when_character_count_fits(self):
        vector = candidate_vectors()[0]
        for field in ("studyRunId", "trialId", "probeId"):
            invalid = dict(vector)
            invalid[field] = "界"
            with self.subTest(field=field):
                self.assertFalse(VALIDATOR.is_valid(invalid))

    def test_identity_ascii_length_bounds_are_exact(self):
        vector = candidate_vectors()[0]
        self.assertTrue(VALIDATOR.is_valid(vector))
        for field in ("studyRunId", "trialId", "probeId"):
            invalid = dict(vector)
            invalid[field] += "X"
            with self.subTest(field=field):
                self.assertFalse(VALIDATOR.is_valid(invalid))

    def test_abort_ack_boundary_vector_uses_longest_legal_rejection(self):
        result = build()
        vector = result["messages"]["B0_FINALIZE_ABORT_ACK"]["maxVector"]
        self.assertEqual(vector["reasonCode"], "COMMITTED_TOO_LATE")
        self.assertEqual(vector["terminalState"], "COMMITTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
