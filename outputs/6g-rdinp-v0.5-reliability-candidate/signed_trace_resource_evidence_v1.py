"""Same-input signed exchange, finite trace/loss and local snapshot evidence join.

No endpoint, authorization, external clock/capture or resource controller. Recovery
acceptance checks supplied trace/loss/messages only and requires ledger=None.
"""

import hashlib
import sqlite3

import signed_client_exchanges_v1 as signed_gate
import complete_negotiation_evidence_v1 as resource_gate
from bidirectional_exchange_loss_binding import audit_trace_bidirectional_loss_histories_bytes
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import MAX_MESSAGE_BYTES

ROOT = signed_gate.ROOT
PINS = dict(signed_gate.PINS, **{
    "resource_ledger.py": "ff0c3be39b73302b8172c702bc3b0e9315040e50ca86e173af1f7e4069170e6c",
    "roundtrip_reliability.py": "b5afd990f2e3d3f6543332c4b096a82255b36407bb3f7e11e93eb10d3bc9e169",
    "known_terminal_ledger_binding_v3.py": "77e449a10d331ece76c695249506d84f42cbafdb4c46d142784e565c18d6fa08",
    "negotiation_trace_transcript.py": "1e1c1e1445cbfaf80727fcef3645cfbc17aab336bc11d8f4d7289a4836234465",
    "signed_client_exchanges_v1.py": "b8b0b52ccc5676838a6a24b808f824a66bbcd97f42383700c33ecb176b100363",
    "bidirectional_exchange_loss_binding.py": "29ffa3181daf90d5fb75250802e480b366968e21678be78f995dff95b7e1fbd2",
    "negotiation_terminal_trace.py": "4d4283ac797ab0a33cf7b89f8a77b7daf8dc3834585bd0a5e2b90f71ebc9d2b3",
    "request_loss_egress_binding.py": "bdedb7a892f06732090a4b7d86ebf7b7ba20ad29be06deae789f3ec25cd2f591",
    "loss_stream_scope.py": "3b2362c086fe0ce17e6bcd178592394338f3d1a92bd94a46379362c41d77a819",
    "known_terminal_ledger_binding.py": "f1cc0eced4f447769cf7a2c8eda89aaa373bae472342411dbbe199cc29ed9d0f",
    "known_terminal_ledger_binding_v2.py": "50e87d5f051e126333387bc966e9e788fc642e10e5c6fe235b0ed125f47e0031",
    "complete_negotiation_evidence_v1.py": "a80b7876f91ce36541c1b6c16035756e3e460973a837bc12c2d800ebc514c32a"
})
KNOWN = frozenset(("RESOURCE_COMMITTED", "RESOURCE_REJECTED"))
FALSE_GATES = (*signed_gate.history_gate.FALSE_GATES, "responseEgressVerified",
    "lossObservationProvenanceVerified", "snapshotSourceAuthenticated",
    "serverClockQualified", "traceToServerTimeBridgeVerified",
    "eventTimestampIsEffectLinearization", "planTraceLedgerCryptographicallyAuthenticated")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _frozen_sequence(value, maximum, label):
    # A private bounded image, not an atomic snapshot of caller threads.
    # Exact native types avoid invoking caller-overridden iteration methods.
    if type(value) not in (list, tuple):
        raise ValueError(label + " requires a native list/tuple")
    copied = tuple(value[:maximum+1])
    if len(copied) > maximum:
        raise ValueError(label + " exceeds local tool count cap")
    return copied


