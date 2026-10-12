"""D7 byte-derived identity block candidate. No old ledger/block projection."""
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
PINS = {
    "../rdinp-v3b0-d7-ledger-identity-candidate-v1/d7_ledger_identity_v1.py":
        "a9a5514448052e4accb60b377f4702461d63cc952f4a0e763d2605ac5c757629",
    "../rdinp-v3b0-d7-ledger-identity-candidate-v1/d7-timing-event-v1-candidate.schema.json":
        "24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff",
    "d7-identity-block-v1-candidate.schema.json":
        "bed0dc1ae8d279a55132336b6c2b97c2d3fca8112f0e85037b0ce9152f8ff32e",
    "semantic-profile-consumption-v1-candidate.schema.json":
        "1ce4ab7ecf324aa2be2e57231f1816fd8b55a36788a82f5e79e472087e66901d",
}
FALSE_FIELDS = tuple(["hostEvidenceQualified","faultStratumSemanticsVerified","sourceStratumExecutionVerified","blockIndependenceVerified","statisticalClaimQualified","approvalVerified","productionMigrationComplete","d11LatchPolicyQualified","executionAuthenticated","rawLedgerSnapshotAtomic","timestampSamplingPlacementVerified","lossAttributionVerified","manifestBoundToRawLedger"])


class MissingEndpointEvidence(ValueError):
    """An actual unmatched record set, never a caller-controlled error-text tag."""


def _pins():
    for path, expected in PINS.items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError("identity block dependency pin drift: " + path)


_pins()
sys.path.insert(0, str(ROOT.parent / "rdinp-v3b0-d7-ledger-identity-candidate-v1"))
import d7_ledger_identity_v1 as raw_gate
gate = raw_gate.gate


def _origin():
    if Path(raw_gate.__file__).resolve() != (ROOT.parent /
            "rdinp-v3b0-d7-ledger-identity-candidate-v1/d7_ledger_identity_v1.py").resolve():
        raise ValueError("unexpected raw identity auditor origin")


def _event_id(row):
    return str(row["recordIndex"]) + ":" + row["recordSha256"]


def _terminal(rows):
    terms = [r for r in rows if r["eventType"] == "OPERATION_TERMINAL"]
    if len(terms) != 1 or terms[0]["recordIndex"] != rows[-1]["recordIndex"]:
        raise ValueError("endpoint requires one terminal event and no later events")
    row = terms[0]
    return {"state": row["terminalState"], "semantic": row["terminalSemantic"],
            "eventId": _event_id(row), "eventMonoNs": row["eventMonoNs"]}


def _bucket(rows, key):
    out = defaultdict(list)
    for row in rows:
        out[key(row)].append(row)
    if any(len(group) != 1 for group in out.values()):
        raise ValueError("ambiguous duplicate endpoint payload identity")
    return {k: group[0] for k, group in out.items()}


def _paired(left, right, key):
    a, b = _bucket(left, key), _bucket(right, key)
    if set(a) != set(b):
        raise MissingEndpointEvidence("UNMATCHED_RECORDS_CAUSE_UNKNOWN: endpoint evidence incomplete")
    return {_event_id(a[k]): b[k] for k in a}


def _join(initiator, peer, family):
    request_sends, response_receives, request_receives, response_sends = [], [], [], []
    for rows, role in ((initiator, "INITIATOR"), (peer, "PEER")):
        for row in rows:
            event = row["eventType"]
            if event == "OPERATION_TERMINAL":
                continue
            if event == "RTO_EXPIRED":
                if role != "INITIATOR" or row["messageType"] != family["requestType"]:
                    raise ValueError("peer/other-message RTO is not supported by this operation reduction")
                continue
            if event == "DATAGRAM_SEND_FAILED":
                raise ValueError("local send failure lacks a supported successful-send reduction")
            request = row["messageType"] == family["requestType"]
            response = row["messageType"] == family["responseType"]
            send = event == "DATAGRAM_SEND_SUCCEEDED"
            receive = event == "DATAGRAM_RECEIVE_PROCESSED"
            if request:
                if row["responseToAttempt"] is not None or row["requestPayloadSha256"] != row["payloadSha256"]:
                    raise ValueError("request attempt/digest contract mismatch")
                if role == "INITIATOR" and send: request_sends.append(row)
                elif role == "PEER" and receive: request_receives.append(row)
                else: raise ValueError("request event direction mismatch")
            elif response:
                if type(row["responseToAttempt"]) is not int:
                    raise ValueError("response must reference a request attempt")
                if role == "PEER" and send: response_sends.append(row)
                elif role == "INITIATOR" and receive: response_receives.append(row)
                else: raise ValueError("response event direction mismatch")
            else:
                raise ValueError("event message family absent from pinned operation inventory")
    request_pair = _paired(request_sends, request_receives,
        lambda r: (r["messageAttempt"], r["payloadSha256"], r["payloadBytes"]))
    response_pair = _paired(response_receives, response_sends,
        lambda r: (r["messageAttempt"], r["responseToAttempt"], r["requestPayloadSha256"],
                   r["payloadSha256"], r["payloadBytes"]))
    sends = _bucket(request_sends, lambda r: r["messageAttempt"])
    for row in response_sends + response_receives:
        sent = sends.get(row["responseToAttempt"])
        if sent is None or row["requestPayloadSha256"] != sent["payloadSha256"]:
            raise ValueError("response not bound to a unique successful request attempt/digest")
    for received in response_receives:
        sent = sends[received["responseToAttempt"]]
        peer_request = request_pair[_event_id(sent)]
        peer_response = response_pair[_event_id(received)]
        if (peer_response["recordIndex"] <= peer_request["recordIndex"]
                or received["recordIndex"] <= sent["recordIndex"]):
            raise ValueError("response record order precedes matched local request")
    return sends, response_receives, request_pair, response_pair


