import base64
import json
import unittest
from pathlib import Path

from build_v3b2_wire_vector_candidate import build_ledger, candidates
from rdinp_v3b2_datagram_endpoint import (
    load_wire_validator,
    request_validation_error,
)
from rdinp_v3b2_response_collector import response_validation_error


ARTIFACT = Path(__file__).resolve().with_name(
    "v3b2-wire-vector-ledger-candidate-v1.json")


class V3B2WireVectorLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_ledger_recomputes_from_current_schema_and_generator(self):
        generated = build_ledger()
        self.assertEqual(generated["status"], self.document["status"])
        self.assertEqual(generated["schemaSha256"], self.document["schemaSha256"])
        self.assertEqual(generated["maximumUdpPayloadBytes"],
                         self.document["maximumUdpPayloadBytes"])
        self.assertEqual(generated["maximumObservedPayloadBytes"],
                         self.document["maximumObservedPayloadBytes"])
        self.assertEqual(generated["allAtOrBelowLimit"],
                         self.document["allAtOrBelowLimit"])
        self.assertEqual(generated["messages"], self.document["messages"])

    def test_ledger_covers_exactly_the_ten_registered_message_types(self):
        self.assertEqual(len(self.document["messages"]), 10)
        self.assertEqual(
            set(self.document["messages"]),
            {
                "B0_FINALIZE_BEGIN", "B0_FINALIZE_BEGIN_ACK",
                "B0_FINALIZE_SAMPLE", "B0_FINALIZE_SAMPLE_ACK",
                "B0_FINALIZE_COMMIT", "B0_FINALIZE_COMMIT_ACK",
                "B0_CERTIFICATE_GET", "B0_CERTIFICATE_CHUNK",
                "B0_FINALIZE_ABORT", "B0_FINALIZE_ABORT_ACK",
            })

    def test_all_enumerated_variants_remain_under_the_application_cap(self):
        self.assertTrue(self.document["allAtOrBelowLimit"])
        self.assertEqual(self.document["maximumUdpPayloadBytes"], 1000)
        for message_type, vector in self.document["messages"].items():
            with self.subTest(message_type=message_type):
                self.assertGreater(vector["variantCountChecked"], 0)
                self.assertTrue(vector["withinPayloadCap"])
                self.assertLessEqual(
                    vector["maximumCanonicalUtf8Bytes"],
                    self.document["maximumUdpPayloadBytes"])

    def test_certificate_chunk_headroom_is_exactly_three_bytes(self):
        chunk = self.document["messages"]["B0_CERTIFICATE_CHUNK"]
        self.assertEqual(chunk["maximumCanonicalUtf8Bytes"], 997)
        self.assertEqual(
            self.document["maximumUdpPayloadBytes"] -
            chunk["maximumCanonicalUtf8Bytes"],
            3)

    def test_full_chunk_maximum_vector_is_semantically_reachable(self):
        from rdinp_v3b2_finalize_transfer_reference import (
            CHUNK_BYTES,
            MAX_CERTIFICATE_BYTES,
            MAX_CERTIFICATE_CHUNKS,
        )

        full_chunk = candidates()["B0_CERTIFICATE_CHUNK"][0]
        chunk_data = base64.b64decode(full_chunk["chunkDataBase64"].encode("ascii"))
        self.assertEqual(len(chunk_data), CHUNK_BYTES)
        self.assertLess(full_chunk["chunkIndex"], full_chunk["chunkCount"] - 1)
        self.assertEqual(full_chunk["chunkCount"], MAX_CERTIFICATE_CHUNKS)
        last_chunk_bytes = MAX_CERTIFICATE_BYTES - (
            (MAX_CERTIFICATE_CHUNKS - 1) * CHUNK_BYTES)
        self.assertEqual(last_chunk_bytes, 250)
        self.assertEqual(
            (MAX_CERTIFICATE_CHUNKS - 1) * CHUNK_BYTES + last_chunk_bytes,
            MAX_CERTIFICATE_BYTES)

    def test_fast_validators_match_schema_for_field_type_and_shape_mutations(self):
        validator = load_wire_validator()
        request_types = {
            "B0_FINALIZE_BEGIN", "B0_FINALIZE_SAMPLE",
            "B0_FINALIZE_COMMIT", "B0_CERTIFICATE_GET",
            "B0_FINALIZE_ABORT",
        }
        mutations = (None, True, [], "x" * 100)
        checked = 0

        def assert_agreement(document, label):
            nonlocal checked
            checked += 1
            message_type = document.get("type") if isinstance(document, dict) else None
            fast_error = (request_validation_error(document)
                          if isinstance(message_type, str) and message_type in request_types
                          else response_validation_error(document))
            self.assertEqual(
                fast_error is None,
                validator.is_valid(document),
                msg="validator disagreement for " + label + ": " + repr(document))

        for message_type, variants in candidates().items():
            for variant_index, original in enumerate(variants):
                label = "%s[%d]" % (message_type, variant_index)
                assert_agreement(original, label + ":original")

                removed = dict(original)
                removed.pop(next(iter(removed)))
                assert_agreement(removed, label + ":missing-field")

                extra = dict(original)
                extra["undeclaredCandidateField"] = "reject"
                assert_agreement(extra, label + ":extra-field")

                for field in original:
                    for mutation_index, value in enumerate(mutations):
                        changed = dict(original)
                        changed[field] = value
                        assert_agreement(
                            changed,
                            "%s:%s:mutation-%d" % (label, field, mutation_index))
                    if (isinstance(original[field], int) and
                            not isinstance(original[field], bool)):
                        for mutation_index, value in enumerate((-1, 1.5, 10 ** 30)):
                            changed = dict(original)
                            changed[field] = value
                            assert_agreement(
                                changed,
                                "%s:%s:numeric-boundary-%d" % (
                                    label, field, mutation_index))

                sample = original.get("sample")
                if isinstance(sample, dict):
                    for field in sample:
                        for mutation_index, value in enumerate(mutations):
                            changed = dict(original)
                            changed["sample"] = dict(sample)
                            changed["sample"][field] = value
                            assert_agreement(
                                changed,
                                "%s:sample.%s:mutation-%d" % (
                                    label, field, mutation_index))
                        if (isinstance(sample[field], int) and
                                not isinstance(sample[field], bool)):
                            for mutation_index, value in enumerate((-1, 1.5, 10 ** 30)):
                                changed = dict(original)
                                changed["sample"] = dict(sample)
                                changed["sample"][field] = value
                                assert_agreement(
                                    changed,
                                    "%s:sample.%s:numeric-boundary-%d" % (
                                        label, field, mutation_index))

        self.assertGreater(checked, 1000)


if __name__ == "__main__":
    unittest.main()
