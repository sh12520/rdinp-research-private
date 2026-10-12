"""Join untrusted supplied request histories to a signed selected phase prefix.

No packet capture, send/timer event, response-arrival history or resource effect
is authenticated here. A locally derived candidate is exposed only if the join
passes; nested prefixAudit remains a diagnostic of its narrower selected scope.
"""
import hashlib

import signed_client_prefix_v1 as prefix_gate
import signed_http_request_v3 as ingress
from jcs_integer_profile import canonicalize
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import MAX_MESSAGE_BYTES

ROOT = prefix_gate.ROOT
PINS = dict(prefix_gate.PINS, **{
    "signed_client_prefix_v1.py": "5e3e9cc3032bc8983f7a321090dfff0f923d6c263c8f97ec4459da4f1addd236",
})
MAX_HISTORY_BYTES = 16 * 1024 * 1024
FALSE_GATES = ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
    "noncePersistenceVerified", "captureProvenanceVerified", "requestAttemptHistoryVerified",
    "actualRequestEgressVerified", "responseArrivalVerified", "actualHttpRouteVerified",
    "planSourceAuthenticated", "timingContractDigestVerified", "compositionProfileQualified",
    "operationPrerequisitesVerified", "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
    "futureLossBoundQualified", "knownTerminalVerified", "recoveryWindowVerified",
    "safeToApplyResourceEffect", "publicationEligible", "hostEvidenceQualified", "fullProtocolQualified")


def _key_id(message):
    return canonicalize([message["sender"]["agentId"], message["sender"]["role"],
        *[message["signature"][n] for n in ("kid", "alg", "format")]])


