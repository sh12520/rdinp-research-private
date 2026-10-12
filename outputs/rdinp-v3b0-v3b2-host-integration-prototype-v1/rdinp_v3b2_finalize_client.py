#!/usr/bin/env python3
"""Unfrozen orchestration for one v3b2 chunked candidate-finalize transaction.

This module owns no socket and makes no cross-host or hard real-time claim.
It uses BoundedUdpPhaseClient for one contiguous triplicate group per logical
operation, fixed absolute local-monotonic phase deadlines, certificate
reassembly/validation, and a single bounded fail-closed ABORT attempt.
"""
from __future__ import print_function

import base64
import hashlib
import json
import time
import uuid

from clock_math import (
    CANDIDATE_TYPE,
    CERTIFICATE_VERSION,
    ZERO_HASH,
    canonical_bytes,
    sha256_document,
)
from rdinp_v3b2_datagram_endpoint import request_validation_error
from rdinp_v3b2_finalize_transfer_reference import (
    CHUNK_BYTES as CERTIFICATE_CHUNK_BYTES,
    MAX_CERTIFICATE_CHUNKS,
    sample_transcript_digest,
)
from rdinp_v3b2_udp_phase_client import (
    BoundedUdpPhaseClient,
    PhaseDeadlineError,
    PhaseResponseError,
)


PROTOCOL = "6G-RDINP"
TRANSFER_VERSION = "clock-implementation-qualification-v3b2"
PHASE_TIMEOUT_MS = {
    "BEGIN": 800,
    "SAMPLE_BATCH": 800,
    "COMMIT": 800,
    "CERTIFICATE_GET": 1000,
    "ABORT": 800,
}
MAX_CERTIFICATE_BYTES = 65536
TRANSFER_LEASE_SECONDS = 5.0
ABORT_PHASES = frozenset((
    "BEGIN", "SAMPLE_BATCH", "COMMIT", "CERTIFICATE_GET",
    "LOCAL_VALIDATION", "LOCAL_DEADLINE",
))
ABORT_REASONS = frozenset((
    "PHASE_DEADLINE", "INVALID_RESPONSE", "IDENTITY_MISMATCH",
    "DIGEST_MISMATCH", "SIZE_LIMIT", "SEMANTIC_REJECTED",
    "LOCAL_RESOURCE_ADMISSION_FAILED",
))


class FinalizeTransferError(RuntimeError):
    def __init__(self, phase, reason_code, detail, abort_response=None,
                 abort_error=None, diagnostics=None):
        self.phase = phase
        self.reason_code = reason_code
        self.detail = detail
        self.abort_response = abort_response
        self.abort_error = abort_error
        self.diagnostics = dict(diagnostics or {})
        message = "%s failed (%s): %s" % (phase, reason_code, detail)
        if abort_response is not None:
            message += "; abort=%s/%s" % (
                abort_response.get("reasonCode"),
                abort_response.get("terminalState"))
        elif abort_error:
            message += "; abort-unconfirmed=%s" % abort_error
        RuntimeError.__init__(self, message)


class _StopTransfer(Exception):
    def __init__(self, phase, reason_code, detail):
        self.phase = phase
        self.reason_code = reason_code
        self.detail = detail
        Exception.__init__(self, detail)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _operation_key(request):
    return (
        request["protocol"], request["version"], request["studyRunId"],
        request["trialId"], request["probeId"], request["transferId"],
        request["type"], request.get("sampleIndex"), request.get("chunkIndex"),
    )


