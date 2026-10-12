"""Offline INTENT timeout evidence, not a cause/remote-resource determination.

The deliberately narrow subset has no supplied delivered response in its final
pending phase. Late delivered replies need occurrence timestamps and are outside
this candidate. No existing wire schema or terminal enum is changed.
"""
import hashlib

import signed_trace_resource_evidence_v1 as reference
from bidirectional_exchange_loss_binding import audit_bidirectional_exchange_loss_bytes
from negotiation_terminal_trace import audit_bytes as audit_trace
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import MAX_MESSAGE_BYTES

ROOT = reference.ROOT
PINS = dict(reference.PINS, **{
    "signed_trace_resource_evidence_v1.py": "d118d37ee92e5decd2592822fbb5a5361decdca1a490942cec7a9c34c4dccaf9"})
FALSE_GATES = (*reference.FALSE_GATES, "archiveSourceAuthenticated")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def audit_signed_intent_timeout_evidence_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder):
    """Eleven inputs; intentionally no resource snapshot or live ledger argument."""
    result = {"valid": False, "errors": [], "signedExchangeAudit": None,
        "traceAudit": None, "phaseLossAudits": [],
        "localSignedTimeoutEvidenceConsistent": False,
        "allSuppliedMessageSignaturesVerified": False,
        "suppliedTraceLossBindingVerified": False,
        "suppliedTraceTimeArithmeticConsistent": False,
        "requestLossBoundsHeldInGivenTrace": False,
        "responseLossBoundsHeldInGivenTrace": False,
        "localTraceTerminal": None, "localPrefixCandidateTerminal": None,
        "localCandidateTerminalDerived": False,
        "localResourceCoRecordConsistent": False,
        "atomicSnapshotBindingVerified": False, "remoteResourceOutcome": "UNKNOWN",
        "actualTimeoutCauseEstablished": False,
        "nodeIndependentTimeoutJoinVerified": False,
        "signatureScope": "SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY",
        "acceptanceScope": "SIGNED_INTENT_TIMEOUT_PYTHON_V1_NO_DELIVERED_FINAL_RESPONSE_SUBSET",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in FALSE_GATES})
    try:
        for raw, cap in ((plan_raw, MAX_MESSAGE_BYTES), (trace_raw, MAX_MESSAGE_BYTES),
                         (bindings_raw, 128 * 1024)):
            if type(raw) is not bytes or len(raw) > cap:
                raise ValueError("bounded native plan/trace/bindings bytes required")
        for name, digest in PINS.items():
            if _sha((ROOT / name).read_bytes()) != digest:
                raise ValueError("unreviewed timeout dependency bytes: " + name)
        pairs, histories, qdrops, arrivals, sdrops = reference._freeze_inputs(
            pairs, request_histories, request_drop_histories,
            arrival_histories, response_drop_histories)
        if len(pairs) not in (1, 2) or pairs[-1][1] is not None:
            raise ValueError("one or two INTENT phases ending in a pending request required")
        if any(len(items) != len(pairs) for items in (histories, qdrops, arrivals, sdrops)):
            raise ValueError("one history/loss/mapping list per selected phase required")
        for labels, occurrences in ((qdrops, histories), (sdrops, arrivals)):
            for bits, events in zip(labels, occurrences):
                if len(bits) != len(events) or any(type(bit) is not bool for bit in bits):
                    raise ValueError("exact strict boolean loss labels required")
        # A delivered final reply without receipt timing cannot safely be treated
        # as an on-time no-response timeout. This is an unsupported subset, not
        # a new protocol rule or proof that such a real trace is invalid.
        if any(not dropped for dropped in sdrops[-1]):
            raise ValueError("delivered final replies need a versioned receipt-time contract")
        signed = reference.signed_gate.audit_signed_client_exchanges_bytes(
            plan_raw, pairs, histories, arrivals, bindings_raw,
            expected_negotiation_id, expected_initiator, expected_responder)
        result["signedExchangeAudit"] = signed
        if not signed["valid"] or signed["localCandidateTerminalDerived"]:
            raise ValueError("pending signed INTENT prefix rejected: " + "; ".join(signed["errors"]))
        trace, plan = parse_strict(trace_raw), parse_strict(plan_raw)
        canonicalize(trace); canonicalize(plan)
        checked = audit_trace(plan_raw, trace_raw)
        result["traceAudit"] = checked
        if not checked["valid"]:
            raise ValueError("timeout trace rejected: " + "; ".join(checked["errors"]))
        if trace["terminal"] != "ASSUMPTION_BOUND_EXCEEDED" or len(trace["phases"]) != len(pairs):
            raise ValueError("trace must be the same incomplete INTENT timeout prefix")
        phases = []
        for i, ((q, s), history, drops, mapped, response_drops, phase) in enumerate(zip(
                pairs, histories, qdrops, arrivals, sdrops, trace["phases"])):
            request = parse_strict(q)
            if phase["phaseId"] != request["phaseId"] or phase["requestAttemptsSent"] != len(history):
                raise ValueError("trace phase identity/count differs from exact supplied requests")
            if s is None:
                if not history or history[-1] != q or phase["completedAtMs"] is not None:
                    raise ValueError("pending request must be final supplied send in incomplete phase")
            else:
                response = parse_strict(s)
                kind = "OFFER" if response["body"]["status"] == "RESOURCE_OFFER" else "REJECT"
                if (phase["completedAtMs"] is None or
                        phase["responseToAttempt"] != request["messageAttempt"] or
                        phase["responseDigest"] != response["body"]["decisionDigest"] or
                        phase["resultKind"] != kind):
                    raise ValueError("completed INTENT trace differs from selected signed reply")
            loss = audit_bidirectional_exchange_loss_bytes(plan_raw, history, drops, mapped, response_drops)
            if not loss["valid"] or not loss["withinRegistered2ABudget"]:
                raise ValueError("finite phase evidence exceeds registered datagram budget")
            if s is not None and not any(entry[1][0] == s and not dropped
                                        for entry, dropped in zip(mapped, response_drops)):
                raise ValueError("completed selected response is not reported delivered")
            phases.append(loss)
        if sum(p["observedLogicalDatagrams"] for p in phases) > plan["rejectMaxWireDatagrams"]:
            raise ValueError("finite prefix exceeds intent-branch datagram budget")
        manifest = {"contract": "RDINP-SIGNED-INTENT-TIMEOUT-V1-CANDIDATE",
            "planWireSha256": _sha(plan_raw), "traceWireSha256": _sha(trace_raw),
            "callerBindingsWireSha256": _sha(bindings_raw),
            "expectedNegotiationId": expected_negotiation_id,
            "expectedInitiatorId": expected_initiator, "expectedResponderId": expected_responder,
            "phases": [{"selectedRequestWireSha256": _sha(q),
                "selectedResponseWireSha256": None if s is None else _sha(s),
                "requestSends": [{"wireSha256": _sha(raw), "dropped": bit}
                                 for raw, bit in zip(history, drops)],
                "arrivals": [{"requestWireSha256": _sha(qraw),
                    "responseWireSha256": _sha(replies[0]), "responseDropped": bit}
                    for (qraw, replies), bit in zip(mapped, response_drops)]}
                for (q, s), history, drops, mapped, response_drops in zip(
                    pairs, histories, qdrops, arrivals, sdrops)]}
        result.update(valid=True, localSignedTimeoutEvidenceConsistent=True,
            allSuppliedMessageSignaturesVerified=True, suppliedTraceLossBindingVerified=True,
            suppliedTraceTimeArithmeticConsistent=True, phaseLossAudits=phases,
            requestLossBoundsHeldInGivenTrace=all(p["requestBoundHeldInGivenTrace"] for p in phases),
            responseLossBoundsHeldInGivenTrace=all(p["responseBoundHeldInGivenTrace"] for p in phases),
            localTraceTerminal=trace["terminal"], manifest=manifest,
            manifestJcsSha256=_sha(canonicalize(manifest)))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
        result["errors"].append(str(exc))
    return result
