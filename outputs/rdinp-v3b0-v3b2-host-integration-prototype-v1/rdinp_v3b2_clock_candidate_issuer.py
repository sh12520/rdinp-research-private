#!/usr/bin/env python3
"""Unfrozen adapter from v3b2 chunked finalize to the v3b0 candidate issuer.

This module is a local integration prototype. It does not open sockets, change
the frozen V3-B0 plan, authenticate peers, or make a formal qualification
claim. The transport is the v3b2 socketless endpoint; this adapter binds its
completed sample transcript to the legacy probe ledger and candidate builder.
"""
from __future__ import print_function

import hashlib
import uuid

from clock_math import build_certificate, canonical_bytes, sha256_document, wall_step_residual_ns
from rdinp_v3b2_datagram_endpoint import DatagramEndpoint
from rdinp_v3b2_finalize_transfer_reference import TransferLedger


PROTOCOL = "6G-RDINP"
TRANSFER_VERSION = "clock-implementation-qualification-v3b2"
SAMPLE_FIELDS = (
    "clientSendWallNs", "clientSendMonotonicNs",
    "serverReceiveWallNs", "serverReceiveMonotonicNs",
    "serverSendWallNs", "serverSendMonotonicNs",
)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


class _BoundTransferLedger(TransferLedger):
    def __init__(self, owner, lease_duration_ns, max_transfers):
        self.owner = owner
        TransferLedger.__init__(
            self,
            lease_duration_ns=lease_duration_ns,
            certificate_builder=owner.build_certificate_bytes,
            semantic_validator=owner.validate_transcript,
            max_transfers=max_transfers,
            max_active_transfers=1,
        )

    def begin(self, envelope, now_ns):
        identity = (envelope.get("studyRunId"), envelope.get("trialId"),
                    envelope.get("probeId"))
        context = self.owner.contexts.get(identity)
        if context is None:
            return {"accepted": False, "reasonCode": "IDENTITY_MISMATCH",
                    "expectedSampleCount": 25}
        if (envelope.get("challengeNonce") != context["challengeNonce"] or
                envelope.get("clientBootId") != context["clientBootId"]):
            return {"accepted": False, "reasonCode": "IDENTITY_MISMATCH",
                    "expectedSampleCount": 25}
        result = TransferLedger.begin(self, envelope, now_ns)
        if result.get("accepted") is True:
            transfer = self.transfers[envelope["transferId"]]
            anchors = {
                "issuedClientWallNs": envelope["issuedClientWallNs"],
                "issuedClientMonotonicNs": envelope["issuedClientMonotonicNs"],
            }
            previous = transfer.get("adapterIssuanceAnchors")
            if previous is not None and previous != anchors:
                return {"accepted": False, "reasonCode": "IDENTITY_MISMATCH",
                        "expectedSampleCount": 25}
            transfer["adapterContextKey"] = identity
            transfer["adapterIssuanceAnchors"] = anchors
        return result