class V3B2FinalizeClient(object):
    """Execute one certificate transfer on a caller-owned phase client."""

    def __init__(self, phase_client, plan, phase_timeout_ms=None,
                 transfer_lease_seconds=TRANSFER_LEASE_SECONDS):
        if not isinstance(phase_client, BoundedUdpPhaseClient):
            raise TypeError("phase_client must be a BoundedUdpPhaseClient")
        if not isinstance(plan, dict):
            raise TypeError("plan must be a decoded qualification plan")
        self.phase_client = phase_client
        self.plan = plan
        if (isinstance(transfer_lease_seconds, bool) or
                not isinstance(transfer_lease_seconds, (int, float)) or
                float(transfer_lease_seconds) != TRANSFER_LEASE_SECONDS):
            raise ValueError("transfer_lease_seconds is fixed by the preregistered profile")
        self.transfer_lease_seconds = float(transfer_lease_seconds)
        self.phase_timeout_ms = dict(PHASE_TIMEOUT_MS)
        if phase_timeout_ms is not None:
            if not isinstance(phase_timeout_ms, dict):
                raise TypeError("phase_timeout_ms must be a mapping")
            for name, value in phase_timeout_ms.items():
                if (name not in self.phase_timeout_ms or isinstance(value, bool) or
                        not isinstance(value, int) or
                        value != self.phase_timeout_ms[name]):
                    raise ValueError("invalid phase timeout: %r=%r" % (name, value))
                self.phase_timeout_ms[name] = value
        if sum(self.phase_timeout_ms.values()) > int(self.transfer_lease_seconds * 1000):
            raise ValueError("phase budgets exceed the fixed transfer lease")

    def _deadline(self, phase, trial_deadline_monotonic):
        now = time.monotonic()
        deadline = min(
            trial_deadline_monotonic,
            now + self.phase_timeout_ms[phase] / 1000.0,
        )
        if deadline <= now:
            raise PhaseDeadlineError(phase + " deadline expired before phase")
        return deadline

    def _run_phase(self, phase, requests, trial_deadline_monotonic):
        return self.phase_client.run_phase(
            requests,
            self._deadline(phase, trial_deadline_monotonic),
            phase,
        )

    def _abort(self, identity, transfer_id, trial_deadline_monotonic,
               failed_phase, reason_code):
        material = {
            "protocol": PROTOCOL,
            "version": TRANSFER_VERSION,
            "studyRunId": identity["studyRunId"],
            "trialId": identity["trialId"],
            "probeId": identity["probeId"],
            "transferId": transfer_id,
            "failedPhase": failed_phase,
            "reasonCode": reason_code,
        }
        request = dict(material)
        request.update({
            "type": "B0_FINALIZE_ABORT",
            "failureDigest": sha256_document(material),
        })
        try:
            responses = self._run_phase("ABORT", [request], trial_deadline_monotonic)
            return responses[_operation_key(request)], None
        except (PhaseDeadlineError, PhaseResponseError, ValueError, OSError) as exc:
            return None, str(exc)

    def finalize(self, *, study_run_id, trial_id, probe_id, challenge_request_id,
                 challenge_nonce, client_id, client_boot_id, server_id,
                 server_boot_id, samples, issued_client_wall_ns,
                 issued_client_monotonic_ns, trial_deadline_monotonic,
                 transfer_id=None):
        """Transfer and verify one candidate; never resend a logical operation.

        ``trial_deadline_monotonic`` is an absolute deadline from this client
        process. A single transfer-lease deadline is fixed before BEGIN and
        every phase/ABORT deadline is capped by both it and the trial deadline.
        On any protocol/validation failure this method makes at
        most one v3b2 ABORT group and reports its observed terminal state; an
        absent/negative ABORT is never reported as a confirmed abort.
        """
        if (not isinstance(samples, list) or len(samples) != 25 or
                any(not isinstance(sample, dict) or sample.get("sequence") != index
                    for index, sample in enumerate(samples, 1))):
            raise ValueError("expected 25 ordered sample objects before BEGIN")
        identity = {
            "protocol": PROTOCOL,
            "version": TRANSFER_VERSION,
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "probeId": probe_id,
        }
        transfer_id = transfer_id or uuid.uuid4().hex
        if (not isinstance(transfer_id, str) or len(transfer_id) != 32 or
                any(char not in "0123456789abcdef" for char in transfer_id)):
            raise ValueError("transfer_id must be 32 lowercase hexadecimal characters")
        identity["transferId"] = transfer_id
        transcript_digest = sample_transcript_digest(samples)
        issued_client_wall_ns = str(int(issued_client_wall_ns))
        issued_client_monotonic_ns = str(int(issued_client_monotonic_ns))

        # Reject all deterministic request-shape mistakes before opening a
        # server-side transfer. This prevents a malformed local sample from
        # turning a later phase into an avoidable partial transaction.
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": challenge_nonce,
            "clientBootId": client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript_digest,
            "issuedClientWallNs": issued_client_wall_ns,
            "issuedClientMonotonicNs": issued_client_monotonic_ns,
        })
        error = request_validation_error(begin)
        if error is not None:
            raise ValueError("invalid BEGIN input: " + error)
        sample_requests = []
        for index, sample in enumerate(samples, 1):
            request = dict(identity)
            request.update({
                "type": "B0_FINALIZE_SAMPLE",
                "copyOrdinal": 1,
                "sampleIndex": index,
                "sample": sample,
            })
            error = request_validation_error(request)
            if error is not None:
                raise ValueError("invalid sample %d input: %s" % (index, error))
            sample_requests.append(request)
        commit = dict(identity)
        commit.update({
            "type": "B0_FINALIZE_COMMIT",
            "copyOrdinal": 1,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": transcript_digest,
        })
        error = request_validation_error(commit)
        if error is not None:
            raise ValueError("invalid COMMIT input: " + error)

        phase_elapsed_ns = {}
        transfer_started_monotonic = time.monotonic()
        transfer_deadline_monotonic = min(
            trial_deadline_monotonic,
            transfer_started_monotonic + self.transfer_lease_seconds,
        )
        sent_datagrams_at_start = self.phase_client.sent_datagrams
        received_datagrams_at_start = self.phase_client.received_datagrams
        commit_ack = None
        active_phase = "BEGIN"

        def failure_diagnostics():
            transfer_keys = [
                key for key in self.phase_client._collectors
                if isinstance(key, tuple) and len(key) > 6 and key[5] == transfer_id
            ]
            commit_registered = any(key[6] == "B0_FINALIZE_COMMIT" for key in transfer_keys)
            if commit_ack is not None:
                commit_accepted = commit_ack.get("accepted") is True
                commit_outcome = ("ACKNOWLEDGED_COMMITTED" if commit_accepted else
                                  "ACKNOWLEDGED_NOT_ACCEPTED")
            else:
                commit_accepted = None
                commit_outcome = "OUTCOME_UNKNOWN" if commit_registered else "NOT_ATTEMPTED"
            return {
                "transferId": transfer_id,
                "commitOutcome": commit_outcome,
                "commitAccepted": commit_accepted,
                "commitCertificateId": (commit_ack.get("certificateId")
                                         if commit_ack is not None else None),
                "commitCertificateSha256": (commit_ack.get("certificateSha256")
                                             if commit_ack is not None else None),
                "commitCertificateChunkCount": (commit_ack.get("certificateChunkCount")
                                                 if commit_ack is not None else None),
                "registeredLogicalOperations": len(transfer_keys),
                "physicalRequestDatagrams": (
                    self.phase_client.sent_datagrams - sent_datagrams_at_start),
                "responseDatagramsReceived": (
                    self.phase_client.received_datagrams - received_datagrams_at_start),
                "transferElapsedNs": int(
                    (time.monotonic() - transfer_started_monotonic) * 1000000000),
                "transferLeaseNs": int(self.transfer_lease_seconds * 1000000000),
                "completedPhaseElapsedNs": dict(phase_elapsed_ns),
            }

        try:
            active_phase = "BEGIN"
            started = time.monotonic_ns()
            begin_responses = self._run_phase("BEGIN", [begin], transfer_deadline_monotonic)
            phase_elapsed_ns["BEGIN"] = time.monotonic_ns() - started
            begin_ack = begin_responses[_operation_key(begin)]
            if begin_ack.get("accepted") is not True:
                raise _StopTransfer("BEGIN", "SEMANTIC_REJECTED",
                                    begin_ack.get("reasonCode", "begin rejected"))

            active_phase = "SAMPLE_BATCH"
            started = time.monotonic_ns()
            sample_responses = self._run_phase(
                "SAMPLE_BATCH", sample_requests, transfer_deadline_monotonic)
            phase_elapsed_ns["SAMPLE_BATCH"] = time.monotonic_ns() - started
            for request in sample_requests:
                ack = sample_responses[_operation_key(request)]
                if ack.get("accepted") is not True:
                    raise _StopTransfer(
                        "SAMPLE_BATCH", "SEMANTIC_REJECTED",
                        "sample %d rejected: %s" % (
                            request["sampleIndex"], ack.get("reasonCode")))

            active_phase = "COMMIT"
            started = time.monotonic_ns()
            commit_responses = self._run_phase(
                "COMMIT", [commit], transfer_deadline_monotonic)
            phase_elapsed_ns["COMMIT"] = time.monotonic_ns() - started
            commit_ack = commit_responses[_operation_key(commit)]
            if commit_ack.get("accepted") is not True:
                raise _StopTransfer("COMMIT", "SEMANTIC_REJECTED",
                                    commit_ack.get("reasonCode", "commit rejected"))
            chunk_count = commit_ack.get("certificateChunkCount")
            payload_bytes = commit_ack.get("certificatePayloadBytes")
            if (isinstance(chunk_count, bool) or not isinstance(chunk_count, int) or
                    not 1 <= chunk_count <= MAX_CERTIFICATE_CHUNKS or
                    isinstance(payload_bytes, bool) or not isinstance(payload_bytes, int) or
                    not 1 <= payload_bytes <= MAX_CERTIFICATE_BYTES or
                    commit_ack.get("certificateChunkBytes") != CERTIFICATE_CHUNK_BYTES):
                raise _StopTransfer("COMMIT", "SIZE_LIMIT",
                                    "commit ACK advertised invalid certificate bounds")

            chunk_requests = []
            for chunk_index in range(chunk_count):
                request = dict(identity)
                request.update({
                    "type": "B0_CERTIFICATE_GET",
                    "certificateSha256": commit_ack["certificateSha256"],
                    "chunkIndex": chunk_index,
                })
                chunk_requests.append(request)
            active_phase = "CERTIFICATE_GET"
            started = time.monotonic_ns()
            chunk_responses = self._run_phase(
                "CERTIFICATE_GET", chunk_requests, transfer_deadline_monotonic)
            phase_elapsed_ns["CERTIFICATE_GET"] = time.monotonic_ns() - started

            chunks = []
            for request in chunk_requests:
                response = chunk_responses[_operation_key(request)]
                if (response.get("type") != "B0_CERTIFICATE_CHUNK" or
                        "chunkDataBase64" not in response or
                        response.get("chunkCount") != chunk_count or
                        response.get("certificateSha256") != commit_ack["certificateSha256"]):
                    raise _StopTransfer("CERTIFICATE_GET", "INVALID_RESPONSE",
                                        "certificate chunk identity or count mismatch")
                try:
                    chunk_data = base64.b64decode(response["chunkDataBase64"], validate=True)
                except (ValueError, TypeError) as exc:
                    raise _StopTransfer("CERTIFICATE_GET", "INVALID_RESPONSE",
                                        "invalid base64 chunk: %s" % exc)
                chunks.append(chunk_data)

            certificate_bytes = b"".join(chunks)
            if len(certificate_bytes) != payload_bytes:
                raise _StopTransfer("LOCAL_VALIDATION", "DIGEST_MISMATCH",
                                    "certificate payload length differs from commit ACK")
            certificate_sha = _sha256(certificate_bytes)
            if certificate_sha != commit_ack["certificateSha256"]:
                raise _StopTransfer("LOCAL_VALIDATION", "DIGEST_MISMATCH",
                                    "certificate SHA-256 differs from commit ACK")
            if commit_ack.get("certificateId") != "sha256:" + certificate_sha:
                raise _StopTransfer("LOCAL_VALIDATION", "DIGEST_MISMATCH",
                                    "commit ACK certificateId is not its SHA-256 content ID")
            try:
                certificate = json.loads(certificate_bytes.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, TypeError) as exc:
                raise _StopTransfer("LOCAL_VALIDATION", "INVALID_RESPONSE",
                                    "certificate is not UTF-8 JSON: %s" % exc)
            if not isinstance(certificate, dict) or canonical_bytes(certificate) != certificate_bytes:
                raise _StopTransfer("LOCAL_VALIDATION", "INVALID_RESPONSE",
                                    "certificate is not canonical JSON object")
            if sha256_document(certificate) != certificate_sha:
                raise _StopTransfer("LOCAL_VALIDATION", "DIGEST_MISMATCH",
                                    "decoded certificate digest mismatch")

            evidence_document = {
                "protocol": PROTOCOL,
                "version": self.plan["version"],
                "studyRunId": study_run_id,
                "trialId": trial_id,
                "qualificationPlanSha256": self.plan["planSha256"],
                "targetV3BPlanSha256": self.plan["v3bCompositionPlanSha256"],
                "challengeRequestId": challenge_request_id,
                "challengeNonce": challenge_nonce,
                "clientId": client_id,
                "serverId": server_id,
                "clientBootId": client_boot_id,
                "serverBootId": server_boot_id,
                "issuerBuildSha256": self.plan["issuerBuildSha256"],
                "verifierBuildSha256": self.plan["verifierBuildSha256"],
                "samples": samples,
                "issuedClientWallNs": int(issued_client_wall_ns),
                "issuedClientMonotonicNs": int(issued_client_monotonic_ns),
                "issuedServerWallNs": certificate.get("issuedServerWallNs"),
                "issuedServerMonotonicNs": certificate.get("issuedServerMonotonicNs"),
            }
            expected_fields = {
                "protocol": PROTOCOL,
                "version": CERTIFICATE_VERSION,
                "certificateType": CANDIDATE_TYPE,
                "formalQualification": False,
                "qualificationCandidate": True,
                "qualificationReportSha256": ZERO_HASH,
                "studyRunId": study_run_id,
                "trialId": trial_id,
                "planSha256": self.plan["v3bCompositionPlanSha256"],
                "qualificationPlanSha256": self.plan["planSha256"],
                "challengeRequestId": challenge_request_id,
                "challengeNonce": challenge_nonce,
                "issuerBuildSha256": self.plan["issuerBuildSha256"],
                "verifierBuildSha256": self.plan["verifierBuildSha256"],
                "clientId": client_id,
                "serverId": server_id,
                "clientBootId": client_boot_id,
                "serverBootId": server_boot_id,
                "issuedClientWallNs": int(issued_client_wall_ns),
                "issuedClientMonotonicNs": int(issued_client_monotonic_ns),
                "sampleCount": 25,
                "sampleTranscriptSha256": sha256_document(samples),
                "evidenceSha256": sha256_document(evidence_document),
            }
            mismatched_fields = [
                name for name, expected in expected_fields.items()
                if certificate.get(name) != expected
            ]
            if (not isinstance(certificate.get("certificateId"), str) or
                    not certificate.get("certificateId")):
                mismatched_fields.append("certificateId")
            if mismatched_fields:
                raise _StopTransfer("LOCAL_VALIDATION", "SEMANTIC_REJECTED",
                                    "candidate certificate field mismatch: " +
                                    ",".join(mismatched_fields))
            return {
                "transferId": transfer_id,
                "certificate": certificate,
                "certificateSha256": certificate_sha,
                "certificateBytes": len(certificate_bytes),
                "certificateChunkCount": chunk_count,
                "evidenceDocument": evidence_document,
                "phaseElapsedNs": phase_elapsed_ns,
                "transferElapsedNs": int((time.monotonic() - transfer_started_monotonic) * 1000000000),
                "transferLeaseNs": int(self.transfer_lease_seconds * 1000000000),
                "logicalOperationCount": 27 + chunk_count,
                "physicalRequestDatagrams": 3 * (27 + chunk_count),
            }
        except _StopTransfer as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                exc.phase, exc.reason_code)
            raise FinalizeTransferError(
                exc.phase, exc.reason_code, exc.detail,
                abort_response=abort_response, abort_error=abort_error,
                diagnostics=failure_diagnostics())
        except PhaseDeadlineError as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                active_phase, "PHASE_DEADLINE")
            raise FinalizeTransferError(
                active_phase, "PHASE_DEADLINE", str(exc),
                abort_response=abort_response, abort_error=abort_error,
                diagnostics=failure_diagnostics())
        except PhaseResponseError as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                active_phase, "INVALID_RESPONSE")
            raise FinalizeTransferError(
                active_phase, "INVALID_RESPONSE", str(exc),
                abort_response=abort_response, abort_error=abort_error,
                diagnostics=failure_diagnostics())
        except (KeyError, TypeError, ValueError, OSError) as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                "LOCAL_VALIDATION", "INVALID_RESPONSE")
            raise FinalizeTransferError(
                "LOCAL_VALIDATION", "INVALID_RESPONSE", str(exc),
                abort_response=abort_response, abort_error=abort_error,
                diagnostics=failure_diagnostics())

    def abort_after_begin(self, *, study_run_id, trial_id, probe_id,
                          challenge_nonce, client_boot_id, samples,
                          issued_client_wall_ns, issued_client_monotonic_ns,
                          trial_deadline_monotonic, transfer_id=None,
                          failed_phase="SAMPLE_BATCH",
                          reason_code="LOCAL_RESOURCE_ADMISSION_FAILED"):
        """Run the preregistered BEGIN→ABORT path without sending a sample.

        This is the planned local-resource-admission failure scenario. It emits
        exactly one three-copy BEGIN group followed by exactly one three-copy
        ABORT group; it never sends probe/finalize samples or retries either
        logical operation.
        """
        if (not isinstance(samples, list) or len(samples) != 25 or
                any(not isinstance(sample, dict) or sample.get("sequence") != index
                    for index, sample in enumerate(samples, 1))):
            raise ValueError("expected 25 ordered sample objects before BEGIN")
        identity = {
            "protocol": PROTOCOL,
            "version": TRANSFER_VERSION,
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "probeId": probe_id,
        }
        transfer_id = transfer_id or uuid.uuid4().hex
        if (not isinstance(transfer_id, str) or len(transfer_id) != 32 or
                any(char not in "0123456789abcdef" for char in transfer_id)):
            raise ValueError("transfer_id must be 32 lowercase hexadecimal characters")
        if failed_phase not in ABORT_PHASES or reason_code not in ABORT_REASONS:
            raise ValueError("abort phase or reason is outside the registered enum")
        identity["transferId"] = transfer_id
        begin = dict(identity)
        begin.update({
            "type": "B0_FINALIZE_BEGIN",
            "copyOrdinal": 1,
            "challengeNonce": challenge_nonce,
            "clientBootId": client_boot_id,
            "expectedSampleCount": 25,
            "sampleTranscriptSha256": sample_transcript_digest(samples),
            "issuedClientWallNs": str(int(issued_client_wall_ns)),
            "issuedClientMonotonicNs": str(int(issued_client_monotonic_ns)),
        })
        error = request_validation_error(begin)
        if error is not None:
            raise ValueError("invalid BEGIN input: " + error)
        transfer_started_monotonic = time.monotonic()
        transfer_deadline_monotonic = min(
            trial_deadline_monotonic,
            transfer_started_monotonic + self.transfer_lease_seconds,
        )
        try:
            begin_responses = self._run_phase(
                "BEGIN", [begin], transfer_deadline_monotonic)
            begin_ack = begin_responses[_operation_key(begin)]
            if begin_ack.get("accepted") is not True:
                raise _StopTransfer("BEGIN", "SEMANTIC_REJECTED",
                                    begin_ack.get("reasonCode", "begin rejected"))
        except _StopTransfer as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                exc.phase, exc.reason_code)
            raise FinalizeTransferError(
                exc.phase, exc.reason_code, exc.detail,
                abort_response=abort_response, abort_error=abort_error)
        except PhaseDeadlineError as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                "LOCAL_DEADLINE", "PHASE_DEADLINE")
            raise FinalizeTransferError(
                "LOCAL_DEADLINE", "PHASE_DEADLINE", str(exc),
                abort_response=abort_response, abort_error=abort_error)
        except (PhaseResponseError, KeyError, TypeError, ValueError, OSError) as exc:
            abort_response, abort_error = self._abort(
                identity, transfer_id, transfer_deadline_monotonic,
                "BEGIN", "INVALID_RESPONSE")
            raise FinalizeTransferError(
                "BEGIN", "INVALID_RESPONSE", str(exc),
                abort_response=abort_response, abort_error=abort_error)

        abort_response, abort_error = self._abort(
            identity, transfer_id, transfer_deadline_monotonic,
            failed_phase, reason_code)
        if (abort_response is None or abort_response.get("accepted") is not True or
                abort_response.get("terminalState") != "ABORTED" or
                abort_response.get("reasonCode") not in ("ABORTED", "IDENTICAL_REPLAY")):
            raise FinalizeTransferError(
                "ABORT", "INVALID_RESPONSE", "ABORT did not confirm ABORTED terminal state",
                abort_response=abort_response, abort_error=abort_error)
        return {
            "transferId": transfer_id,
            "beginAccepted": True,
            "abortConfirmed": True,
            "abortResponse": abort_response,
            "transferElapsedNs": int((time.monotonic() - transfer_started_monotonic) * 1000000000),
            "transferLeaseNs": int(self.transfer_lease_seconds * 1000000000),
            "logicalOperationCount": 2,
            "physicalRequestDatagrams": 6,
        }

