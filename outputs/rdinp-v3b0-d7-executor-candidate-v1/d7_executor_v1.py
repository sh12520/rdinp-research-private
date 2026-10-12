"""Isolated D7 executor pass-through candidate; no production contract migration.

The old raw-ledger builder receives the full registered claim, without stripping
stratum/fault fields. Its exact claim digest is rebound to a seven-field envelope.
Stratum/fault remain declared context, not observations in the old raw ledger.
"""
import base64
import copy
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
PINS = {
    "../rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json": "19207ac3ebc720d972d96b7df6a8565844263336965c363960a500d627c9746d",
    "../verify_rdinp_v3b0_timing_evidence_manifest.py": "82726e048a43dca129f02cc6b81a01d611c9c8ad5997b8e86e2af25066fdcc13",
    "../rdinp-v3b0-operation-timing-ledger-event-candidate.schema.json": "84eb367f3fb2bb6c0f16bb8d481de28a8e5d7367d87517c4470110f57dd5a429",
    "../rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json": "e33db0b4a39909300ac5e7fe64053bd19285029b69959585fe8f532e6f675af2",
    "../rdinp-v3b0-operation-timing-block-evidence.schema.json": "2912d267dc81fd23931901fa2ce56e9f9bf46e5d575e47c1bd4961e11776d787",
    "../rdinp-v3b0-d7-registry-v3-candidate/registered-claim-registry-v3-candidate.schema.json": "2818d3e17d5b37eddb163a6574ad6387c6a6cafe95bbb13f273f9896a41857c6",
    "../rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json": "c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a",
    "../join_rdinp_v3b0_endpoint_operation_ledgers.py": "59e6e64e3b563e6b943bd190c9a8b83ebb4132e19a18399737db1344b9697ae2",
    "../rdinp-v3b0-d7-registry-v3-candidate/fault-identity-plan-v3-candidate.schema.json": "c1da480d7c5f34b4201ebc1066b68989734e9f0b859216b7111ab852fe9d0597",
    "d7-execution-row-v1-candidate.schema.json": "05daf6ea65ccd367c95440c8022b314291458f7c06e9a6fee344e3f5808e417e",
    "../rdinp-v3b0-timing-evidence-manifest.schema.json": "8344dee4529f2cac92638b48e7f72637140a574bd795a3ecfa4c9a692120ba9e",
    "../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md": "1d5700354dcd5090fd12ac94fda93492589f87815a35be87946320b7ec00af89",
    "../verify_rdinp_v3b0_timing_event_ledger.py": "7bc3e84ab520e0aebb00ad8dd3158ea247b90dffd312facb9180e3580ed28f29",
    "../rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json": "f7e3dbe618323a94b1672d6ea61f24118268b51311c492e852ee04aa8f72beef",
    "../rdinp-v3b0-d7-registry-v3-candidate/fault-identity-evaluation-v3-candidate.schema.json": "c5ac06fb92250514b7df0972a84ee5ced1bc30c286cc545aefdbaa0e55762002",
    "../verify_rdinp_v3b0_operation_timing_block.py": "11caee4dd2f0f87dbe20d8bc91bae811c6b13f0c84e6bbfcfe3d44660280137f",
    "../build_rdinp_v3b0_operation_timing_block.py": "9325aed708abbbedea1b997573bf727f5f095b8b27fc6709ca7cb9a46414c4c3",
    "../aggregate_rdinp_v3b0_block_plan.py": "b33f7b643cf1d6a1d8b632eeea1e9d37531110ec3cd2112ff8cfcf6fae23710e",
    "../rdinp-v3b0-d7-registry-v3-candidate/d7_identity_chain_v3.py": "a8ebb71d1540a9cf1f12ea9efec31a047beea653ca6e0fb0833bf7ea320fb2cd",
    "../reduce_rdinp_v3b0_operation_timing_ledger.py": "b75c854a9c33dce3e5e64aa07d7c40987f7a8c775fc5086600e72dc3ec72d0ea"
}
FALSE_GATES = tuple(["hostEvidenceQualified","faultStratumSemanticsVerified","sourceStratumExecutionVerified","blockIndependenceVerified","statisticalClaimQualified","approvalVerified","productionMigrationComplete","d11LatchPolicyQualified"])
QUALIFICATION = "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 4096
MAX_SAFE = 9007199254740991


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _check_pins():
    for relative, expected in PINS.items():
        if sha((ROOT / relative).read_bytes()) != expected:
            raise ValueError("dependency pin drift: " + relative)


_check_pins()
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT.parent / "rdinp-v3b0-d7-registry-v3-candidate"))
import d7_identity_chain_v3 as chain
import build_rdinp_v3b0_operation_timing_block as legacy