def _reduce(initiator, peer, claim, family, profile):
    terminal, peer_terminal = _terminal(initiator), _terminal(peer)
    sends, receives, request_pair, response_pair = _join(initiator, peer, family)
    numbers = sorted(sends)
    maximum = profile["maxAttempts"]; rto = int(profile["rtoNs"])
    dcap = int(profile["maxRetryDispatchLagNs"]); rcap = int(profile["maxSuccessfulResponseLatencyNs"])
    if not numbers or numbers != list(range(1, len(numbers)+1)) or len(numbers) > maximum:
        raise ValueError("successful request attempts must be contiguous 1..A")
    rtos = _bucket([r for r in initiator if r["eventType"] == "RTO_EXPIRED"],
                   lambda r: r["messageAttempt"])
    for attempt, row in rtos.items():
        if attempt not in sends:
            raise ValueError("RTO references an unsent attempt")
        sent = sends[attempt]
        if (int(row["timeoutDeadlineMonoNs"]) != int(sent["sendtoReturnMonoNs"]) + rto
                or row["recordIndex"] <= sent["recordIndex"]):
            raise ValueError("RTO deadline/order differs from registered send+RTO")
    start = int(sends[1]["sendtoReturnMonoNs"]); deadline = start + maximum * rto
    violations = []; attempts = []; lags = []
    for attempt in numbers:
        row = sends[attempt]; returned = int(row["sendtoReturnMonoNs"])
        rto_id = None; lag = None
        if attempt > 1:
            prior = sends[attempt-1]; timeout = rtos.get(attempt-1)
            if (timeout is None or not prior["recordIndex"] < timeout["recordIndex"] < row["recordIndex"]
                    or int(row["sendtoCallStartMonoNs"]) < int(timeout["timeoutCallbackMonoNs"])
                    or returned <= int(prior["sendtoReturnMonoNs"])):
                raise ValueError("retry lacks uniquely ordered prior RTO/callback")
            lag = returned - int(timeout["timeoutDeadlineMonoNs"])
            if lag < 0:
                raise ValueError("retry return precedes the matched RTO deadline")
            lags.append(lag); rto_id = _event_id(timeout)
            if lag > dcap: violations.append("D_CAP")
        if returned >= deadline: violations.append("ATTEMPT_SEND_CUTOFF")
        attempts.append({"messageAttempt":attempt, "initiatorEventId":_event_id(row),
            "peerRequestEventId":_event_id(request_pair[_event_id(row)]),
            "sendtoReturnMonoNs":str(returned), "requestPayloadSha256":row["requestPayloadSha256"],
            "rtoEventId":rto_id, "retryDispatchLagNs":None if lag is None else str(lag)})
    if len(lags) < claim["minimumRetryTransitions"]: violations.append("MIN_RETRY_TRANSITIONS")
    accepted_rows = [r for r in receives if r["accepted"] is True]
    if len(accepted_rows) > 1:
        raise ValueError("more than one semantically accepted initiator response")
    accepted = None; latency = None
    if accepted_rows:
        row = accepted_rows[0]; sent = sends[row["responseToAttempt"]]
        if row["recordIndex"] <= max(r["recordIndex"] for r in sends.values()):
            raise ValueError("accepted response does not follow all successful sends")
        latency = int(row["semanticDecisionMonoNs"]) - int(sent["sendtoReturnMonoNs"])
        if latency < 0: raise ValueError("semantic decision precedes matched send")
        if latency > rcap: violations.append("RMAX_CAP")
        if int(row["semanticDecisionMonoNs"]) >= min(int(sent["sendtoReturnMonoNs"])+rto, deadline):
            violations.append("RESPONSE_SEMANTIC_CUTOFF")
        accepted = {"responseToAttempt":row["responseToAttempt"],
            "initiatorEventId":_event_id(row), "peerResponseEventId":_event_id(response_pair[_event_id(row)]),
            "receiveMonoNs":row["recvfromReturnMonoNs"], "semanticDecisionMonoNs":row["semanticDecisionMonoNs"],
            "requestPayloadSha256":row["requestPayloadSha256"], "responsePayloadSha256":row["payloadSha256"]}
    if terminal["state"] == "COMPLETED":
        if accepted is None: raise ValueError("COMPLETED initiator has no unique accepted response")
        if terminal["semantic"] not in claim["allowedTerminalSemantics"]:
            violations.append("TERMINAL_SEMANTIC")
    else:
        if accepted is not None: raise ValueError("FAILED initiator also contains accepted response")
        violations.append("TERMINAL_FAILED")
    if claim["claimMetric"] == "RETRY_DISPATCH_LAG" and not lags: violations.append("RETRY_NOT_OBSERVED")
    if claim["claimMetric"] == "SUCCESSFUL_RESPONSE_LATENCY" and latency is None:
        violations.append("LATENCY_NOT_OBSERVED")
    return {"operationStartMonoNs":str(start),"operationDeadlineMonoNs":str(deadline),
        "sendAttempts":attempts,"acceptedResponse":accepted,"terminal":terminal,"peerTerminal":peer_terminal,
        "metrics":{"attemptCount":len(numbers),"observedRetryDispatchLagNs":None if not lags else str(max(lags)),
                   "observedSuccessfulResponseLatencyNs":None if latency is None else str(latency)},
        "violations":sorted(set(violations)),
        "result":"SYNTHETIC_FAIL" if violations else "SYNTHETIC_PASS"}


