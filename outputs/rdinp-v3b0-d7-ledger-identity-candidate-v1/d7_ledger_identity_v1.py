"""Byte-only D7 raw-ledger declaration binding candidate; no endpoint execution."""
import hashlib
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
PINS = {
    "../rdinp-v3b0-d7-executor-candidate-v1/d7_executor_v1.py":
        "dfcf224d58d5070190809882473471a474e4a304a57157a10e773818f4f664d2",
    "../rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json":
        "84eb367f3fb2bb6c0f16bb8d481de28a8e5d7367d87517c4470110f57dd5a429",
    "d7-timing-event-v1-candidate.schema.json":
        "24a2485d2382fd917faa6af068d29a5f741e36a90b661d49a55f3911679909ff",
}
VERSION = "RDINP-D7-TIMING-EVENT-V1-CANDIDATE"
CANONICALIZATION = "RDINP-D7-CJSON-1"
QUALIFICATION = "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"
BINDING = "REGISTERED_DECLARATION_NOT_ATTESTATION"


def _pins():
    for path, expected in PINS.items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError("raw-ledger candidate dependency pin drift: " + path)


_pins()
sys.path.insert(0, str(ROOT.parent / "rdinp-v3b0-d7-executor-candidate-v1"))
import d7_executor_v1 as gate

if Path(gate.__file__).resolve() != (ROOT.parent /
        "rdinp-v3b0-d7-executor-candidate-v1/d7_executor_v1.py").resolve():
    raise ValueError("unexpected executor candidate module origin")

IDENTITY = gate.IDENTITY
SHARED_CONTEXT = ("studyRunId", "attemptOrdinal", "logicalOperationId", "initiator")
NS_FIELDS = ("eventMonoNs", "sendtoCallStartMonoNs", "sendtoReturnMonoNs",
             "timeoutDeadlineMonoNs", "timeoutCallbackMonoNs",
             "recvfromReturnMonoNs", "semanticDecisionMonoNs")


def _base():
    return dict({f: False for f in gate.FALSE_GATES},
        valid=False, errors=[], qualificationStatus=QUALIFICATION,
        identityBindingKind=BINDING, executionAuthenticated=False,
        rawLedgerSnapshotAtomic=False, timestampSamplingPlacementVerified=False,
        endpointPayloadJoinVerified=False, statisticalConclusionComputed=False)


def _times(row):
    ns = {f: int(row[f]) for f in NS_FIELDS if row[f] is not None}
    now = ns["eventMonoNs"]
    kind = row["eventType"]
    if kind == "DATAGRAM_SEND_SUCCEEDED":
        if ns["sendtoCallStartMonoNs"] > ns["sendtoReturnMonoNs"] or now != ns["sendtoReturnMonoNs"]:
            raise ValueError("successful send local timestamp order mismatch")
    elif kind == "DATAGRAM_SEND_FAILED":
        if ns["sendtoCallStartMonoNs"] > now:
            raise ValueError("failed send precedes call start")
    elif kind == "DATAGRAM_RECEIVE_PROCESSED":
        if not ns["recvfromReturnMonoNs"] <= ns["semanticDecisionMonoNs"] <= now:
            raise ValueError("receive/semantic/event local order mismatch")
    elif kind == "RTO_EXPIRED":
        if ns["timeoutDeadlineMonoNs"] > ns["timeoutCallbackMonoNs"] or now != ns["timeoutCallbackMonoNs"]:
            raise ValueError("RTO local timestamp order mismatch")
    return now


