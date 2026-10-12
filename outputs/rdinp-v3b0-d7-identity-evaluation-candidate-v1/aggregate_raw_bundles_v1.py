"""Raw-input-bound D7 evaluation candidate; no opaque diagnostic/block trust."""
import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parent
PINS={
 "../rdinp-v3b0-d7-identity-block-candidate-v1/d7_identity_block_v1.py":
 "8d9d8d483550d3fc0a5ae9b6eb2033ffd656ccbaea7ca7fc5afdbecfb680331c",
 "../rdinp-v3b0-d7-identity-block-candidate-v1/d7-identity-block-v1-candidate.schema.json":
 "bed0dc1ae8d279a55132336b6c2b97c2d3fca8112f0e85037b0ce9152f8ff32e",
 "../rdinp-v3b0-d7-identity-node-candidate-v1/build_identity_block_node_v1.js":
 "803ccecb46d8e67b35fde1c2ab8f975dcb52f89eaf686922377b3bdbf5e10bdd",
 "../rdinp-v3b0-d7-identity-node-candidate-v1/strict_json_schema_v1.js":
 "90294044cd8602b9104c8afac6ec88cc36eeef1e8c3ab9946b328bc5d98bc00b",
 "aggregate_raw_bundles_node_v1.js":
 "af6cfebe04f3affba76648f106c43bf4de503e358e0af68153fca1a1042eb0ad",
 "raw-input-bundles-v1-candidate.schema.json":
 "fb6e51347fbd2fb72b1b26263ed6ad3d55a4b8ffe4dc5a490a7f6f88e553b313",
 "raw-bound-evaluation-v1-candidate.schema.json":
 "ee7054b2e7fa90e2fa38cca690e2f69e1234b2d3f3602ae419300123b1029e4f",
}
sys.path.insert(0,str(ROOT.parent/"rdinp-v3b0-d7-identity-block-candidate-v1"))
import d7_identity_block_v1 as block
gate=block.gate
Q=block.raw_gate.QUALIFICATION
FALSE=block.FALSE_FIELDS+("statisticalConclusionComputed",)

def _pins():
    for rel,h in PINS.items():
        if gate.sha((ROOT/rel).read_bytes())!=h:raise ValueError("aggregate dependency pin drift: "+rel)
    if Path(block.__file__).resolve()!=(ROOT.parent/"rdinp-v3b0-d7-identity-block-candidate-v1/d7_identity_block_v1.py").resolve():
        raise ValueError("unexpected pinned block module origin")

def _base():
    return dict({f:False for f in FALSE},valid=False,errors=[],qualificationStatus=Q)

