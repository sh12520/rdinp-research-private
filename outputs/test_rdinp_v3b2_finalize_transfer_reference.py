#!/usr/bin/env python3
"""Deterministic application-state tests; no sockets or host timing involved."""
import hashlib
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from rdinp_v3b2_finalize_transfer_reference import (
    TransferLedger,
    encode_wire_response,
    sample_transcript_digest,
)


HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "rdinp-v3b0-finalize-transfer-v3b2.schema.json").read_text(encoding="utf-8"))
WIRE_VALIDATOR = Draft202012Validator(SCHEMA)


def make_samples():
    return [{"sequence": i, "attempt": 1, "value": "s%02d" % i}
            for i in range(1, 26)]


def sha(text):
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def begin_message(transfer_id="1" * 32, nonce=None, samples=None, copy=1):
    values = samples if samples is not None else make_samples()
    return {
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2",
        "type": "B0_FINALIZE_BEGIN",
        "studyRunId": "run1",
        "trialId": "trial1",
        "probeId": "probe1",
        "transferId": transfer_id,
        "copyOrdinal": copy,
        "challengeNonce": nonce or sha("nonce1"),
        "clientBootId": "boot1",
        "expectedSampleCount": 25,
        "sampleTranscriptSha256": sample_transcript_digest(values),
        "issuedClientWallNs": "1",
        "issuedClientMonotonicNs": "2",
    }


def base_message(message_type, transfer_id="1" * 32, copy=1):
    return {
        "protocol": "6G-RDINP",
        "version": "clock-implementation-qualification-v3b2",
        "type": message_type,
        "studyRunId": "run1",
        "trialId": "trial1",
        "probeId": "probe1",
        "transferId": transfer_id,
        "copyOrdinal": copy,
    }