def audit_signed_client_history_bytes(plan_raw, pairs, histories, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder):
    """Seven inputs: raw plan, selected pairs, per-phase raw requests, roster, IDs.

    Occurrences (including byte-identical repeats) consume the supplied phase
    budget. Distinct attempts are contiguous, monotonic and individually signed.
    An outstanding selected request must be the final occurrence in its history.
    These are local input invariants, never claims about complete actual egress.
    """
    result = {"valid": False, "errors": [], "prefixAudit": None, "historyChecks": [],
        "suppliedHistoryBindingVerified": False, "suppliedHistoryRequestsSignatureVerified": False,
        "suppliedHistoryMessageIdsAndNoncesUnique": False, "localPrefixCandidateTerminal": None,
        "localCandidateTerminalDerived": False, "suppliedRequestOccurrences": 0,
        "distinctSignedRequestsChecked": 0, "remoteResourceOutcome": "UNKNOWN",
        "signatureScope": "SELECTED_PREFIX_AND_SUPPLIED_REQUEST_HISTORY_ONLY",
        "acceptanceScope": "SIGNED_CLIENT_HISTORY_PYTHON_V1_REFERENCE_ONLY",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in FALSE_GATES})
    try:
        if not isinstance(histories, (list, tuple)) or len(histories) > 4:
            raise ValueError("zero to four supplied phase histories required")
        total_bytes = 0
        for history in histories:
            if not isinstance(history, (list, tuple)) or not 1 <= len(history) <= 289:
                raise ValueError("nonempty bounded supplied request sequence required")
            for raw in history:
                if type(raw) is not bytes or len(raw) > MAX_MESSAGE_BYTES:
                    raise ValueError("bounded raw history request bytes required")
                total_bytes += len(raw)
                if total_bytes > MAX_HISTORY_BYTES:
                    raise ValueError("supplied histories exceed local tool byte cap")
        for name, digest in PINS.items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
                raise ValueError("unreviewed signed client history dependency bytes: " + name)
        audited = prefix_gate.audit_signed_client_prefix_bytes(plan_raw, pairs, bindings_raw,
            expected_negotiation_id, expected_initiator, expected_responder)
        result["prefixAudit"] = audited
        if not audited["valid"]:
            raise ValueError("selected prefix rejected: " + "; ".join(audited["errors"]))
        if len(histories) != len(pairs):
            raise ValueError("exactly one supplied history per selected phase required")
        plan = parse_strict(plan_raw)
        bindings = parse_strict(bindings_raw)
        keys = {canonicalize([b[n] for n in ("agentId", "role", "kid", "alg", "format")]):
            b["publicKeySpkiPem"] for b in bindings["bindings"]}
        ids, nonces = set(), set()
        for i, ((selected_raw, response_raw), history) in enumerate(zip(pairs, histories)):
            policy = plan["phases"][i]
            if len(history) > policy["maxAttempts"]:
                raise ValueError("supplied raw occurrences exceed exact phase attempt budget")
            if selected_raw not in history:
                raise ValueError("supplied history omits exact selected request wire bytes")
            if response_raw is None and history[-1] != selected_raw:
                raise ValueError("outstanding selected request is not final supplied occurrence")
            selected = parse_strict(selected_raw)
            stable = canonicalize({n: selected[n] for n in prefix_gate.STABLE})
            attempts, signatures, previous = {}, set(), 0
            for raw in history:
                request = parse_strict(raw)
                key_id = _key_id(request)
                if key_id not in keys:
                    raise ValueError("history request has no exact caller five-field key binding")
                checked = ingress.audit_signed_http_request_bytes(plan_raw, raw, "intents" if i < 2 else "commits",
                    expected_negotiation_id, prefix_gate.PHASES[i], expected_initiator, expected_responder,
                    request["signature"]["kid"], keys[key_id])
                if not checked["valid"]:
                    raise ValueError("history request rejected: " + "; ".join(checked["errors"]))
                if canonicalize({n: request[n] for n in prefix_gate.STABLE}) != stable:
                    raise ValueError("history request changes selected stable logical operation")
                attempt = request["messageAttempt"]
                if attempt < previous:
                    raise ValueError("supplied attempt occurrence order regressed")
                previous = attempt
                if attempt in attempts:
                    if raw != attempts[attempt]:
                        raise ValueError("one supplied attempt changed raw signed wire bytes")
                    continue
                if attempt != len(attempts) + 1:
                    raise ValueError("supplied distinct attempts must start at one without gaps")
                if request["messageId"] in ids or request["signature"]["nonce"] in nonces:
                    raise ValueError("distinct supplied request reuses messageId or nonce")
                if request["signature"]["value"] in signatures:
                    raise ValueError("new attempt reuses signature value")
                ids.add(request["messageId"]); nonces.add(request["signature"]["nonce"])
                signatures.add(request["signature"]["value"]); attempts[attempt] = raw
            if response_raw is not None:
                response = parse_strict(response_raw)
                if response["messageId"] in ids or response["signature"]["nonce"] in nonces:
                    raise ValueError("selected response reuses a supplied request/response identity")
                ids.add(response["messageId"]); nonces.add(response["signature"]["nonce"])
            result["historyChecks"].append({"phaseId": prefix_gate.PHASES[i], "suppliedRawOccurrences": len(history),
                "distinctAttempts": len(attempts), "byteIdenticalRepeatOccurrences": len(history)-len(attempts),
                "selectedAttempt": selected["messageAttempt"], "selectedRequestWireSha256": hashlib.sha256(selected_raw).hexdigest(),
                "attemptWireSha256": {str(n): hashlib.sha256(raw).hexdigest() for n, raw in attempts.items()},
                "suppliedOccurrenceWireSha256": [hashlib.sha256(raw).hexdigest() for raw in history]})
            result["suppliedRequestOccurrences"] += len(history)
            result["distinctSignedRequestsChecked"] += len(attempts)
        result.update(valid=True, suppliedHistoryBindingVerified=True,
            suppliedHistoryRequestsSignatureVerified=bool(histories), suppliedHistoryMessageIdsAndNoncesUnique=True,
            localPrefixCandidateTerminal=audited["candidateTerminal"],
            localCandidateTerminalDerived=audited["localCandidateTerminalDerived"])
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
        result["errors"].append(str(exc))
    return result
