#!/usr/bin/env python3
"""Unfrozen bridge from the legacy V3-B0 server loop to v3b2 finalize.

The caller keeps ownership of its single UDP socket and invokes ``dispatch``
after JSON decoding but before the legacy protocol/version gate. This bridge
registers existing probe state with the candidate issuer, routes only v3b2
finalize messages, emits ACK copies contiguously, and records request/response
identity fields through the caller-provided evidence callback.
"""
from __future__ import print_function

import json

from rdinp_v3b2_clock_candidate_issuer import ClockCandidateIssuerAdapter
from rdinp_v3b2_server_router import V3B2FinalizeRouter


class V3B2LegacyServerBridge(object):
    def __init__(self, plan, server_id, server_boot_id,
                 lease_duration_ns=5000000000, max_transfers=15,
                 max_wire_payload_bytes=1000, max_cached_request_digests=4000):
        self.issuer = ClockCandidateIssuerAdapter(
            plan=plan,
            server_id=server_id,
            server_boot_id=server_boot_id,
            lease_duration_ns=lease_duration_ns,
            max_transfers=max_transfers,
            max_wire_payload_bytes=max_wire_payload_bytes,
            max_cached_request_digests=max_cached_request_digests,
        )
        self.router = V3B2FinalizeRouter(self.issuer.endpoint)

    def register_probe_context(self, study_run_id, trial_id, state):
        if not isinstance(study_run_id, str) or not study_run_id:
            raise ValueError("study_run_id must be nonempty")
        if not isinstance(trial_id, str) or not trial_id:
            raise ValueError("trial_id must be nonempty")
        if not isinstance(state, dict):
            raise TypeError("legacy probe state must be an object")
        if state.get("studyRunId", study_run_id) != study_run_id:
            raise ValueError("legacy state studyRunId collision")
        if state.get("trialId", trial_id) != trial_id:
            raise ValueError("legacy state trialId collision")
        state["studyRunId"] = study_run_id
        state["trialId"] = trial_id
        self.issuer.register_probe_context(state)

    def dispatch(self, payload, message, peer, sock, record, now_ns):
        """Consume one v3b2 request, or return None for the legacy handler."""
        if not self.router.matches(message):
            return None

        record(
            "SERVER_V3B2_FINALIZE_REQUEST",
            payload=payload,
            peer=peer,
            studyRunId=message.get("studyRunId"),
            trialId=message.get("trialId"),
            probeId=message.get("probeId"),
            transferId=message.get("transferId"),
            messageType=message.get("type"),
            requestCopyOrdinal=message.get("copyOrdinal"),
        )

        def send_response(response_payload, response_peer):
            # Send the exact canonical endpoint payload; do not rebuild or
            # mutate it in the host bridge.
            sock.sendto(response_payload, response_peer)
            response = json.loads(response_payload.decode("utf-8"))
            record(
                "SERVER_V3B2_FINALIZE_RESPONSE",
                payload=response_payload,
                peer=response_peer,
                studyRunId=response.get("studyRunId"),
                trialId=response.get("trialId"),
                probeId=response.get("probeId"),
                transferId=response.get("transferId"),
                messageType=response.get("type"),
                responseCopyOrdinal=response.get("copyOrdinal"),
                causedByRequestCopyOrdinal=response.get("causedByRequestCopyOrdinal"),
                sampleIndex=response.get("sampleIndex"),
                chunkIndex=response.get("chunkIndex"),
            )

        result = self.router.dispatch(
            payload, message, peer, send_response, now_ns)
        record(
            "SERVER_V3B2_FINALIZE_DISPOSITION",
            studyRunId=message.get("studyRunId"),
            trialId=message.get("trialId"),
            transferId=message.get("transferId"),
            messageType=message.get("type"),
            requestCopyOrdinal=message.get("copyOrdinal"),
            status=result.get("status"),
            reason=result.get("reason"),
        )
        return result

