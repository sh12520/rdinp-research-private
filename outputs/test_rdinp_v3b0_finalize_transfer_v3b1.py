#!/usr/bin/env python3
"""Offline conformance tests for the v3b1 finalize-transfer draft."""
from __future__ import print_function

import hashlib
import json
import pathlib
import unittest

from rdinp_v3b0_finalize_transfer_v3b1 import (
    MAX_UDP_APPLICATION_BYTES,
    SampleTransfer,
    TransferRejected,
    WireSizeExceeded,
    assemble_certificate_chunks,
    build_message,
    canonical_bytes,
    make_certificate_chunks,
    parse_datagram,
    sample_transcript_sha256,
)


HERE = pathlib.Path(__file__).resolve().parent
PACKAGE = HERE / "rdinp-v3b0-clock-qualification-v2-attempt3"
SCHEMA = HERE / "rdinp-v3b0-finalize-transfer-v3b1" / "schemas" / "b0-finalize-transfer-v3b1.schema.json"


def load_vectors():
    trials_path = PACKAGE / "data" / "client" / "client-trials.jsonl"
    events_path = PACKAGE / "data" / "client" / "client-events.jsonl"
    trials = [json.loads(line) for line in trials_path.read_text(encoding="utf-8").splitlines()]
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    return trials, events


def identity_for(trial):
    return {
        "studyRunId": trial["studyRunId"],
        "trialId": trial["trialId"],
        "probeId": trial["probeId"],
    }


