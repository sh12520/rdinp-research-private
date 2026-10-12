"""Pure signed selected-message prefix fold; no clock, network, send or effects."""
import hashlib

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

import signed_http_pair_v1 as pair_gate
import signed_http_request_v3 as ingress
from jcs_integer_profile import canonicalize
from negotiation_phase_plan import validate_plan
from security.verify_jws_es256 import parse_strict
from security.verify_jws_es256_v2 import _check_depth, MAX_MESSAGE_BYTES

ROOT = pair_gate.ROOT
PINS = dict(pair_gate.PINS, **{
    "signed_http_pair_v1.py": "5032acc2d8d5a48ace7746afb21e3270917ffdc36a8f9966bdeb1e0292310f00",
    "local-message-key-bindings-v1.schema.json": "f08d025a86f897e755c37169c1f9683116de2f090e1426bec94c231e2e56475a",
})
PHASES = ("INTENT_INITIAL", "INTENT_REPLAY", "COMMIT_INITIAL", "COMMIT_REPLAY")
STABLE = ("protocol", "version", "messageType", "negotiationId", "intentId", "requestId",
          "operationId", "compositionProfileDigest", "phasePlanSha256", "sender", "recipient", "body")
GLOBAL = ("negotiationId", "intentId", "compositionProfileDigest", "phasePlanSha256", "sender", "recipient")


def _key_id(item):
    return canonicalize([item[name] for name in ("agentId", "role", "kid", "alg", "format")])