class TransferStateMachineTests(unittest.TestCase):
    def setUp(self):
        self.ledger = TransferLedger(lease_duration_ns=1000)
        self.samples = make_samples()
        self.begin = begin_message(samples=self.samples)
        self.digest = sample_transcript_digest(self.samples)
        self.ledger.begin(self.begin, now_ns=100)

    def fill_samples(self, ledger=None, transfer_id="1" * 32, now_ns=101):
        target = ledger or self.ledger
        for index, sample in enumerate(self.samples, 1):
            request = base_message("B0_FINALIZE_SAMPLE", transfer_id, copy=1)
            request.update({"sampleIndex": index, "sample": sample})
            self.assertTrue(target.add_sample(request, now_ns)["accepted"])

    def commit_message(self, transfer_id="1" * 32, copy=1, digest=None):
        result = base_message("B0_FINALIZE_COMMIT", transfer_id, copy)
        result.update({"expectedSampleCount": 25,
                       "sampleTranscriptSha256": digest or self.digest})
        return result

    def wire_response(self, request, response_type, outcome):
        return encode_wire_response(request, response_type, outcome,
                                    ack_copy_ordinal=1,
                                    caused_by_request_copy_ordinal=request["copyOrdinal"])

    def test_begin_replay_ignores_copy_ordinal_and_does_not_renew_lease(self):
        replay = begin_message(samples=self.samples, copy=3)
        ack = self.ledger.begin(replay, now_ns=200)
        self.assertEqual(ack["reasonCode"], "IDENTICAL_REPLAY")
        self.assertEqual(self.ledger.snapshot("1" * 32, 200)["leaseDeadlineNs"], 1100)

    def test_nonce_collision_rejects_new_begin_without_poisoning_existing_transfer(self):
        conflict = begin_message(transfer_id="2" * 32, nonce=self.begin["challengeNonce"],
                                 samples=self.samples)
        ack = self.ledger.begin(conflict, now_ns=200)
        self.assertEqual(ack["reasonCode"], "NONCE_REPLAY_OR_COLLISION")
        self.assertEqual(self.ledger.snapshot("1" * 32, 200)["state"], "OPEN")
        self.assertIsNone(self.ledger.snapshot("2" * 32, 200))

    def test_identical_sample_replay_is_idempotent_but_changed_content_rejects(self):
        request = base_message("B0_FINALIZE_SAMPLE")
        request.update({"sampleIndex": 1, "sample": self.samples[0]})
        self.assertEqual(self.ledger.add_sample(request, 101)["reasonCode"], "ACCEPTED")
        replay = dict(request, copyOrdinal=3)
        self.assertEqual(self.ledger.add_sample(replay, 102)["reasonCode"], "IDENTICAL_REPLAY")
        collision = dict(request, sample={"sequence": 1, "attempt": 1, "value": "changed"})
        self.assertEqual(self.ledger.add_sample(collision, 103)["reasonCode"], "SAMPLE_COLLISION")
        self.assertEqual(self.ledger.snapshot("1" * 32, 103)["state"], "REJECTED")

    def test_missing_samples_are_reported_without_terminalizing_open_transfer(self):
        ack = self.ledger.commit(self.commit_message(), 101)
        self.assertEqual(ack["reasonCode"], "MISSING_SAMPLES")
        self.assertEqual(ack["missingSampleIndexes"], list(range(1, 26)))
        self.assertEqual(self.ledger.snapshot("1" * 32, 101)["state"], "OPEN")

    def test_commit_replay_and_chunk_reassembly_are_stable(self):
        self.fill_samples()
        ack = self.ledger.commit(self.commit_message(copy=1), 102)
        self.assertEqual(ack["reasonCode"], "CANDIDATE_READY")
        replay = self.ledger.commit(self.commit_message(copy=3), 103)
        self.assertEqual(replay, ack)
        chunks = []
        for index in range(ack["certificateChunkCount"]):
            request = base_message("B0_CERTIFICATE_GET", copy=2)
            request.update({"certificateSha256": ack["certificateSha256"], "chunkIndex": index})
            chunk = self.ledger.get_chunk(request, 104)
            wire_chunk = self.wire_response(request, "B0_CERTIFICATE_CHUNK", chunk)
            self.assertTrue(WIRE_VALIDATOR.is_valid(wire_chunk), list(WIRE_VALIDATOR.iter_errors(wire_chunk)))
            self.assertNotIn("accepted", wire_chunk)
            self.assertNotIn("reasonCode", wire_chunk)
            chunks.append(wire_chunk["chunkDataBase64"])
        import base64
        payload = b"".join(base64.b64decode(item) for item in chunks)
        self.assertEqual(hashlib.sha256(payload).hexdigest(), ack["certificateSha256"])
        self.assertEqual(len(payload), ack["certificatePayloadBytes"])
        self.assertEqual(self.ledger.snapshot("1" * 32, 104)["state"], "COMMITTED")

    def test_all_reference_outcomes_encode_as_schema_valid_wire_responses(self):
        begin_outcome = self.ledger.begin(self.begin, now_ns=101)
        begin_wire = self.wire_response(self.begin, "B0_FINALIZE_BEGIN_ACK", begin_outcome)
        self.assertTrue(WIRE_VALIDATOR.is_valid(begin_wire), list(WIRE_VALIDATOR.iter_errors(begin_wire)))
        self.assertNotIn("state", begin_wire)

        sample_request = base_message("B0_FINALIZE_SAMPLE", copy=2)
        sample_request.update({"sampleIndex": 1, "sample": self.samples[0]})
        sample_outcome = self.ledger.add_sample(sample_request, 102)
        sample_wire = self.wire_response(sample_request, "B0_FINALIZE_SAMPLE_ACK", sample_outcome)
        self.assertTrue(WIRE_VALIDATOR.is_valid(sample_wire), list(WIRE_VALIDATOR.iter_errors(sample_wire)))
        self.assertNotIn("state", sample_wire)

        self.fill_samples()
        commit_request = self.commit_message(copy=3)
        commit_outcome = self.ledger.commit(commit_request, 103)
        commit_wire = self.wire_response(commit_request, "B0_FINALIZE_COMMIT_ACK", commit_outcome)
        self.assertTrue(WIRE_VALIDATOR.is_valid(commit_wire), list(WIRE_VALIDATOR.iter_errors(commit_wire)))
        self.assertEqual(commit_wire["certificateId"], "sha256:" + commit_wire["certificateSha256"])
        self.assertNotIn("state", commit_wire)

        abort_request = base_message("B0_FINALIZE_ABORT", copy=1)
        abort_request.update({"failedPhase": "CERTIFICATE_GET", "reasonCode": "PHASE_DEADLINE",
                              "failureDigest": sha("late-abort")})
        abort_outcome = self.ledger.abort(abort_request, 104)
        abort_wire = self.wire_response(abort_request, "B0_FINALIZE_ABORT_ACK", abort_outcome)
        self.assertTrue(WIRE_VALIDATOR.is_valid(abort_wire), list(WIRE_VALIDATOR.iter_errors(abort_wire)))

    def test_reference_rejection_outcomes_encode_as_schema_valid_wire_responses(self):
        conflict = begin_message(transfer_id="2" * 32, nonce=self.begin["challengeNonce"],
                                 samples=self.samples)
        begin_error = self.ledger.begin(conflict, now_ns=102)
        begin_error_wire = self.wire_response(conflict, "B0_FINALIZE_BEGIN_ACK", begin_error)
        self.assertTrue(WIRE_VALIDATOR.is_valid(begin_error_wire),
                        list(WIRE_VALIDATOR.iter_errors(begin_error_wire)))

        commit_request = self.commit_message()
        commit_error = self.ledger.commit(commit_request, now_ns=103)
        commit_error_wire = self.wire_response(commit_request, "B0_FINALIZE_COMMIT_ACK", commit_error)
        self.assertTrue(WIRE_VALIDATOR.is_valid(commit_error_wire),
                        list(WIRE_VALIDATOR.iter_errors(commit_error_wire)))

        bad_sample = base_message("B0_FINALIZE_SAMPLE")
        bad_sample.update({"sampleIndex": 1, "sample": dict(self.samples[0], sequence=2)})
        sample_error = self.ledger.add_sample(bad_sample, now_ns=104)
        sample_error_wire = self.wire_response(bad_sample, "B0_FINALIZE_SAMPLE_ACK", sample_error)
        self.assertTrue(WIRE_VALIDATOR.is_valid(sample_error_wire),
                        list(WIRE_VALIDATOR.iter_errors(sample_error_wire)))

        abort_request = base_message("B0_FINALIZE_ABORT")
        abort_request.update({"failedPhase": "SAMPLE_BATCH", "reasonCode": "SEMANTIC_REJECTED",
                              "failureDigest": sha("rejected")})
        abort_error = self.ledger.abort(abort_request, now_ns=105)
        abort_error_wire = self.wire_response(abort_request, "B0_FINALIZE_ABORT_ACK", abort_error)
        self.assertTrue(WIRE_VALIDATOR.is_valid(abort_error_wire),
                        list(WIRE_VALIDATOR.iter_errors(abort_error_wire)))
        self.assertEqual(abort_error_wire["reasonCode"], "ALREADY_REJECTED")

    def test_response_encoder_rejects_request_response_type_mismatch(self):
        with self.assertRaises(ValueError):
            self.wire_response(self.begin, "B0_FINALIZE_SAMPLE_ACK",
                               {"accepted": True, "reasonCode": "ACCEPTED", "sampleIndex": 1})

    def test_certificate_chunk_rejection_has_closed_error_wire_shape(self):
        request = base_message("B0_CERTIFICATE_GET")
        request.update({"certificateSha256": sha("not-committed"), "chunkIndex": 0})
        outcome = self.ledger.get_chunk(request, 102)
        wire = self.wire_response(request, "B0_CERTIFICATE_CHUNK", outcome)
        self.assertTrue(WIRE_VALIDATOR.is_valid(wire), list(WIRE_VALIDATOR.iter_errors(wire)))
        self.assertEqual(wire["errorCode"], "TRANSFER_NOT_OPEN")
        self.assertNotIn("chunkDataBase64", wire)
        self.assertNotIn("chunkCount", wire)

    def test_transcript_mismatch_is_terminal_rejection(self):
        self.fill_samples()
        ack = self.ledger.commit(self.commit_message(digest=sha("wrong")), 102)
        self.assertEqual(ack["reasonCode"], "TRANSCRIPT_MISMATCH")
        self.assertEqual(self.ledger.snapshot("1" * 32, 102)["state"], "REJECTED")

    def test_conflicting_commit_replay_does_not_rewrite_committed_state(self):
        self.fill_samples()
        first = self.ledger.commit(self.commit_message(), 102)
        collision = self.ledger.commit(self.commit_message(digest=sha("different")), 103)
        self.assertFalse(collision["accepted"])
        self.assertEqual(collision["reasonCode"], "COMMIT_COLLISION")
        self.assertEqual(self.ledger.snapshot("1" * 32, 103)["state"], "COMMITTED")
        self.assertEqual(self.ledger.commit(self.commit_message(copy=3), 104), first)

    def test_terminal_sample_replay_cannot_change_terminal_state(self):
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "SAMPLE_BATCH", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": sha("failure")})
        self.ledger.abort(abort, 105)
        bad_sample = base_message("B0_FINALIZE_SAMPLE")
        bad_sample.update({"sampleIndex": 1, "sample": {"sequence": 2}})
        ack = self.ledger.add_sample(bad_sample, 106)
        self.assertEqual(ack["reasonCode"], "TRANSFER_NOT_OPEN")
        self.assertEqual(self.ledger.snapshot("1" * 32, 106)["state"], "ABORTED")

    def test_conflicting_abort_replay_does_not_change_aborted_state(self):
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "SAMPLE_BATCH", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": sha("failure")})
        first = self.ledger.abort(abort, 105)
        conflict = dict(abort, failureDigest=sha("other"))
        ack = self.ledger.abort(conflict, 106)
        self.assertFalse(ack["accepted"])
        self.assertEqual(ack["reasonCode"], "ALREADY_ABORTED")
        self.assertEqual(ack["stateDigest"], first["stateDigest"])
        self.assertEqual(self.ledger.snapshot("1" * 32, 106)["state"], "ABORTED")

    def test_abort_is_idempotent_and_commit_cannot_reverse_it(self):
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "SAMPLE_BATCH", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": sha("failure")})
        first = self.ledger.abort(abort, 105)
        self.assertTrue(first["accepted"])
        replay = dict(abort, copyOrdinal=3)
        self.assertEqual(self.ledger.abort(replay, 106), dict(first, accepted=True,
                                                              reasonCode="IDENTICAL_REPLAY"))
        self.assertEqual(self.ledger.commit(self.commit_message(), 107)["state"], "ABORTED")
        self.assertEqual(self.ledger.snapshot("1" * 32, 107)["state"], "ABORTED")

    def test_commit_wins_race_and_late_abort_does_not_claim_abort(self):
        self.fill_samples()
        commit_ack = self.ledger.commit(self.commit_message(), 102)
        abort = base_message("B0_FINALIZE_ABORT")
        abort.update({"failedPhase": "CERTIFICATE_GET", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": sha("late")})
        abort_ack = self.ledger.abort(abort, 103)
        self.assertFalse(abort_ack["accepted"])
        self.assertEqual(abort_ack["reasonCode"], "COMMITTED_TOO_LATE")
        self.assertEqual(abort_ack["terminalState"], "COMMITTED")
        self.assertTrue(commit_ack["accepted"])

    def test_fixed_lease_expiry_is_not_extended_by_replay(self):
        ledger = TransferLedger(lease_duration_ns=10)
        begin = begin_message(samples=self.samples)
        ledger.begin(begin, 100)
        ledger.begin(dict(begin, copyOrdinal=2), 109)
        sample = base_message("B0_FINALIZE_SAMPLE")
        sample.update({"sampleIndex": 1, "sample": self.samples[0]})
        ack = ledger.add_sample(sample, 110)
        self.assertEqual(ack["state"], "EXPIRED")
        self.assertEqual(ledger.snapshot("1" * 32, 110)["state"], "EXPIRED")

    def test_transfer_capacity_is_bounded(self):
        ledger = TransferLedger(lease_duration_ns=1000, max_transfers=1)
        first = begin_message(transfer_id="1" * 32, nonce=sha("a"), samples=self.samples)
        second = begin_message(transfer_id="2" * 32, nonce=sha("b"), samples=self.samples)
        self.assertTrue(ledger.begin(first, 100)["accepted"])
        self.assertEqual(ledger.begin(second, 101)["reasonCode"], "RESOURCE_LIMIT")
        self.assertEqual(len(ledger.transfers), 1)

    def test_only_one_open_transfer_is_allowed_at_a_time(self):
        ledger = TransferLedger(lease_duration_ns=1000, max_transfers=15,
                               max_active_transfers=1)
        first = begin_message(transfer_id="1" * 32, nonce=sha("active-a"), samples=self.samples)
        second = begin_message(transfer_id="2" * 32, nonce=sha("active-b"), samples=self.samples)
        self.assertTrue(ledger.begin(first, 100)["accepted"])
        self.assertEqual(ledger.begin(second, 101)["reasonCode"], "RESOURCE_LIMIT")
        abort = base_message("B0_FINALIZE_ABORT", "1" * 32)
        abort.update({"failedPhase": "SAMPLE_BATCH", "reasonCode": "PHASE_DEADLINE",
                      "failureDigest": sha("failure")})
        self.assertTrue(ledger.abort(abort, 102)["accepted"])
        self.assertTrue(ledger.begin(second, 103)["accepted"])

    def test_certificate_payload_retention_expires_on_original_deadline(self):
        self.fill_samples()
        ack = self.ledger.commit(self.commit_message(), 102)
        request = base_message("B0_CERTIFICATE_GET")
        request.update({"certificateSha256": ack["certificateSha256"], "chunkIndex": 0})
        self.assertTrue(self.ledger.get_chunk(request, 1099)["accepted"])
        self.assertFalse(self.ledger.get_chunk(request, 1100)["accepted"])
        self.assertEqual(self.ledger.commit(self.commit_message(), 1100)["state"], "COMMITTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