IDENTITY = chain.IDENTITY
LEGACY_FIELDS = tuple(f for f in IDENTITY if f not in ("stratumId", "faultStratumId"))
FORBIDDEN_PROMOTIONS = set(FALSE_GATES) | {
    "qualified", "approved", "formalHostRunAllowed", "fullProtocolQualified",
    "fullInputFormalEquivalenceProof", "sourcePackageBindingIndependentlyResolved",
    "registeredClaimBoundToPreregistration", "freezeReady", "hostQualified",
}
LEGACY_RESULT_FIELDS = {
    "evaluable", "errors", "blockRecord", "blockEvaluation", "manifestVerification",
    "operationReduction", "endpointJoin", "rawEventContentCrossChecked",
    "claimInputSha256", "claimRegistrySha256", "hostEvidenceQualified", "scope",
}
LEGACY_SCOPE = ("ONE_BLOCK_BUILT_FROM_MANIFEST_BOUND_SYNTHETIC_ENDPOINT_LEDGERS; "
    "claim input digest is exposed for comparison with an independently hash-bound "
    "registry; no PCAP/loss attribution or host qualification")


def _origins():
    modules = (chain, legacy, legacy.endpoint_joiner, legacy.operation_reducer,
               legacy.block_verifier, legacy.ledger_verifier,
               legacy.claim_registry_verifier, legacy.block_verifier.manifest_verifier)
    for module in modules:
        expected = ROOT.parent / (
            "rdinp-v3b0-d7-registry-v3-candidate/d7_identity_chain_v3.py"
            if module is chain else module.__name__ + ".py")
        if Path(module.__file__).resolve() != expected.resolve():
            raise ValueError("unexpected dependency module origin: " + module.__name__)


def _base():
    return dict({name: False for name in FALSE_GATES},
                qualificationStatus=QUALIFICATION, valid=False, errors=[])


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key: " + k)
        result[k] = v
    return result


def _safe_int(text):
    value = int(text)
    if abs(value) > MAX_SAFE:
        raise ValueError("unsafe JSON integer")
    return value


def _reject_numeric(text):
    raise ValueError("unsupported JSON numeric value: " + text)


def _parse(raw, label):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError(label + " requires bounded exact bytes")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
        parse_int=_safe_int, parse_float=_reject_numeric, parse_constant=_reject_numeric)
    # Reject surrogate strings and unsupported encodings before calling children.
    encode(value)
    return value


def _guard(value):
    if type(value) is dict:
        for name, item in value.items():
            if name in FORBIDDEN_PROMOTIONS and item is not False:
                raise ValueError("qualification promotion: " + name)
            _guard(item)
    elif type(value) is list:
        for item in value:
            _guard(item)


def _schema():
    return _parse((ROOT / "d7-execution-row-v1-candidate.schema.json").read_bytes(), "row schema")


def _identity(row):
    return tuple(row[f] for f in IDENTITY)


def _context(schedule_raw, registry_raw, plan_raw, expected_registry_sha256,
             expected_plan_sha256, source_inputs_raw, preregistration_raw):
    _check_pins(); _origins()
    schedule = _parse(schedule_raw, "schedule")
    registry = _parse(registry_raw, "registry")
    plan = _parse(plan_raw, "plan")
    if sha(registry_raw) != expected_registry_sha256 or sha(plan_raw) != expected_plan_sha256:
        raise ValueError("external registry/plan byte pin mismatch")
    if type(source_inputs_raw) is not dict:
        raise ValueError("three exact source-input bytes must be explicitly supplied")
    sources = {}
    for path, raw in tuple(source_inputs_raw.items()):
        if type(path) is not str or type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("bounded source input bytes required")
        sources[path] = raw
    if type(preregistration_raw) is not bytes or not 0 < len(preregistration_raw) <= MAX_BYTES:
        raise ValueError("bounded exact preregistration bytes required")
    if sha(preregistration_raw) != PINS["../rdinp-v3b0-clock-qualification-v3-preregistration-draft.md"]:
        raise ValueError("preregistration must bind the actual pinned legacy source")
    missing = {"evaluationVersion": "rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate",
        "evaluationStatus": "SYNTHETIC_ONLY", "sourcePlanSha256": sha(plan_raw),
        "qualified": False, "entries": [dict(k, result="MISSING_EVIDENCE") for k in plan.get("keys", [])]}
    audit = chain.audit_identity_chain(schedule_raw, registry_raw, plan_raw, chain.encode(missing),
        source_inputs_raw=sources, preregistration_raw=preregistration_raw)
    if len(plan["keys"]) > MAX_ROWS:
        raise ValueError("local plan capacity exceeded")
    claims = {c["claimId"]: c for c in registry["claims"]}
    keys = {_identity(k): k for k in plan["keys"]}
    return {"claims": claims, "keys": keys, "missing": missing, "audit": audit,
        "scheduleSha": sha(schedule_raw), "registrySha": sha(registry_raw), "planSha": sha(plan_raw),
        "sources": sources}