def _freeze_inputs(pairs, requests, request_drops, arrivals, response_drops):
    selected = []
    for pair in _frozen_sequence(pairs, 4, "selected pairs"):
        pair = _frozen_sequence(pair, 2, "selected pair")
        if len(pair) != 2:
            raise ValueError("selected pair needs request and optional response")
        selected.append(pair)
    histories = tuple(_frozen_sequence(h, 289, "request history")
        for h in _frozen_sequence(requests, 4, "request histories"))
    request_labels = tuple(_frozen_sequence(h, 289, "request loss labels")
        for h in _frozen_sequence(request_drops, 4, "request loss lists"))
    response_labels = tuple(_frozen_sequence(h, 289, "response loss labels")
        for h in _frozen_sequence(response_drops, 4, "response loss lists"))
    mapped = []
    for phase in _frozen_sequence(arrivals, 4, "arrival histories"):
        phase_image = []
        for entry in _frozen_sequence(phase, 289, "arrival history"):
            entry = _frozen_sequence(entry, 2, "arrival entry")
            if len(entry) != 2:
                raise ValueError("arrival entry needs request and response list")
            replies = _frozen_sequence(entry[1], 1, "arrival responses")
            if len(replies) != 1:
                raise ValueError("one response occurrence per arrival required")
            phase_image.append((entry[0], replies))
        mapped.append(tuple(phase_image))
    return tuple(selected), histories, request_labels, tuple(mapped), response_labels