def _ledger(raw, expected_sha, endpoint, key, source, validator):
    if type(raw) is not bytes or not 0 < len(raw) <= gate.MAX_BYTES:
        raise ValueError("bounded exact raw ledger bytes required")
    if (raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n")):
        raise ValueError("raw ledger must be UTF-8 canonical JSONL, LF terminated, no BOM/CR")
    if gate.sha(raw) != expected_sha:
        raise ValueError("external exact ledger byte digest mismatch")
    lines = raw[:-1].split(b"\n")
    if not 0 < len(lines) <= gate.MAX_ROWS or any(not line for line in lines):
        raise ValueError("bounded nonempty raw ledger lines required")
    rows = []
    previous = "0" * 64
    local_time = None
    context = None
    for index, line in enumerate(lines):
        row = gate._parse(line, "D7 ledger row")
        validator.validate(row)
        if gate.encode(row) != line:
            raise ValueError("D7 ledger row bytes are not canonical")
        if row["recordIndex"] != index or row["previousRecordSha256"] != previous:
            raise ValueError("D7 ledger chain/index mismatch")
        preimage = dict(row); del preimage["recordSha256"]
        if gate.sha(gate.encode(preimage)) != row["recordSha256"]:
            raise ValueError("D7 ledger row hash mismatch")
        if any(row[f] != key[f] for f in IDENTITY):
            raise ValueError("raw ledger seven-field declaration differs from selected plan key")
        if any(row[f] != value for f, value in source.items()):
            raise ValueError("raw ledger claim or source-byte pin mismatch")
        if row["endpointRole"] != endpoint:
            raise ValueError("raw ledger endpoint role mismatch")
        this_context = tuple(row[f] for f in SHARED_CONTEXT)
        local_context = this_context + (row["localClockDomainId"],)
        if context is None:
            context = local_context
        elif context != local_context:
            raise ValueError("raw ledger run/operation/endpoint clock context changed")
        now = _times(row)
        if local_time is not None and now < local_time:
            raise ValueError("endpoint local event timestamp decreases")
        local_time = now
        previous = row["recordSha256"]
        rows.append(row)
    return rows, {"ledgerSha256": gate.sha(raw), "recordCount": len(rows),
        "eventChainHead": previous,
        "eventIds": [str(r["recordIndex"]) + ":" + r["recordSha256"] for r in rows],
        "canonicalBytesVerified": True, "ledgerHashChainVerified": True,
        "fullPlannedIdentityCompared": True, "localTimestampOrderCompared": True,
        "identityBindingKind": BINDING}


def audit_identity_endpoint_ledgers_bytes(schedule_raw, registry_raw, plan_raw, identity_raw,
        client_raw, server_raw, expected_registry_sha256, expected_plan_sha256,
        expected_client_sha256, expected_server_sha256, source_inputs_raw, preregistration_raw):
    """Require full identity in original candidate bytes; no old-ledger fallback/projection."""
    result = _base()
    try:
        _pins()
        if Path(gate.__file__).resolve() != (ROOT.parent /
                "rdinp-v3b0-d7-executor-candidate-v1/d7_executor_v1.py").resolve():
            raise ValueError("unexpected executor candidate module origin")
        for digest in (expected_registry_sha256, expected_plan_sha256,
                       expected_client_sha256, expected_server_sha256):
            if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("four explicit canonical external digests required")
        ctx = gate._context(schedule_raw, registry_raw, plan_raw, expected_registry_sha256,
                            expected_plan_sha256, source_inputs_raw, preregistration_raw)
        key = gate._parse(identity_raw, "selected seven-field identity")
        row_schema = gate._schema()
        Draft202012Validator({"$defs": row_schema["$defs"],
            "$ref": "#/$defs/identity"}).validate(key)
        if gate._identity(key) not in ctx["keys"]:
            raise ValueError("selected full identity not in complete plan")
        schema = gate._parse((ROOT / "d7-timing-event-v1-candidate.schema.json").read_bytes(),
                             "D7 raw ledger schema")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        source = {"sourceScheduleSha256": ctx["scheduleSha"],
                  "sourceRegistrySha256": ctx["registrySha"],
                  "sourcePlanSha256": ctx["planSha"],
                  "claimInputSha256": gate.sha(gate.encode(ctx["claims"][key["claimId"]]))}
        client, client_audit = _ledger(client_raw, expected_client_sha256, "CLIENT", key, source, validator)
        server, server_audit = _ledger(server_raw, expected_server_sha256, "SERVER", key, source, validator)
        if any(client[0][f] != server[0][f] for f in SHARED_CONTEXT):
            raise ValueError("cross-endpoint run/attempt/operation/initiator declaration mismatch")
        if client[0]["initiator"] != ctx["claims"][key["claimId"]]["initiator"]:
            raise ValueError("raw ledger initiator differs from registered claim")
        result.update(valid=True, plannedKey=key, sourceBindings=source,
            clientAudit=client_audit, serverAudit=server_audit,
            clientRows=client, serverRows=server, identityChainAudit=ctx["audit"],
            rawRowsContainFullPlannedIdentity=True, hashChainCoversIdentityFields=True,
            crossEndpointDeclaredContextMatched=True, legacyProjectionUsed=False)
    except Exception as exc:
        result["errors"] = [type(exc).__name__ + ": " + str(exc)]
    return result