def _check_child(child, claim, key):
    if type(child) is not dict or set(child) != LEGACY_RESULT_FIELDS:
        raise ValueError("legacy builder exact result shape mismatch")
    _guard(child)
    if child["evaluable"] is not True or child["errors"] != []:
        raise ValueError("legacy builder not locally evaluable")
    if child["hostEvidenceQualified"] is not False or child["claimRegistrySha256"] is not None:
        raise ValueError("legacy direct builder must not claim frozen registry/host authority")
    if child["scope"] != LEGACY_SCOPE or child["rawEventContentCrossChecked"] is not True:
        raise ValueError("legacy builder scope/content gate mismatch")
    if child["claimInputSha256"] != sha(encode(claim)):
        raise ValueError("full registered claim digest mismatch; no stripped-key fallback")
    record = child["blockRecord"]
    block_schema = _parse((ROOT.parent /
        "rdinp-v3b0-operation-timing-block-evidence.schema.json").read_bytes(), "legacy block schema")
    Draft202012Validator(block_schema).validate(record)
    if type(record) is not dict or any(record.get(f) != key[f] for f in LEGACY_FIELDS):
        raise ValueError("legacy block identity differs from selected seven-field key")
    evaluation = child["blockEvaluation"]
    if (type(evaluation) is not dict or evaluation.get("evaluable") is not True
            or type(evaluation.get("claimPass")) is not bool
            or evaluation.get("errors") != []
            or evaluation.get("hostEvidenceQualified") is not False
            or evaluation.get("registeredClaimBoundToPreregistration") is not False):
        raise ValueError("legacy block evaluation gate mismatch")
    for layer in ("operationReduction", "endpointJoin"):
        if type(child[layer]) is not dict or child[layer].get("evaluable") is not True:
            raise ValueError("missing legacy " + layer + " gate")
    manifest = child["manifestVerification"]
    if (type(manifest) is not dict or manifest.get("valid") is not True
            or manifest.get("runIdentityMatched") is not True
            or manifest.get("sourceBindingsMatched") is not True
            or manifest.get("sourcePackageBindingIndependentlyResolved") is not False
            or child["endpointJoin"].get("endpointRecordPairingComplete") is not True):
        raise ValueError("legacy manifest/endpoint binding gate mismatch")
    return "SYNTHETIC_PASS" if evaluation["claimPass"] else "SYNTHETIC_FAIL"


def build_execution_row_bytes(schedule_raw, registry_raw, plan_raw, identity_raw,
        expected_registry_sha256, expected_plan_sha256, evidence_root,
        expected_manifest_sha256, client_path, server_path, logical_operation_id,
        source_inputs_raw, preregistration_raw):
    """Invoke the pinned actual local ledger builder with a full candidate claim."""
    result = _base()
    try:
        ctx = _context(schedule_raw, registry_raw, plan_raw, expected_registry_sha256,
                       expected_plan_sha256, source_inputs_raw, preregistration_raw)
        key = _parse(identity_raw, "identity")
        schema = _schema()
        Draft202012Validator({"$defs": schema["$defs"],
            "$ref": "#/$defs/identity"}).validate(key)
        if _identity(key) not in ctx["keys"]:
            raise ValueError("selected seven-field key is not in the complete plan")
        text_root = str(evidence_root)
        if text_root.startswith(("\\\\", "//")):
            raise ValueError("remote evidence roots are not allowed")
        root = Path(evidence_root).resolve()
        if str(root).startswith(("\\\\", "//")) or not root.is_dir():
            raise ValueError("existing local evidence root required")
        claim = copy.deepcopy(ctx["claims"][key["claimId"]])
        # Child receives a private complete claim. Never project it to legacy keys.
        child = legacy.build_block_from_ledgers(root, expected_manifest_sha256,
            client_path, server_path, logical_operation_id, copy.deepcopy(claim))
        verdict = _check_child(child, claim, key)
        if (child["manifestVerification"]["manifestSha256"] != expected_manifest_sha256
                or child["blockRecord"]["logicalOperationId"] != logical_operation_id):
            raise ValueError("builder returned different manifest or operation")
        raw = encode(child)
        if len(raw) > MAX_BYTES:
            raise ValueError("local builder diagnostic output capacity exceeded")
        row = dict({name: False for name in FALSE_GATES},
            recordVersion="RDINP-D7-EXECUTION-ROW-V1-CANDIDATE", qualificationStatus=QUALIFICATION,
            plannedKey=key, claimInputSha256=sha(encode(claim)),
            sourceScheduleSha256=ctx["scheduleSha"], sourceRegistrySha256=ctx["registrySha"],
            sourcePlanSha256=ctx["planSha"],
            sourceBuilderSha256=PINS["../build_rdinp_v3b0_operation_timing_block.py"],
            builderResultSha256=sha(raw), builderResultBase64=base64.b64encode(raw).decode("ascii"),
            result=verdict)
        Draft202012Validator(schema).validate(row)
        result.update(valid=True, row=row, rowRaw=encode(row),
            identityPassThroughVerified=True, fullClaimDigestCompared=True,
            localBuilderInvoked=True, executionAuthenticated=False,
            rawLedgerSnapshotAtomic=False, declaredSourceStratumOnly=True)
    except Exception as exc:
        result["errors"] = [type(exc).__name__ + ": " + str(exc)]
    return result