def _decode(text,label):
    if type(text) is not str or len(text)>((gate.MAX_BYTES+2)//3)*4:
        raise ValueError(label+" bounded canonical Base64 required")
    raw=base64.b64decode(text,validate=True)
    if base64.b64encode(raw).decode("ascii")!=text or not 0<len(raw)<=gate.MAX_BYTES:
        raise ValueError(label+" bounded canonical Base64 required")
    return raw

def _schema(name):
    raw=(ROOT/name).read_bytes()
    if gate.sha(raw)!=PINS[name]:raise ValueError("captured aggregate Schema drift")
    doc=gate._parse(raw,name);Draft202012Validator.check_schema(doc)
    return doc,raw

def _entry(key):
    return dict(plannedKey=key,result="MISSING_EVIDENCE",evidenceState="ABSENT_BUNDLE",
        canonicalInputBundleSha256=None,clientLedgerSha256=None,serverLedgerSha256=None,
        recomputedBlockSha256=None,recordedBlockSha256=None,recordedBlockCompared=False,
        blockSourceBindings=None,missingEvidenceCause=None)

def _child_contract(child,key):
    if type(child) is not dict or child.get("qualificationStatus")!=Q:
        raise ValueError("block child qualification/version")
    if any(child.get(f) is not False for f in block.FALSE_FIELDS):
        raise ValueError("block child missing/raised false gate")
    if type(child.get("valid")) is not bool or type(child.get("missingEvidence")) is not bool:
        raise ValueError("block child boolean contract")
    gate._guard(child)
    if child["valid"]:
        if (child.get("errors")!=[] or child["missingEvidence"] is not False
            or child.get("legacyProjectionUsed") is not False
            or child.get("oldProfileSchemaCompatible") is not False
            or child.get("profileConsumptionSchemaValidated") is not True
            or child.get("fullIdentityAndRawEventBindingsCompared") is not True
            or child.get("endpointPayloadRecordsPaired") is not True
            or child.get("localTimingRecomputed") is not True):
            raise ValueError("complete child gate contract")
        b=child["block"];raw=child["blockRaw"]
        schema=gate._parse((block.ROOT/"d7-identity-block-v1-candidate.schema.json").read_bytes(),"block Schema")
        Draft202012Validator(schema).validate(b)
        if b["plannedKey"]!=key or type(raw) is not bytes or raw!=gate.encode(b) or gate.sha(raw)!=child["blockSha256"]:
            raise ValueError("complete child block bytes/key/digest")
    elif (child["missingEvidence"] is not True or any(f in child for f in ("block","blockRaw","blockSha256"))):
        raise ValueError("invalid input not a typed missing observation")

def _node(payload,evaluation_raw):
    node=shutil.which("node")
    if node is None:raise ValueError("actual independent Node runtime required, no fallback")
    completed=subprocess.run([node,str(ROOT/"aggregate_raw_bundles_node_v1.js")],
        input=gate.encode(payload),capture_output=True,timeout=120)
    if completed.returncode!=0:raise ValueError("independent Node aggregate rejected: "+completed.stdout[:300].decode("utf8","replace"))
    result=gate._parse(completed.stdout,"Node aggregate diagnostic")
    if (type(result) is not dict or result.get("valid") is not True or result.get("errors")!=[]
            or result.get("qualificationStatus")!=Q or any(result.get(f) is not False for f in FALSE)
            or result.get("allSubmittedBundlesAudited") is not True
            or result.get("identityCoverageCompared") is not True
            or result.get("legacyRawBlockProjectionUsed") is not False
            or result.get("pythonChildUsed") is not False):
        raise ValueError("Node aggregate missing/raised gate contract")
    gate._guard(result)
    raw=_decode(result["evaluationRawBase64"],"Node evaluation")
    if (raw!=evaluation_raw or gate.encode(result["evaluation"])!=raw
            or gate.sha(raw)!=result.get("evaluationSha256")):
        raise ValueError("independent full evaluation byte/digest mismatch")
    count=sum(e["evidenceState"]=="RECOMPUTED_BLOCK" for e in result["evaluation"]["entries"])
    if (type(result.get("completeBlockCount")) is not int or result["completeBlockCount"]!=count
            or result.get("allSubmittedBundlesRecomputed") is not
                (count==result["evaluation"]["submittedBundleCount"])):
        raise ValueError("Node audited/recomputed diagnostic counts mismatch")
    return result

def aggregate_input_bundles_bytes(schedule_raw,registry_raw,plan_raw,bundles_raw,
        expected_registry_sha256,expected_plan_sha256,expected_bundles_sha256,
        source_inputs_raw,preregistration_raw):
    """Nine mandatory parameters. Atomic publication only after both implementations agree."""
    result=_base()
    try:
        _pins();block._pins();block.raw_gate._pins()
        for h in (expected_registry_sha256,expected_plan_sha256,expected_bundles_sha256):
            if type(h) is not str or not re.fullmatch("[0-9a-f]{64}",h):
                raise ValueError("three explicit canonical external SHA required")
        ctx=gate._context(schedule_raw,registry_raw,plan_raw,expected_registry_sha256,
                          expected_plan_sha256,source_inputs_raw,preregistration_raw)
        if type(bundles_raw) is not bytes or gate.sha(bundles_raw)!=expected_bundles_sha256:
            raise ValueError("external collection digest mismatch")
        bundle_schema,bundle_schema_raw=_schema("raw-input-bundles-v1-candidate.schema.json")
        eval_schema,eval_schema_raw=_schema("raw-bound-evaluation-v1-candidate.schema.json")
        bundles=gate._parse(bundles_raw,"original input bundles")
        Draft202012Validator(bundle_schema).validate(bundles)
        submitted={}
        for bundle in bundles:
            key=bundle["plannedKey"];identity=gate._identity(key)
            if identity not in ctx["keys"] or identity in submitted:
                raise ValueError("unplanned/duplicate submitted seven-field key")
            key=ctx["keys"][identity]
            client=_decode(bundle["clientLedgerBase64"],"client ledger")
            server=_decode(bundle["serverLedgerBase64"],"server ledger")
            if gate.sha(client)!=bundle["expectedClientSha256"] or gate.sha(server)!=bundle["expectedServerSha256"]:
                raise ValueError("external endpoint raw byte digests differ")
            recorded=None
            if bundle["recordedBlockBase64"] is not None:
                recorded=_decode(bundle["recordedBlockBase64"],"recorded block")
                if gate.sha(recorded)!=bundle["recordedBlockSha256"]:
                    raise ValueError("recorded exact block digest mismatch")
            child=block.build_identity_block_bytes(schedule_raw,registry_raw,plan_raw,gate.encode(key),
                client,server,expected_registry_sha256,expected_plan_sha256,
                bundle["expectedClientSha256"],bundle["expectedServerSha256"],ctx["sources"],
                preregistration_raw,bundle["logicalOperationId"])
            _child_contract(child,key)
            slot=_entry(key)
            slot.update(canonicalInputBundleSha256=gate.sha(gate.encode(bundle)),
                        clientLedgerSha256=gate.sha(client),serverLedgerSha256=gate.sha(server))
            if child["valid"]:
                if recorded is not None and recorded!=child["blockRaw"]:
                    raise ValueError("recorded block differs from new raw recomputation")
                slot.update(result=child["block"]["result"],evidenceState="RECOMPUTED_BLOCK",
                    recomputedBlockSha256=child["blockSha256"],
                    recordedBlockSha256=None if recorded is None else gate.sha(recorded),
                    recordedBlockCompared=recorded is not None,
                    blockSourceBindings=child["block"]["sourceBindings"])
            else:
                if recorded is not None:raise ValueError("incomplete evidence cannot carry a recorded block")
                slot.update(evidenceState="INCOMPLETE_ENDPOINT_RECORDS",
                            missingEvidenceCause="UNMATCHED_ENDPOINT_RECORDS_CAUSE_UNKNOWN")
            submitted[identity]=slot
        entries=[submitted.get(k,_entry(ctx["keys"][k])) for k in sorted(ctx["keys"])]
        counts={r:sum(e["result"]==r for e in entries)
                for r in ("SYNTHETIC_PASS","SYNTHETIC_FAIL","MISSING_EVIDENCE")}
        if sum(counts.values())!=len(ctx["keys"]):raise ValueError("planned denominator mismatch")
        evaluation=dict({f:False for f in FALSE},recordVersion="RDINP-D7-RAW-BOUND-EVALUATION-V1-CANDIDATE",
            qualificationStatus=Q,identityBindingKind="REGISTERED_DECLARATION_NOT_ATTESTATION",qualified=False,
            plannedDenominator=len(ctx["keys"]),submittedBundleCount=len(bundles),resultCounts=counts,
            sourceBindings=dict(sourceScheduleSha256=ctx["scheduleSha"],sourceRegistrySha256=ctx["registrySha"],
                sourcePlanSha256=ctx["planSha"],inputBundlesSha256=gate.sha(bundles_raw),
                preregistrationSha256=gate.sha(preregistration_raw),
                inputBundleSchemaSha256=gate.sha(bundle_schema_raw),evaluationSchemaSha256=gate.sha(eval_schema_raw)),
            entries=entries)
        Draft202012Validator(eval_schema).validate(evaluation)
        # Explicit seven-field-only coverage view; not a legacy raw/block DTO or a
        # source of metrics. The new complete evaluation remains authoritative.
        view=dict(ctx["missing"],entries=[dict(e["plannedKey"],result=e["result"]) for e in entries])
        identity_audit=gate.chain.audit_identity_chain(schedule_raw,registry_raw,plan_raw,gate.encode(view),
            source_inputs_raw=ctx["sources"],preregistration_raw=preregistration_raw)
        raw=gate.encode(evaluation)
        b64=lambda b:base64.b64encode(b).decode("ascii")
        payload=dict(scheduleBase64=b64(schedule_raw),registryBase64=b64(registry_raw),planBase64=b64(plan_raw),
            inputBundlesBase64=b64(bundles_raw),preregistrationBase64=b64(preregistration_raw),
            sourceInputsBase64={p:b64(b) for p,b in ctx["sources"].items()},
            expectedRegistrySha256=expected_registry_sha256,expectedPlanSha256=expected_plan_sha256,
            expectedInputBundlesSha256=expected_bundles_sha256)
        node=_node(payload,raw)
        result.update(valid=True,evaluation=evaluation,evaluationRaw=raw,evaluationSha256=gate.sha(raw),
            crossImplementationEvaluationBytesCompared=True,allSubmittedBundlesAudited=True,
            completeBlockCount=counts["SYNTHETIC_PASS"]+counts["SYNTHETIC_FAIL"],
            allSubmittedBundlesRecomputed=len(bundles)==counts["SYNTHETIC_PASS"]+counts["SYNTHETIC_FAIL"],
            identityCoverageAudit=identity_audit,nodeEvaluationSha256=node["evaluationSha256"],
            legacyRawBlockProjectionUsed=False,oldProfileSchemaReconciled=False)
    except Exception as exc:
        result["errors"]=[type(exc).__name__+": "+str(exc)]
    return result

