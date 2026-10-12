#!/usr/bin/env python3
"""Synthetic-only D7 source-stratum identity chain v3 candidate."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent
METRIC_MAP = {
    "JOINT_D_RMAX": "JOINT_D_AND_RMAX",
    "D": "RETRY_DISPATCH_LAG",
    "RMAX": "SUCCESSFUL_RESPONSE_LATENCY",
}
IDENTITY = ("claimId", "operationClassId", "stratumId", "runtimeStratumId",
            "faultStratumId", "claimMetric", "independentBlockId")
SCHEMAS = {
    "schedule": "../rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json",
    "registry": "registered-claim-registry-v3-candidate.schema.json",
    "plan": "fault-identity-plan-v3-candidate.schema.json",
    "evaluation": "fault-identity-evaluation-v3-candidate.schema.json",
}
SCHEMA_SHA256 = {
    "schedule": "19207ac3ebc720d972d96b7df6a8565844263336965c363960a500d627c9746d",
    "registry": "2818d3e17d5b37eddb163a6574ad6387c6a6cafe95bbb13f273f9896a41857c6",
    "plan": "c1da480d7c5f34b4201ebc1066b68989734e9f0b859216b7111ab852fe9d0597",
    "evaluation": "c5ac06fb92250514b7df0972a84ee5ced1bc30c286cc545aefdbaa0e55762002",
}
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_INPUT_FIELDS = (("intakePath", "intakeSha256"),
                       ("inventoryPath", "inventorySha256"),
                       ("statisticalMathPath", "statisticalMathSha256"))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def strict_json(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be exact bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(
                              ValueError("invalid JSON constant: " + value)))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(label + " strict JSON decode failed: " + str(exc)) from exc


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(value, label):
    schema_raw = (ROOT / SCHEMAS[label]).read_bytes()
    if digest(schema_raw) != SCHEMA_SHA256[label]:
        raise ValueError(label + " schema SHA-256 mismatch")
    schema = strict_json(schema_raw, label + " schema")
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema).iter_errors(value),
                    key=lambda error: list(error.absolute_path))
    if errors:
        raise ValueError(label + " schema invalid: " + errors[0].message)


def _unique_index(rows, field, label):
    if not isinstance(rows, list) or not rows:
        raise ValueError(label + " must be a non-empty array")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get(field), str):
            raise ValueError(label + " contains an invalid " + field)
        key = row[field]
        if key in indexed:
            raise ValueError(label + " has duplicate " + field + ": " + key)
        indexed[key] = row
    return indexed


def verify_source_input_bytes(schedule, source_inputs_raw):
    """Check caller-supplied exact bytes; never resolve schedule paths as files."""
    if not isinstance(source_inputs_raw, dict):
        raise ValueError("source input bytes must be a path-to-bytes mapping")
    source = schedule["sourceInputs"]
    expected = {source[path_field]: source[sha_field]
                for path_field, sha_field in SOURCE_INPUT_FIELDS}
    if set(source_inputs_raw) != set(expected):
        raise ValueError("source input byte path set mismatch")
    for path, expected_sha in expected.items():
        raw = source_inputs_raw[path]
        if not isinstance(raw, bytes):
            raise ValueError("source input must be exact bytes: " + path)
        if digest(raw) != expected_sha:
            raise ValueError("source input SHA-256 mismatch: " + path)
    return True


def audit_schedule_registry(schedule_raw, registry_raw, *, source_inputs_raw=None,
                            preregistration_raw=None):
    """Require an exact, lossless schedule -> registry projection incl. stratumId."""
    schedule = strict_json(schedule_raw, "schedule")
    registry = strict_json(registry_raw, "registry")
    if not isinstance(schedule, dict) or not isinstance(registry, dict):
        raise ValueError("schedule and registry roots must be objects")
    validate(schedule, "schedule")
    validate(registry, "registry")
    if source_inputs_raw is not None:
        verify_source_input_bytes(schedule, source_inputs_raw)
    if preregistration_raw is not None:
        if not isinstance(preregistration_raw, bytes):
            raise ValueError("preregistration source must be exact bytes")
        if registry["sourcePreregistrationSha256"] != digest(preregistration_raw):
            raise ValueError("registry does not pin exact preregistration bytes")
    if schedule.get("recordVersion") != "rdinp-v3b0-statistical-claim-schedule-v1":
        raise ValueError("unsupported D7 schedule version")
    if registry.get("registryVersion") != "rdinp-v3b0-registered-claim-registry-v3-candidate":
        raise ValueError("unsupported v3 registry version")
    if registry.get("registryStatus") != "CANDIDATE" or registry.get("approved") is not False or registry.get("formalHostRunAllowed") is not False:
        raise ValueError("registry must remain an unapproved candidate")
    if registry.get("sourceD7ScheduleSha256") != digest(schedule_raw):
        raise ValueError("registry does not pin exact schedule bytes")
    strata = _unique_index(schedule.get("strata"), "stratumId", "schedule strata")
    scheduled = _unique_index(schedule.get("claims"), "claimId", "schedule claims")
    registered = _unique_index(registry.get("claims"), "claimId", "registry claims")
    if set(scheduled) != set(registered):
        raise ValueError("schedule and registry claim ID sets differ")

    for claim_id, source in scheduled.items():
        target = registered[claim_id]
        stratum_id = source.get("stratumId")
        stratum = strata.get(stratum_id)
        if stratum is None:
            raise ValueError("claim has unknown stratumId: " + claim_id)
        expected = {
            "operationClassId": source.get("operationClassId"),
            "stratumId": stratum_id,
            "runtimeStratumId": stratum.get("runtimeStratumId"),
            "faultStratumId": stratum.get("faultStratumId"),
            "claimMetric": METRIC_MAP.get(source.get("metric")),
        }
        for field, value in expected.items():
            if value is None or target.get(field) != value:
                raise ValueError("claim " + claim_id + " " + field + " mismatch")
    return True


def _identity(row):
    return tuple(row[field] for field in IDENTITY)


def audit_identity_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw,
                         *, source_inputs_raw=None, preregistration_raw=None):
    """Check exact byte pins and seven-field identity multisets across the chain."""
    audit_schedule_registry(schedule_raw, registry_raw,
                            source_inputs_raw=source_inputs_raw,
                            preregistration_raw=preregistration_raw)
    registry = strict_json(registry_raw, "registry")
    plan = strict_json(plan_raw, "plan")
    evaluation = strict_json(evaluation_raw, "evaluation")
    if not all(isinstance(item, dict) for item in (plan, evaluation)):
        raise ValueError("plan and evaluation roots must be objects")
    if plan.get("planVersion") != "rdinp-v3b0-d7-fault-identity-plan-v3-candidate" or plan.get("approved") is not False:
        raise ValueError("plan must remain an unapproved v3 candidate")
    if plan.get("sourceRegistrySha256") != digest(registry_raw):
        raise ValueError("plan does not pin exact registry bytes")
    if evaluation.get("evaluationVersion") != "rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate" or evaluation.get("qualified") is not False:
        raise ValueError("evaluation must remain synthetic and unqualified")
    if evaluation.get("sourcePlanSha256") != digest(plan_raw):
        raise ValueError("evaluation does not pin exact plan bytes")
    validate(plan, "plan")
    validate(evaluation, "evaluation")

    expected = Counter()
    for claim in registry["claims"]:
        for block_id in claim["independentBlockIds"]:
            identity = {field: claim[field] for field in IDENTITY
                        if field != "independentBlockId"}
            identity["independentBlockId"] = block_id
            expected[_identity(identity)] += 1
    planned = Counter(_identity(row) for row in plan["keys"])
    observed = Counter(_identity(row) for row in evaluation["entries"])
    if any(count != 1 for count in expected.values()):
        raise ValueError("registry expands to duplicate full identity keys")
    if any(count != 1 for count in planned.values()):
        raise ValueError("plan has duplicate full identity keys")
    if any(count != 1 for count in observed.values()):
        raise ValueError("evaluation has duplicate full identity keys")
    if planned != expected:
        raise ValueError("registry-to-plan seven-field identity multiset mismatch")
    if observed != planned:
        raise ValueError("plan-to-evaluation seven-field identity multiset mismatch")
    return {
        "recordVersion": "rdinp-v3b0-d7-fault-identity-chain-audit-v3-candidate",
        "scheduleSha256": digest(schedule_raw), "registrySha256": digest(registry_raw),
        "planSha256": digest(plan_raw), "evaluationSha256": digest(evaluation_raw),
        "identityFields": list(IDENTITY), "expectedKeys": sum(expected.values()),
        "plannedKeys": sum(planned.values()), "observedKeys": sum(observed.values()),
        "identityCompatible": True, "sourceScheduleSchemaValidated": True,
        "sourceInputBytesVerified": source_inputs_raw is not None,
        "preregistrationBytesVerified": preregistration_raw is not None,
        "freezeReady": False, "hostQualified": False,
        "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
    }


def build_identity_chain(schedule_raw, registry_raw, *, source_inputs_raw=None,
                         preregistration_raw=None):
    """Expand every registered source stratum/block into synthetic chain rows."""
    audit_schedule_registry(schedule_raw, registry_raw,
                            source_inputs_raw=source_inputs_raw,
                            preregistration_raw=preregistration_raw)
    registry = strict_json(registry_raw, "registry")
    keys = []
    for claim in registry["claims"]:
        for block_id in claim["independentBlockIds"]:
            row = {field: claim[field] for field in IDENTITY
                   if field != "independentBlockId"}
            row["independentBlockId"] = block_id
            keys.append(row)
    keys.sort(key=lambda row: tuple(row[field] for field in IDENTITY))
    plan = {"planVersion": "rdinp-v3b0-d7-fault-identity-plan-v3-candidate",
            "planStatus": "CANDIDATE", "sourceRegistrySha256": digest(registry_raw),
            "approved": False, "keys": keys}
    validate(plan, "plan")
    plan_raw = encode(plan)
    evaluation = {
        "evaluationVersion": "rdinp-v3b0-d7-fault-identity-evaluation-v3-candidate",
        "evaluationStatus": "SYNTHETIC_ONLY",
        "sourcePlanSha256": digest(plan_raw), "qualified": False,
        "entries": [dict(row, result="MISSING_EVIDENCE") for row in keys],
    }
    validate(evaluation, "evaluation")
    evaluation_raw = encode(evaluation)
    audit = audit_identity_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw,
                                 source_inputs_raw=source_inputs_raw,
                                 preregistration_raw=preregistration_raw)
    return {"planRaw": plan_raw, "evaluationRaw": evaluation_raw, "audit": audit}