def aggregate_execution_rows_bytes(schedule_raw, registry_raw, plan_raw, rows_raw,
        expected_registry_sha256, expected_plan_sha256, source_inputs_raw, preregistration_raw):
    """Reconcile exact seven-field rows; omitted blocks remain MISSING_EVIDENCE."""
    result = _base()
    try:
        ctx = _context(schedule_raw, registry_raw, plan_raw, expected_registry_sha256,
                       expected_plan_sha256, source_inputs_raw, preregistration_raw)
        rows = _parse(rows_raw, "execution rows")
        if type(rows) is not list or len(rows) > MAX_ROWS:
            raise ValueError("bounded execution row array required")
        schema = _schema(); seen = {}; manifests = []
        for row in rows:
            Draft202012Validator(schema).validate(row); _guard(row)
            key = row["plannedKey"]; ident = _identity(key)
            if ident not in ctx["keys"] or ident in seen:
                raise ValueError("unknown or duplicate full seven-field execution key")
            expected = {"sourceScheduleSha256": ctx["scheduleSha"],
                "sourceRegistrySha256": ctx["registrySha"], "sourcePlanSha256": ctx["planSha"],
                "sourceBuilderSha256": PINS["../build_rdinp_v3b0_operation_timing_block.py"]}
            if any(row[f] != value for f, value in expected.items()):
                raise ValueError("execution row source pin mismatch")
            raw = base64.b64decode(row["builderResultBase64"], validate=True)
            if base64.b64encode(raw).decode("ascii") != row["builderResultBase64"]:
                raise ValueError("noncanonical encoded builder result")
            child = _parse(raw, "builder result")
            if sha(raw) != row["builderResultSha256"]:
                raise ValueError("exact builder diagnostic bytes hash mismatch")
            claim = ctx["claims"][key["claimId"]]
            verdict = _check_child(child, claim, key)
            if row["claimInputSha256"] != sha(encode(claim)) or row["result"] != verdict:
                raise ValueError("claim-input digest or synthetic verdict mismatch")
            seen[ident] = verdict
            manifests.append({"plannedKey": key, "rowRawSha256": sha(encode(row)),
                "builderResultSha256": sha(raw), "claimInputSha256": sha(encode(claim))})
        evaluation = copy.deepcopy(ctx["missing"])
        for entry in evaluation["entries"]:
            entry["result"] = seen.get(_identity(entry), "MISSING_EVIDENCE")
        evaluation_raw = chain.encode(evaluation)
        final = chain.audit_identity_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw,
            source_inputs_raw=ctx["sources"], preregistration_raw=preregistration_raw)
        counts = {name: sum(e["result"] == name for e in evaluation["entries"])
                  for name in ("SYNTHETIC_PASS", "SYNTHETIC_FAIL", "MISSING_EVIDENCE")}
        result.update(valid=True, evaluationRaw=evaluation_raw, evaluation=evaluation,
            identityChainAudit=final, rowBindings=manifests, resultCounts=counts,
            plannedDenominator=len(evaluation["entries"]), identityPassThroughVerified=True,
            allPlannedKeysAccounted=True, executionAuthenticated=False,
            rawLedgerSnapshotAtomic=False, declaredSourceStratumOnly=True,
            statisticalConclusionComputed=False)
    except Exception as exc:
        result["errors"] = [type(exc).__name__ + ": " + str(exc)]
    return result
