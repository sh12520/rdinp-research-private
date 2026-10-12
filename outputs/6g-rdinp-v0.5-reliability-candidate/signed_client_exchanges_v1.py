"""Join signed client history to all supplied request-arrival/response pairs.

This is a pure, provenance-unqualified input audit, not an endpoint or a clock.
Only an exact duplicate signed response may reuse its identity as another
occurrence; every occurrence still costs budget and is independently checked.
"""
import hashlib
from collections import Counter

import signed_client_history_v1 as history_gate
import signed_http_pair_v1 as pair_gate
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import MAX_MESSAGE_BYTES

ROOT = history_gate.ROOT
PINS = dict(history_gate.PINS, **{
    "signed_client_history_v1.py": "b5f83916fd8bc99d6d38493ae76c2cc15f96f55e2510a289a9e3ac4a59a3266f",
})
MAX_EXCHANGE_BYTES = 32 * 1024 * 1024
PHASES = ("INTENT_INITIAL", "INTENT_REPLAY", "COMMIT_INITIAL", "COMMIT_REPLAY")


def _key_id(message):
    return canonicalize([message["sender"]["agentId"], message["sender"]["role"],
        *[message["signature"][n] for n in ("kid", "alg", "format")]])


def audit_signed_client_exchanges_bytes(plan_raw, pairs, histories, arrivals, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder):
    """Eight raw inputs. arrivals[i] is [(request bytes, [one response bytes])].

    Arrival order is not required to equal supplied request occurrence order.
    Exact request occurrence multiplicity bounds the mapping, not an assumed
    transport FIFO or a caller's drop label. Missing client response stays unknown.
    """
    result = {"valid": False, "errors": [], "historyAudit": None, "exchangeChecks": [],
        "suppliedArrivalResponseMappingVerified": False, "suppliedArrivalPairSignaturesVerified": False,
        "suppliedResponseDecisionsConsistentWithinPhase": False, "suppliedSelectedPairsLocated": False,
        "localPrefixCandidateTerminal": None, "localCandidateTerminalDerived": False,
        "suppliedRequestOccurrences": 0, "suppliedArrivalOccurrences": 0, "suppliedResponseOccurrences": 0,
        "suppliedMessageOccurrences": 0, "distinctSignedResponseWiresChecked": 0,
        "remoteResourceOutcome": "UNKNOWN", "responseEgressVerified": False,
        "signatureScope": "SELECTED_PREFIX_SUPPLIED_REQUEST_HISTORIES_AND_ARRIVAL_RESPONSE_PAIRS_ONLY",
        "acceptanceScope": "SIGNED_CLIENT_EXCHANGES_PYTHON_V1_REFERENCE_ONLY",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in history_gate.FALSE_GATES})
    try:
        if not isinstance(arrivals, (list, tuple)) or len(arrivals) > 4:
            raise ValueError("zero to four supplied arrival histories required")
        total_bytes = 0
        for phase in arrivals:
            if not isinstance(phase, (list, tuple)) or len(phase) > 289:
                raise ValueError("bounded supplied phase arrival list required")
            for entry in phase:
                if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                    raise ValueError("arrival entry must contain request bytes and response list")
                request_raw, replies = entry
                if not isinstance(replies, (list, tuple)) or len(replies) != 1:
                    raise ValueError("every supplied arrival requires exactly one response occurrence")
                for raw in (request_raw, replies[0]):
                    if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
                        raise ValueError("bounded raw arrival request/response bytes required")
                    total_bytes += len(raw)
                    if total_bytes > MAX_EXCHANGE_BYTES:
                        raise ValueError("supplied arrival pairs exceed local tool byte cap")
        for name, digest in PINS.items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
                raise ValueError("unreviewed signed client exchanges dependency bytes: " + name)
        audited = history_gate.audit_signed_client_history_bytes(plan_raw, pairs, histories, bindings_raw,
            expected_negotiation_id, expected_initiator, expected_responder)
        result["historyAudit"] = audited
        if not audited["valid"]:
            raise ValueError("selected history rejected: " + "; ".join(audited["errors"]))
        if len(arrivals) != len(pairs):
            raise ValueError("exactly one arrival list per selected phase required")
        bindings = parse_strict(bindings_raw)
        keys = {canonicalize([b[n] for n in ("agentId", "role", "kid", "alg", "format")]):
            b["publicKeySpkiPem"] for b in bindings["bindings"]}
        ids, nonces = {}, {}
        for history in histories:
            for raw in history:
                message = parse_strict(raw)
                ids[message["messageId"]] = raw; nonces[message["signature"]["nonce"]] = raw
        unique_responses = set()
        for i, ((selected_raw, selected_response), history, phase) in enumerate(zip(pairs, histories, arrivals)):
            available = Counter(history)
            reference_body = None if selected_response is None else canonicalize(parse_strict(selected_response)["body"])
            selected_matches, checked_pairs = 0, []
            for request_raw, replies in phase:
                if available[request_raw] <= 0:
                    raise ValueError("arrival has no remaining exact supplied request occurrence")
                available[request_raw] -= 1
                response_raw = replies[0]
                request, response = parse_strict(request_raw), parse_strict(response_raw)
                qkey, skey = _key_id(request), _key_id(response)
                if qkey not in keys or skey not in keys:
                    raise ValueError("arrival pair lacks exact caller five-field public key binding")
                checked = pair_gate.audit_signed_http_pair_bytes(plan_raw, request_raw, response_raw,
                    "intents" if i < 2 else "commits", expected_negotiation_id, PHASES[i],
                    expected_initiator, expected_responder, request["signature"]["kid"], keys[qkey],
                    response["signature"]["kid"], keys[skey])
                if not checked["valid"]:
                    raise ValueError("arrival response pair rejected: " + "; ".join(checked["errors"]))
                body = canonicalize(response["body"])
                if reference_body is None:
                    reference_body = body
                elif body != reference_body:
                    raise ValueError("supplied response changes the phase's stable authoritative statement")
                for value, seen in ((response["messageId"], ids), (response["signature"]["nonce"], nonces)):
                    if value in seen and seen[value] != response_raw:
                        raise ValueError("response identity reused with different signed wire bytes or direction")
                    seen[value] = response_raw
                unique_responses.add(response_raw)
                is_selected = request_raw == selected_raw and response_raw == selected_response
                selected_matches += is_selected
                checked_pairs.append({"requestWireSha256": checked["requestWireSha256"],
                    "responseWireSha256": checked["responseWireSha256"], "messageAttempt": request["messageAttempt"],
                    "selectedPairWireMatch": is_selected})
            if selected_response is not None and selected_matches == 0:
                raise ValueError("completed selected pair absent from exact supplied arrival/response mapping")
            result["exchangeChecks"].append({"phaseId": PHASES[i], "suppliedRequestOccurrences": len(history),
                "suppliedArrivalOccurrences": len(phase), "suppliedResponseOccurrences": len(phase),
                "unmappedSuppliedRequestOccurrences": sum(available.values()),
                "selectedPairOccurrenceMatches": selected_matches, "pairWireChecks": checked_pairs})
            result["suppliedRequestOccurrences"] += len(history)
            result["suppliedArrivalOccurrences"] += len(phase)
            result["suppliedResponseOccurrences"] += len(phase)
        result.update(valid=True, suppliedArrivalResponseMappingVerified=True,
            suppliedArrivalPairSignaturesVerified=bool(unique_responses),
            suppliedResponseDecisionsConsistentWithinPhase=True, suppliedSelectedPairsLocated=True,
            localPrefixCandidateTerminal=audited["localPrefixCandidateTerminal"],
            localCandidateTerminalDerived=audited["localCandidateTerminalDerived"],
            suppliedMessageOccurrences=result["suppliedRequestOccurrences"]+result["suppliedResponseOccurrences"],
            distinctSignedResponseWiresChecked=len(unique_responses))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
        result["errors"].append(str(exc))
    return result