def build_identity_block_bytes(schedule_raw, registry_raw, plan_raw, identity_raw,
        client_raw, server_raw, expected_registry_sha256, expected_plan_sha256,
        expected_client_sha256, expected_server_sha256, source_inputs_raw, preregistration_raw,
        logical_operation_id):
    """Directly consume the new full-identity raw bytes; no old DTO/hash projection."""
    result = dict({f:False for f in FALSE_FIELDS}, valid=False,errors=[],
        qualificationStatus=raw_gate.QUALIFICATION,missingEvidence=False)
    try:
        _pins(); _origin()
        ctx = gate._context(schedule_raw, registry_raw, plan_raw, expected_registry_sha256,
                           expected_plan_sha256, source_inputs_raw, preregistration_raw)
        audit = raw_gate.audit_identity_endpoint_ledgers_bytes(schedule_raw,registry_raw,plan_raw,
            identity_raw,client_raw,server_raw,expected_registry_sha256,expected_plan_sha256,
            expected_client_sha256,expected_server_sha256,ctx["sources"],preregistration_raw)
        if audit["valid"] is not True:
            raise ValueError("raw identity audit failed: " + "; ".join(audit["errors"]))
        gate._guard(audit)
        if any(audit.get(f) is not False for f in gate.FALSE_GATES + (
                "executionAuthenticated","rawLedgerSnapshotAtomic",
                "timestampSamplingPlacementVerified","endpointPayloadJoinVerified",
                "statisticalConclusionComputed")):
            raise ValueError("raw identity auditor missing/raised qualification gate")
        if (audit["errors"] != [] or audit["qualificationStatus"] != raw_gate.QUALIFICATION
                or audit["identityBindingKind"] != raw_gate.BINDING
                or audit["legacyProjectionUsed"] is not False
                or audit["plannedKey"] != gate._parse(identity_raw,"original selected identity")):
            raise ValueError("raw identity auditor output contract mismatch")
        key = audit["plannedKey"]; client = audit["clientRows"]; server = audit["serverRows"]
        if type(logical_operation_id) is not str or client[0]["logicalOperationId"] != logical_operation_id:
            raise ValueError("explicit logical operation ID differs from exact raw context")
        claim = ctx["claims"][key["claimId"]]
        profile_raw = gate.legacy.PROFILE_PATH.read_bytes()
        inventory_raw = gate.legacy.INVENTORY_PATH.read_bytes()
        profile_schema_raw = gate.legacy.PROFILE_SCHEMA_PATH.read_bytes()
        for path, raw in ((gate.legacy.PROFILE_PATH,profile_raw),
                          (gate.legacy.INVENTORY_PATH,inventory_raw),
                          (gate.legacy.PROFILE_SCHEMA_PATH,profile_schema_raw)):
            if gate.sha(raw) != gate.PINS["../" + path.name]:
                raise ValueError("captured timing source byte pin drift")
        profile = gate._parse(profile_raw,"profile")
        inventory = gate._parse(inventory_raw,"inventory")
        profile_schema = gate._parse(profile_schema_raw,"profile schema")
        # Old Schema's completionMonoNs constant conflicts with the pinned
        # semantic-decision Profile. Validate the explicit isolated consumption
        # contract; never pretend the old Schema validated this Profile.
        semantic_schema_raw = (ROOT /
            "semantic-profile-consumption-v1-candidate.schema.json").read_bytes()
        if gate.sha(semantic_schema_raw) != PINS["semantic-profile-consumption-v1-candidate.schema.json"]:
            raise ValueError("captured consumption schema byte pin drift")
        semantic_schema = gate._parse(semantic_schema_raw,"isolated semantic profile consumption schema")
        Draft202012Validator(semantic_schema).validate(profile)
        if (profile["maxAttempts"] != 9
                or any(claim[c] != profile[p] for c,p in (
                    ("rtoNs","rtoNs"),("maxRetryDispatchLagNs","maxRetryDispatchLagNs"),
                    ("maxSuccessfulResponseLatencyNs","maxSuccessfulResponseLatencyNs")))
                or int(claim["strictA9MarginNs"]) != int(profile["rtoNs"]) -
                    8*int(profile["maxRetryDispatchLagNs"])-int(profile["maxSuccessfulResponseLatencyNs"])
                or int(claim["strictA9MarginNs"]) <= 0):
            raise ValueError("registered synthetic timing caps/margin differ from pinned profile")
        families = [f for f in inventory["operationFamilies"] if f["operationClassId"] == key["operationClassId"]]
        if len(families) != 1: raise ValueError("operation class not uniquely in pinned inventory")
        family = families[0]
        initiator_role = "CLIENT" if family["initiator"] == "client_to_server" else "SERVER"
        if claim["initiator"] != initiator_role:
            raise ValueError("registered initiator differs from pinned inventory direction")
        if client[0]["localClockDomainId"] == server[0]["localClockDomainId"]:
            raise ValueError("distinct endpoint local clock-domain labels required")
        initiator, peer = (client,server) if initiator_role == "CLIENT" else (server,client)
        reduced = _reduce(initiator,peer,claim,family,profile)
        bindings = dict(audit["sourceBindings"],
            clientLedgerSha256=gate.sha(client_raw),serverLedgerSha256=gate.sha(server_raw),
            timingProfileSha256=gate.sha(profile_raw),
            timingProfileSourceSchemaSha256=gate.sha(profile_schema_raw),
            profileConsumptionSchemaSha256=gate.sha(semantic_schema_raw),
            operationInventorySha256=gate.sha(inventory_raw),
            preregistrationSha256=gate.sha(preregistration_raw))
        block = dict({f:False for f in FALSE_FIELDS},**reduced,
            recordVersion="RDINP-D7-IDENTITY-BLOCK-V1-CANDIDATE",
            qualificationStatus=raw_gate.QUALIFICATION,identityBindingKind=raw_gate.BINDING,
            rawLedgerBindingMode="EXPLICIT_CALLER_DIGESTS_NOT_MANIFEST_ATTESTATION",
            plannedKey=key,sourceBindings=bindings,
            operationContext={"studyRunId":client[0]["studyRunId"],"attemptOrdinal":client[0]["attemptOrdinal"],
                "logicalOperationId":logical_operation_id,"initiator":initiator_role,
                "clientClockDomainId":client[0]["localClockDomainId"],
                "serverClockDomainId":server[0]["localClockDomainId"]},
            sourceEventIds={"CLIENT":audit["clientAudit"]["eventIds"],"SERVER":audit["serverAudit"]["eventIds"]})
        schema = gate._parse((ROOT/"d7-identity-block-v1-candidate.schema.json").read_bytes(),"block schema")
        Draft202012Validator(schema).validate(block)
        result.update(valid=True,block=block,blockRaw=gate.encode(block),blockSha256=gate.sha(gate.encode(block)),
            fullIdentityAndRawEventBindingsCompared=True,endpointPayloadRecordsPaired=True,
            localTimingRecomputed=True,legacyProjectionUsed=False,
            oldProfileSchemaCompatible=False,profileConsumptionSchemaValidated=True)
    except Exception as exc:
        result["errors"] = [type(exc).__name__ + ": " + str(exc)]
        result["missingEvidence"] = isinstance(exc, MissingEndpointEvidence)
    return result