def audit_signed_trace_resource_evidence_bytes(
        plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
        arrival_histories, response_drop_histories, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder, ledger):
    """Twelve raw/caller inputs; ledger required for known outcome, None for recovery.

    Successful known evidence joins all arrivals and durable results within the
    existing one SQLite read snapshot. Successful recovery evidence explicitly
    has no resource snapshot or known remote outcome. Neither authenticates time.
    """
    result = {"valid": False, "errors": [], "signedExchangeAudit": None,
        "traceLossAudit": None, "resourceEvidenceAudit": None,
        "localSignedEvidenceChainConsistent": False,
        "allSuppliedMessageSignaturesVerified": False,
        "suppliedTraceLossBindingVerified": False, "suppliedTraceTimeArithmeticConsistent": False,
        "localResourceCoRecordConsistent": False, "atomicSnapshotBindingVerified": False,
        "requestLossBoundsHeldInGivenTrace": False, "responseLossBoundsHeldInGivenTrace": False,
        "localTraceTerminal": None, "localPrefixCandidateTerminal": None,
        "localCandidateTerminalDerived": False, "remoteResourceOutcome": "UNKNOWN",
        "signatureScope": "SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY",
        "acceptanceScope": "SIGNED_TRACE_RESOURCE_PYTHON_V1_REFERENCE_ONLY",
        "nodeResourceSnapshotReplayEquivalent": False,
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in FALSE_GATES})
    try:
        if type(trace_raw) is not bytes or len(trace_raw) > MAX_MESSAGE_BYTES:
            raise ValueError("bounded raw trace bytes required")
        for name, digest in PINS.items():
            if _sha((ROOT / name).read_bytes()) != digest:
                raise ValueError("unreviewed signed trace/resource dependency bytes: " + name)
        # Every child and manifest sees this one immutable container image.
        # Message/plan/trace/roster bytes and expected strings are then checked
        # by the existing gates; no copied mutable message dictionaries exist.
        (pairs, request_histories, request_drop_histories, arrival_histories,
         response_drop_histories) = _freeze_inputs(pairs, request_histories,
            request_drop_histories, arrival_histories, response_drop_histories)
        # Enforce native drop-label shape/caps before legacy trace/loss processing.
        if not isinstance(pairs, (list, tuple)) or len(pairs) > 4:
            raise ValueError("zero to four selected pairs required")
        for observations, histories in ((request_drop_histories, request_histories),
                                        (response_drop_histories, arrival_histories)):
            if (not isinstance(observations, (list, tuple)) or len(observations) != len(pairs) or
                    not isinstance(histories, (list, tuple)) or len(histories) != len(pairs)):
                raise ValueError("one supplied loss list per selected phase required")
            for labels, history in zip(observations, histories):
                if (not isinstance(labels, (list, tuple)) or len(labels) > 289 or
                        not isinstance(history, (list, tuple)) or len(labels) != len(history) or
                        any(type(label) is not bool for label in labels)):
                    raise ValueError("one bounded strict boolean loss label per occurrence required")
        signed = signed_gate.audit_signed_client_exchanges_bytes(
            plan_raw, pairs, request_histories, arrival_histories, bindings_raw,
            expected_negotiation_id, expected_initiator, expected_responder)
        result["signedExchangeAudit"] = signed
        if not signed["valid"]:
            raise ValueError("signed exchange rejected: " + "; ".join(signed["errors"]))
        trace = parse_strict(trace_raw)
        canonicalize(trace)  # Scalar Unicode/safe-integer profile; raw layout is retained.
        if not isinstance(trace, dict) or trace.get("terminal") not in (*KNOWN, "RECOVERY_REQUIRED"):
            raise ValueError("this evidence join supports known and existing recovery traces only")
        terminal = trace["terminal"]
        # No later known server row may turn the client's recovery input into success.
        if terminal == "RECOVERY_REQUIRED" and ledger is not None:
            raise ValueError("recovery trace requires ledger=None; no snapshot outcome promotion")
        loss = audit_trace_bidirectional_loss_histories_bytes(
            plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
            arrival_histories, response_drop_histories)
        result["traceLossAudit"] = loss
        if not loss["valid"]:
            raise ValueError("trace/loss rejected: " + "; ".join(loss["errors"]))
        if terminal in KNOWN:
            if signed["localPrefixCandidateTerminal"] != terminal or not signed["localCandidateTerminalDerived"]:
                raise ValueError("known trace differs from signed selected-prefix candidate")
            resource = resource_gate.audit_complete_negotiation_evidence_bytes(
                plan_raw, trace_raw, pairs, request_histories, request_drop_histories,
                arrival_histories, response_drop_histories, ledger)
            result["resourceEvidenceAudit"] = resource
            if not resource["valid"]:
                raise ValueError("resource co-record rejected: " + "; ".join(resource["errors"]))
        else:
            if signed["localCandidateTerminalDerived"]:
                raise ValueError("recovery trace contradicts a known signed-prefix candidate")
            resource = None
        manifest = {"contract": "RDINP-SIGNED-TRACE-RESOURCE-JOIN-V1-CANDIDATE",
            "planWireSha256": _sha(plan_raw), "traceWireSha256": _sha(trace_raw),
            "callerBindingsWireSha256": _sha(bindings_raw),
            "expectedNegotiationId": expected_negotiation_id,
            "expectedInitiatorId": expected_initiator, "expectedResponderId": expected_responder,
            "suppliedTraceTerminal": terminal,
            "resourceSnapshotManifestJcsSha256": None if resource is None else resource["manifestJcsSha256"],
            "phases": []}
        for selected, requests, drops, arrivals, response_drops in zip(
                pairs, request_histories, request_drop_histories,
                arrival_histories, response_drop_histories):
            manifest["phases"].append({
                "phaseId": parse_strict(selected[0])["phaseId"],
                "selectedRequestWireSha256": _sha(selected[0]),
                "selectedResponseWireSha256": None if selected[1] is None else _sha(selected[1]),
                "requestSends": [{"wireSha256": _sha(raw), "dropped": dropped}
                                 for raw, dropped in zip(requests, drops)],
                "arrivals": [{"requestWireSha256": _sha(q), "responseWireSha256": _sha(s[0]),
                              "responseDropped": dropped}
                             for (q, s), dropped in zip(arrivals, response_drops)]})
        result.update(valid=True, localSignedEvidenceChainConsistent=True,
            allSuppliedMessageSignaturesVerified=True, suppliedTraceLossBindingVerified=True,
            suppliedTraceTimeArithmeticConsistent=True,
            localResourceCoRecordConsistent=resource is not None,
            atomicSnapshotBindingVerified=resource is not None,
            requestLossBoundsHeldInGivenTrace=loss["requestLossBoundsHeldInGivenTrace"],
            responseLossBoundsHeldInGivenTrace=loss["responseLossBoundsHeldInGivenTrace"],
            localTraceTerminal=terminal,
            localPrefixCandidateTerminal=signed["localPrefixCandidateTerminal"],
            localCandidateTerminalDerived=signed["localCandidateTerminalDerived"],
            manifest=manifest, manifestJcsSha256=_sha(canonicalize(manifest)))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            RecursionError, sqlite3.Error) as exc:
        result["errors"].append(str(exc))
    return result