def audit_signed_client_prefix_bytes(plan_raw, pairs, bindings_raw,
        expected_negotiation_id, expected_initiator, expected_responder):
    """Zero to four ordered (request bytes, response bytes or last None) entries.

    Routes are model expectations, not independently captured HTTP paths. Public
    key roster may include unused keys for future phases; never authenticates it.
    """
    result = {"valid": False, "errors": [], "state": "AWAIT_INTENT_INITIAL_DECISION",
        "candidateTerminal": None, "expectedNextPhase": PHASES[0], "pairedPhases": 0,
        "pendingRequests": 0, "transitionLog": [], "selectedMessageChecks": [],
        "callerBindingsValidated": False, "suppliedMessageIdsAndNoncesUnique": False,
        "signedSelectedMessagesVerified": False, "localIntentReplayConfirmed": False,
        "localCommitReplayConfirmed": False, "commitBoundToConfirmedOffer": False,
        "localCandidateTerminalDerived": False, "remoteResourceOutcome": "UNKNOWN",
        "signatureScope": "SUPPLIED_SELECTED_PREFIX_MESSAGES_ONLY",
        "acceptanceScope": "SIGNED_CLIENT_PREFIX_PYTHON_V1_REFERENCE_ONLY",
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    for name in ("trustRootQualified", "senderKeyOwnershipAuthenticated", "keyValidityAndRevocationVerified",
        "noncePersistenceVerified", "captureProvenanceVerified", "requestAttemptHistoryVerified",
        "actualRequestEgressVerified", "responseArrivalVerified", "actualHttpRouteVerified",
        "planSourceAuthenticated", "timingContractDigestVerified", "compositionProfileQualified",
        "operationPrerequisitesVerified", "resourceEffectsIndependentlyVerified", "deadlineIndependentlyVerified",
        "futureLossBoundQualified", "knownTerminalVerified", "recoveryWindowVerified",
        "safeToApplyResourceEffect", "publicationEligible", "hostEvidenceQualified", "fullProtocolQualified"):
        result[name] = False
    try:
        if type(plan_raw) is not bytes or len(plan_raw) > MAX_MESSAGE_BYTES or type(bindings_raw) is not bytes or len(bindings_raw) > 128 * 1024:
            raise ValueError("bounded plan and canonical caller-binding bytes required")
        if not isinstance(pairs, (list, tuple)) or len(pairs) > 4:
            raise ValueError("zero to four selected phase entries required")
        for i, item in enumerate(pairs):
            if not isinstance(item, (list, tuple)) or len(item) != 2 or type(item[0]) is not bytes or len(item[0]) > MAX_MESSAGE_BYTES:
                raise ValueError("selected entry needs bounded request bytes and one response")
            if item[1] is None:
                if i != len(pairs)-1:
                    raise ValueError("only last selected request may lack a response")
            elif type(item[1]) is not bytes or len(item[1]) > MAX_MESSAGE_BYTES:
                raise ValueError("selected response must be bounded bytes or last None")
        for identity in (expected_negotiation_id, expected_initiator, expected_responder):
            if type(identity) is not str or not 1 <= len(identity) <= 128:
                raise ValueError("bounded caller identity strings required")
            canonicalize(identity)
        if expected_initiator == expected_responder:
            raise ValueError("distinct caller participants required")
        schemas = {}
        for name, digest in PINS.items():
            checked = (ROOT/name).read_bytes()
            if hashlib.sha256(checked).hexdigest() != digest:
                raise ValueError("unreviewed signed client prefix dependency bytes: " + name)
            if name.endswith(".schema.json"):
                schemas[name] = parse_strict(checked)
        plan, bindings = parse_strict(plan_raw), parse_strict(bindings_raw)
        for item in (plan, bindings):
            _check_depth(item); canonicalize(item)
        for name, item in (("negotiation-phase-plan.schema.json",plan), ("local-message-key-bindings-v1.schema.json",bindings)):
            Draft202012Validator(schemas[name],format_checker=FormatChecker()).validate(item)
        if canonicalize(bindings) != bindings_raw:
            raise ValueError("caller key roster must be canonical integer-profile JCS bytes")
        plan_errors = validate_plan(plan)
        if plan_errors:
            raise ValueError("plan rejected: " + "; ".join(plan_errors))
        keys = {}
        for binding in bindings["bindings"]:
            key_id = _key_id(binding)
            if key_id in keys:
                raise ValueError("duplicate caller five-field key identity")
            pem = binding["publicKeySpkiPem"]
            if not pem.lstrip().startswith("-----BEGIN PUBLIC KEY-----"):
                raise ValueError("caller public SPKI PEM required")
            key = serialization.load_pem_public_key(pem.encode("ascii"))
            if not isinstance(key,ec.EllipticCurvePublicKey) or not isinstance(key.curve,ec.SECP256R1):
                raise ValueError("caller ES256 P-256 public key required")
            keys[key_id] = pem
        result.update(callerBindingsValidated=True, planWireSha256=hashlib.sha256(plan_raw).hexdigest(),
            bindingsWireSha256=hashlib.sha256(bindings_raw).hexdigest())
        def lookup(message):
            item = dict(message["sender"], **{name:message["signature"][name] for name in ("kid","alg","format")})
            key_id = _key_id(item)
            if key_id not in keys:
                raise ValueError("selected message has no exact caller five-field key binding")
            return keys[key_id]
        messages, ids, nonces = [], set(), set()
        for i, (request_raw, response_raw) in enumerate(pairs):
            if result["candidateTerminal"] is not None:
                raise ValueError("selected entry after local candidate stop")
            request = parse_strict(request_raw)
            family = "intents" if i < 2 else "commits"
            qkey = lookup(request)
            if response_raw is None:
                checked = ingress.audit_signed_http_request_bytes(plan_raw,request_raw,family,
                    expected_negotiation_id,PHASES[i],expected_initiator,expected_responder,request["signature"]["kid"],qkey)
                response = None
            else:
                response = parse_strict(response_raw)
                checked = pair_gate.audit_signed_http_pair_bytes(plan_raw,request_raw,response_raw,family,
                    expected_negotiation_id,PHASES[i],expected_initiator,expected_responder,
                    request["signature"]["kid"],qkey,response["signature"]["kid"],lookup(response))
            if not checked["valid"]:
                raise ValueError("selected phase rejected: " + "; ".join(checked["errors"]))
            if messages and any(request[name] != messages[0][0][name] for name in GLOBAL):
                raise ValueError("cross-phase negotiation/intent/profile/participants changed")
            if i in (1,3) and canonicalize({name:request[name] for name in STABLE}) != canonicalize({name:messages[i-1][0][name] for name in STABLE}):
                raise ValueError("replay request changed stable logical operation")
            if i == 2:
                first, offer = messages[0]
                if request["requestId"] == first["requestId"] or request["operationId"] == first["operationId"]:
                    raise ValueError("COMMIT reuses INTENT operation/request identity")
                if any(request["body"][name] != offer["body"][name] for name in ("reservationId","resourceEpoch","fencingToken","decisionDigest")):
                    raise ValueError("COMMIT is not bound to replay-confirmed OFFER")
            for message in ([request] if response is None else [request,response]):
                if message["messageId"] in ids or message["signature"]["nonce"] in nonces:
                    raise ValueError("cross-phase selected messageId/nonce reused")
            for message in ([request] if response is None else [request,response]):
                ids.add(message["messageId"]);nonces.add(message["signature"]["nonce"])
            if i >= 2: result["commitBoundToConfirmedOffer"] = True
            summary = {"phaseId":PHASES[i],"requestWireSha256":checked["requestWireSha256"],
                "responseWireSha256":None if response is None else checked["responseWireSha256"]}
            result["selectedMessageChecks"].append(summary)
            if response is None:
                result.update(pendingRequests=1,state="AWAIT_"+PHASES[i]+("_DECISION" if i<2 else "_RECEIPT"),expectedNextPhase=PHASES[i])
                result["transitionLog"].append({"phaseId":PHASES[i],"state":result["state"],"candidateTerminal":None})
                break
            messages.append((request,response));result["pairedPhases"] += 1
            if i == 0: result["state"] = "AWAIT_INTENT_REPLAY_DECISION"
            elif i == 1:
                if messages[0][1]["body"] != response["body"]:
                    result.update(state="LOCAL_RECOVERY_REQUIRED",candidateTerminal="RECOVERY_REQUIRED")
                else:
                    result["localIntentReplayConfirmed"] = True
                    if response["body"]["status"] == "RESOURCE_REJECTED":
                        result.update(state="LOCAL_CANDIDATE_REJECTED",candidateTerminal="RESOURCE_REJECTED",localCandidateTerminalDerived=True)
                    else: result["state"] = "AWAIT_COMMIT_INITIAL_RECEIPT"
            elif i == 2:
                if response["body"]["status"] == "COMMIT_NOT_APPLIED":
                    result.update(state="LOCAL_RECOVERY_REQUIRED",candidateTerminal="RECOVERY_REQUIRED")
                else: result["state"] = "AWAIT_COMMIT_REPLAY_RECEIPT"
            else:
                if response["body"]["status"] != "RESOURCE_COMMITTED" or messages[2][1]["body"] != response["body"]:
                    result.update(state="LOCAL_RECOVERY_REQUIRED",candidateTerminal="RECOVERY_REQUIRED")
                else: result.update(state="LOCAL_CANDIDATE_COMMITTED",candidateTerminal="RESOURCE_COMMITTED",
                    localCommitReplayConfirmed=True,localCandidateTerminalDerived=True)
            result["expectedNextPhase"] = None if result["candidateTerminal"] is not None else PHASES[i+1]
            result["transitionLog"].append({"phaseId":PHASES[i],"state":result["state"],"candidateTerminal":result["candidateTerminal"]})
        result.update(valid=True,suppliedMessageIdsAndNoncesUnique=True,signedSelectedMessagesVerified=bool(pairs))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OSError,UnicodeError,RecursionError,UnsupportedAlgorithm,ValidationError) as exc:
        result["errors"].append(str(exc))
    return result