class FrozenAttempt3Vectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials, cls.events = load_vectors()

    def event_bytes(self, trial_id, event_name, message_type):
        rows = [row for row in self.events
                if row.get("trialId") == trial_id and row.get("event") == event_name
                and row.get("messageType") == message_type]
        self.assertEqual(len(rows), 1)
        return rows[0]["payloadBytes"]

    def old_finalize_request(self, trial):
        cert = trial["candidateCertificate"]
        return {
            "protocol": "6G-RDINP",
            "version": "clock-implementation-qualification-v3b0",
            "type": "B0_FINALIZE_REQUEST",
            "studyRunId": trial["studyRunId"],
            "trialId": trial["trialId"],
            "probeId": trial["probeId"],
            "challengeNonce": trial["challengeNonce"],
            "clientBootId": trial["clientBootId"],
            "samples": trial["samples"],
            "issuedClientWallNs": str(cert["issuedClientWallNs"]),
            "issuedClientMonotonicNs": str(cert["issuedClientMonotonicNs"]),
            "controlAttempt": 1,
        }

    def old_finalize_ack(self, trial):
        return {
            "protocol": "6G-RDINP",
            "version": "clock-implementation-qualification-v3b0",
            "type": "B0_FINALIZE_ACK",
            "studyRunId": trial["studyRunId"],
            "trialId": trial["trialId"],
            "probeId": trial["probeId"],
            "controlAttempt": 1,
            "accepted": True,
            "challengeNonce": trial["challengeNonce"],
            "candidateCertificate": trial["candidateCertificate"],
            "candidateCertificateSha256": trial["candidateCertificateSha256"],
        }

    def test_old_messages_reconstruct_exact_ledger_lengths_and_exceed_cap(self):
        self.assertEqual(len(self.trials), 3)
        for trial in self.trials:
            request_size = len(canonical_bytes(self.old_finalize_request(trial)))
            ack_size = len(canonical_bytes(self.old_finalize_ack(trial)))
            self.assertEqual(request_size, self.event_bytes(
                trial["trialId"], "CLIENT_CONTROL_SEND", "B0_FINALIZE_REQUEST"))
            self.assertEqual(ack_size, self.event_bytes(
                trial["trialId"], "CLIENT_CONTROL_RESPONSE", "B0_FINALIZE_ACK"))
            self.assertGreater(request_size, MAX_UDP_APPLICATION_BYTES)
            self.assertGreater(ack_size, MAX_UDP_APPLICATION_BYTES)

    def test_schema_is_closed_and_has_eight_message_variants(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(len(schema["oneOf"]), 8)
        for name in ("begin", "beginAck", "sample", "sampleAck", "commit",
                     "commitAck", "certificateGet", "certificateChunk"):
            message_schema = schema["$defs"][name]
            self.assertEqual(message_schema["type"], "object")
            self.assertIs(message_schema["additionalProperties"], False)
            self.assertTrue(set(message_schema["required"]).issubset(message_schema["properties"]))


class CandidateWireBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials, _ = load_vectors()

    def make_vectors(self, trial):
        transfer_id = "a" * 32
        identity = identity_for(trial)
        cert = trial["candidateCertificate"]
        digest = cert["sampleTranscriptSha256"]
        begin = build_message(
            "B0_FINALIZE_BEGIN", identity, transfer_id, 1,
            challengeNonce=trial["challengeNonce"],
            clientBootId=trial["clientBootId"],
            expectedSampleCount=25,
            sampleTranscriptSha256=digest,
            issuedClientWallNs=str(cert["issuedClientWallNs"]),
            issuedClientMonotonicNs=str(cert["issuedClientMonotonicNs"]))
        samples = [build_message(
            "B0_FINALIZE_SAMPLE", identity, transfer_id, 1,
            sampleIndex=index, sample=sample)
            for index, sample in enumerate(trial["samples"], 1)]
        commit = build_message(
            "B0_FINALIZE_COMMIT", identity, transfer_id, 1,
            expectedSampleCount=25, sampleTranscriptSha256=digest)
        commit_ack = build_message(
            "B0_FINALIZE_COMMIT_ACK", identity, transfer_id, 1,
            accepted=True, reasonCode="CANDIDATE_READY", missingSampleIndexes=[],
            certificateId=cert["certificateId"],
            certificateSha256=trial["candidateCertificateSha256"],
            certificatePayloadBytes=len(canonical_bytes(cert)),
            certificateChunkBytes=384,
            certificateChunkCount=(len(canonical_bytes(cert)) + 383) // 384)
        get = build_message(
            "B0_CERTIFICATE_GET", identity, transfer_id, 1,
            certificateSha256=trial["candidateCertificateSha256"], chunkIndex=0)
        metadata, chunks = make_certificate_chunks(cert, identity, transfer_id)
        begin_ack = build_message(
            "B0_FINALIZE_BEGIN_ACK", identity, transfer_id, 1,
            accepted=True, reasonCode="ACCEPTED", expectedSampleCount=25)
        sample_ack = build_message(
            "B0_FINALIZE_SAMPLE_ACK", identity, transfer_id, 1,
            accepted=True, reasonCode="ACCEPTED", sampleIndex=1)
        return {
            "begin": begin, "beginAck": begin_ack, "samples": samples,
            "sampleAck": sample_ack, "commit": commit, "commitAck": commit_ack,
            "get": get, "metadata": metadata, "chunks": chunks,
        }

    def test_all_real_vector_messages_fit_and_certificate_round_trips(self):
        observed_maxima = {}
        for trial in self.trials:
            with self.subTest(trial=trial["trialId"]):
                self.assertEqual(
                    sample_transcript_sha256(trial["samples"]),
                    trial["candidateCertificate"]["sampleTranscriptSha256"])
                self.assertEqual(
                    hashlib.sha256(canonical_bytes(trial["candidateCertificate"])).hexdigest(),
                    trial["candidateCertificateSha256"])
                vectors = self.make_vectors(trial)
                messages = [vectors["begin"], vectors["beginAck"]]
                messages.extend(vectors["samples"])
                messages.extend([vectors["sampleAck"], vectors["commit"], vectors["commitAck"], vectors["get"]])
                messages.extend(vectors["chunks"])
                sizes = [len(canonical_bytes(message)) for message in messages]
                self.assertLessEqual(max(sizes), MAX_UDP_APPLICATION_BYTES)
                for message in messages:
                    observed_maxima[message["type"]] = max(
                        observed_maxima.get(message["type"], 0),
                        len(canonical_bytes(message)))
                self.assertEqual(len(vectors["samples"]), 25)
                self.assertEqual(vectors["metadata"]["certificateChunkCount"], 7)
                recovered = assemble_certificate_chunks(
                    list(reversed(vectors["chunks"])),
                    vectors["metadata"]["certificateSha256"],
                    vectors["metadata"]["certificatePayloadBytes"])
                self.assertEqual(recovered, trial["candidateCertificate"])
                self.assertEqual(vectors["metadata"]["certificateSha256"],
                                 trial["candidateCertificateSha256"])
        self.assertEqual(observed_maxima["B0_FINALIZE_BEGIN"], 710)
        self.assertEqual(observed_maxima["B0_FINALIZE_SAMPLE"], 922)
        self.assertEqual(observed_maxima["B0_FINALIZE_COMMIT"], 458)
        self.assertEqual(observed_maxima["B0_FINALIZE_COMMIT_ACK"], 647)
        self.assertEqual(observed_maxima["B0_CERTIFICATE_GET"], 443)
        self.assertEqual(observed_maxima["B0_CERTIFICATE_CHUNK"], 993)

    def test_sample_window_has_explicit_directional_resource_budget(self):
        max_sample = 922
        max_sample_ack = 401
        rto_seconds = 0.250
        request_bytes = 25 * max_sample
        response_bytes = 25 * max_sample_ack
        self.assertEqual(request_bytes, 23050)
        self.assertEqual(response_bytes, 10025)
        self.assertEqual(request_bytes + response_bytes, 33075)
        self.assertEqual(int(request_bytes * 8 / rto_seconds), 737600)
        self.assertEqual(int(response_bytes * 8 / rto_seconds), 320800)
        self.assertEqual(int((request_bytes + response_bytes) * 8 / rto_seconds), 1058400)

    def test_transfer_is_order_independent_and_identical_replay_is_idempotent(self):
        trial = self.trials[0]
        samples = trial["samples"]
        transfer = SampleTransfer(25, sample_transcript_sha256(samples))
        for index in range(25, 0, -1):
            self.assertEqual(transfer.put(index, samples[index - 1]), "ACCEPTED")
        self.assertEqual(transfer.put(13, samples[12]), "IDENTICAL_REPLAY")
        self.assertEqual(transfer.commit(), samples)
        self.assertEqual(transfer.commit(), samples)

    def test_incomplete_transfer_reports_exact_missing_indexes(self):
        trial = self.trials[0]
        samples = trial["samples"]
        transfer = SampleTransfer(25, sample_transcript_sha256(samples))
        for index, sample in enumerate(samples, 1):
            if index not in (4, 19):
                transfer.put(index, sample)
        self.assertEqual(transfer.commit(), [4, 19])

    def test_changed_duplicate_index_is_rejected(self):
        trial = self.trials[0]
        samples = trial["samples"]
        transfer = SampleTransfer(25, sample_transcript_sha256(samples))
        transfer.put(1, samples[0])
        changed = dict(samples[0])
        changed["clientSendWallNs"] = str(int(changed["clientSendWallNs"]) + 1)
        with self.assertRaisesRegex(TransferRejected, "sample-collision"):
            transfer.put(1, changed)

    def test_transcript_mismatch_fails_closed(self):
        trial = self.trials[0]
        samples = trial["samples"]
        transfer = SampleTransfer(25, "0" * 64)
        for index, sample in enumerate(samples, 1):
            transfer.put(index, sample)
        with self.assertRaisesRegex(TransferRejected, "transcript-digest-mismatch"):
            transfer.commit()

    def test_oversized_message_is_rejected_before_send(self):
        trial = self.trials[0]
        with self.assertRaises(WireSizeExceeded):
            build_message("B0_FINALIZE_SAMPLE", identity_for(trial), "a" * 32, 1,
                          sampleIndex=1, sample=trial["samples"][0], optionalBlob="x" * 200)

    def test_receive_size_gate_precedes_json_parsing_and_requires_canonical_object(self):
        with self.assertRaises(WireSizeExceeded):
            parse_datagram(b"x" * 1001)
        with self.assertRaisesRegex(TransferRejected, "datagram-not-canonical"):
            parse_datagram(b'{ "a":1}')
        self.assertEqual(parse_datagram(b'{"a":1}'), {"a": 1})

    def test_message_builder_rejects_identity_override_and_invalid_transfer_id(self):
        trial = self.trials[0]
        with self.assertRaisesRegex(TransferRejected, "body-overrides-envelope-field"):
            build_message("B0_FINALIZE_SAMPLE", identity_for(trial), "a" * 32, 1,
                          type="B0_FINALIZE_COMMIT")
        with self.assertRaisesRegex(TransferRejected, "invalid-transfer-id"):
            build_message("B0_FINALIZE_SAMPLE", identity_for(trial), "not-a-transfer-id", 1,
                          sampleIndex=1, sample=trial["samples"][0])

    def test_duplicate_missing_or_tampered_certificate_chunks_are_rejected(self):
        trial = self.trials[0]
        vectors = self.make_vectors(trial)
        meta = vectors["metadata"]
        chunks = vectors["chunks"]
        with self.assertRaisesRegex(TransferRejected, "chunk-index-duplicate-or-invalid"):
            assemble_certificate_chunks(chunks[:-1] + [chunks[0]], meta["certificateSha256"], meta["certificatePayloadBytes"])
        with self.assertRaisesRegex(TransferRejected, "chunk-count-mismatch"):
            assemble_certificate_chunks(chunks[:-1], meta["certificateSha256"], meta["certificatePayloadBytes"])
        tampered = [dict(item) for item in chunks]
        tampered[0]["chunkDataBase64"] = tampered[0]["chunkDataBase64"][:-4] + "AAAA"
        with self.assertRaises(TransferRejected):
            assemble_certificate_chunks(tampered, meta["certificateSha256"], meta["certificatePayloadBytes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