class ClockCandidateIssuerAdapter(object):
    """Bind v3b2 commits to one pre-existing v3b0 probe-state record."""

    def __init__(self, plan, server_id, server_boot_id,
                 lease_duration_ns=5000000000, max_transfers=15,
                 max_wire_payload_bytes=1000, max_cached_request_digests=4000):
        if not isinstance(plan, dict):
            raise TypeError("plan must be a decoded qualification-plan object")
        self.plan = plan
        self.server_id = server_id
        self.server_boot_id = server_boot_id
        self.contexts = {}
        self.ledger = _BoundTransferLedger(self, lease_duration_ns, max_transfers)
        self.endpoint = DatagramEndpoint(
            self.ledger,
            max_wire_payload_bytes=max_wire_payload_bytes,
            max_cached_request_digests=max_cached_request_digests,
        )

    def register_probe_context(self, state):
        """Register an already-issued legacy challenge and server probe ledger."""
        required = ("studyRunId", "trialId", "probeId", "challengeNonce",
                    "challengeRequestId", "clientId", "clientBootId", "trialPlan",
                    "probeResponses")
        if any(key not in state for key in required):
            raise ValueError("legacy probe state is missing required binding fields")
        identity = (state["studyRunId"], state["trialId"], state["probeId"])
        if identity in self.contexts:
            raise ValueError("probe context already registered")
        self.contexts[identity] = state

    def _context_for(self, transfer):
        key = transfer.get("adapterContextKey")
        context = self.contexts.get(key)
        if context is None:
            raise ValueError("transfer is not bound to an issued probe context")
        if tuple(transfer["identity"][:3]) != key:
            raise ValueError("transfer identity differs from its probe context")
        if (transfer.get("challengeNonce") != context["challengeNonce"] or
                transfer.get("clientBootId") != context["clientBootId"]):
            raise ValueError("transfer nonce or client boot binding differs")
        return context

    def _transfer_for_samples(self, samples):
        sample_map = {item.get("sequence"): item for item in samples
                      if isinstance(item, dict)}
        for transfer in self.ledger.transfers.values():
            if transfer.get("state") != "OPEN":
                continue
            if (len(transfer.get("samples", {})) == 25 and
                    all(transfer["samples"].get(index) == sample_map.get(index)
                        for index in range(1, 26))):
                return transfer
        return None

    def validate_transcript(self, samples):
        """Require exact match with the probe requests/responses seen by server."""
        if not isinstance(samples, list) or len(samples) != 25:
            return False
        transfer = self._transfer_for_samples(samples)
        if transfer is None:
            return False
        try:
            context = self._context_for(transfer)
            anchors = transfer["adapterIssuanceAnchors"]
            issued_client_wall = int(anchors["issuedClientWallNs"])
            issued_client_mono = int(anchors["issuedClientMonotonicNs"])
            for expected_sequence, sample in enumerate(samples, 1):
                if sample.get("sequence") != expected_sequence:
                    return False
                key = (expected_sequence, int(sample["attempt"]))
                cached = context["probeResponses"].get(key)
                if cached is None:
                    return False
                response = cached["response"]
                for name in SAMPLE_FIELDS:
                    if str(sample[name]) != str(response[name]):
                        return False
                if sample.get("requestPayloadSha256") != cached["requestDigest"]:
                    return False
                if sample.get("responsePayloadSha256") != _sha256(cached["wire"]):
                    return False
                if int(sample["clientReceiveMonotonicNs"]) < int(sample["clientSendMonotonicNs"]):
                    return False
            if issued_client_mono < max(int(item["clientReceiveMonotonicNs"])
                                        for item in samples):
                return False
            issued_server_wall = _wall_ns()
            issued_server_mono = _monotonic_ns()
            first = samples[0]
            tolerance = int(self.plan["profile"]["maximumWallMonotonicDivergenceNs"])
            client_residual = wall_step_residual_ns(
                issued_client_wall, first["clientReceiveWallNs"],
                issued_client_mono, first["clientReceiveMonotonicNs"])
            server_residual = wall_step_residual_ns(
                issued_server_wall, first["serverSendWallNs"],
                issued_server_mono, first["serverSendMonotonicNs"])
            if abs(client_residual) > tolerance or abs(server_residual) > tolerance:
                return False
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
        return True

    def build_certificate_bytes(self, transfer, samples, transcript_digest):
        context = self._context_for(transfer)
        anchors = transfer["adapterIssuanceAnchors"]
        issued_client_wall = int(anchors["issuedClientWallNs"])
        issued_client_mono = int(anchors["issuedClientMonotonicNs"])
        issued_server_wall = _wall_ns()
        issued_server_mono = _monotonic_ns()
        study_run_id, trial_id, probe_id, transfer_id = transfer["identity"]
        certificate_id = "v3b0q-" + uuid.uuid4().hex
        issuance = {
            "certificateId": certificate_id,
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "challengeRequestId": context["challengeRequestId"],
            "challengeNonce": context["challengeNonce"],
            "clientId": context["clientId"],
            "serverId": self.server_id,
            "clientBootId": context["clientBootId"],
            "serverBootId": self.server_boot_id,
            "issuedClientWallNs": issued_client_wall,
            "issuedClientMonotonicNs": issued_client_mono,
            "issuedServerWallNs": issued_server_wall,
            "issuedServerMonotonicNs": issued_server_mono,
        }
        evidence_document = {
            "protocol": PROTOCOL,
            "version": self.plan["version"],
            "studyRunId": study_run_id,
            "trialId": trial_id,
            "qualificationPlanSha256": self.plan["planSha256"],
            "targetV3BPlanSha256": self.plan["v3bCompositionPlanSha256"],
            "challengeRequestId": context["challengeRequestId"],
            "challengeNonce": context["challengeNonce"],
            "clientId": context["clientId"],
            "serverId": self.server_id,
            "clientBootId": context["clientBootId"],
            "serverBootId": self.server_boot_id,
            "issuerBuildSha256": self.plan["issuerBuildSha256"],
            "verifierBuildSha256": self.plan["verifierBuildSha256"],
            "samples": samples,
            "issuedClientWallNs": issued_client_wall,
            "issuedClientMonotonicNs": issued_client_mono,
            "issuedServerWallNs": issued_server_wall,
            "issuedServerMonotonicNs": issued_server_mono,
        }
        evidence_sha = sha256_document(evidence_document)
        certificate = build_certificate(samples, issuance, self.plan, evidence_sha)
        certificate_sha = sha256_document(certificate)
        context.update({
            "certificate": certificate,
            "certificateSha256": certificate_sha,
            "evidenceDocument": evidence_document,
            "evidenceSha256": evidence_sha,
            "finalizeTranscriptSha256": transcript_digest,
            "transferId": transfer_id,
        })
        return canonical_bytes(certificate)


def _wall_ns():
    import time
    return int(time.time() * 1000000000)


def _monotonic_ns():
    import time
    return int(time.monotonic() * 1000000000)
