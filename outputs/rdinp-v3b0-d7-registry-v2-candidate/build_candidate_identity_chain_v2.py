#!/usr/bin/env python3
"""Build a synthetic D7 registry -> plan -> missing-evidence chain.

This candidate only expands declared independentBlockIds into identity rows.
It neither approves the schedule nor asserts block independence, results,
statistical qualification, or host qualification.
"""

import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from audit_fault_identity_chain_v2 import IDENTITY, ROOT, SCHEMAS, audit_chain
from audit_schedule_registry_v2 import audit_bytes, unique_object


PLAN_VERSION = "rdinp-v3b0-d7-fault-identity-plan-v2-candidate"
EVALUATION_VERSION = "rdinp-v3b0-d7-fault-identity-evaluation-v2-candidate"


def _reject_constant(value):
    raise ValueError("invalid JSON constant: " + value)


def _decode_object(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be exact source bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=_reject_constant)
    except (UnicodeError, ValueError) as exc:
        raise ValueError(label + " strict JSON decode failed: " + str(exc)) from exc
    if not isinstance(value, dict):
        raise ValueError(label + " root must be an object")
    return value


def _validate_schema(value, label):
    schema_path = ROOT / SCHEMAS[label]
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    violations = list(Draft202012Validator(schema).iter_errors(value))
    if violations:
        raise ValueError(label + " schema invalid: " + violations[0].message)


def _encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def build_plan(schedule_raw, registry_raw):
    """Expand registry block IDs into deterministic plan identity rows."""
    source = audit_bytes(schedule_raw, registry_raw)
    if not source["structurallyCompatible"]:
        raise ValueError("schedule/registry rejected: " + "; ".join(source["errors"]))
    registry = _decode_object(registry_raw, "registry")
    _validate_schema(registry, "registry")

    keys = []
    for claim in registry["claims"]:
        for block_id in claim["independentBlockIds"]:
            key = {field: claim[field] for field in IDENTITY
                   if field != "independentBlockId"}
            key["independentBlockId"] = block_id
            keys.append(key)
    keys.sort(key=lambda item: tuple(item[field] for field in IDENTITY))

    plan = {
        "planVersion": PLAN_VERSION,
        "planStatus": "CANDIDATE",
        "sourceRegistrySha256": hashlib.sha256(registry_raw).hexdigest(),
        "approved": False,
        "keys": keys,
    }
    _validate_schema(plan, "plan")
    return _encode(plan)


def build_missing_evaluation(plan_raw):
    """Create one explicit MISSING_EVIDENCE row per exact plan identity key."""
    plan = _decode_object(plan_raw, "plan")
    _validate_schema(plan, "plan")
    evaluation = {
        "evaluationVersion": EVALUATION_VERSION,
        "evaluationStatus": "SYNTHETIC_ONLY",
        "sourcePlanSha256": hashlib.sha256(plan_raw).hexdigest(),
        "qualified": False,
        "entries": [dict(key, result="MISSING_EVIDENCE") for key in plan["keys"]],
    }
    _validate_schema(evaluation, "evaluation")
    return _encode(evaluation)


def build_identity_chain(schedule_raw, registry_raw, preregistration_raw=None):
    """Build then independently audit the exact-byte candidate chain."""
    plan_raw = build_plan(schedule_raw, registry_raw)
    evaluation_raw = build_missing_evaluation(plan_raw)
    audit = audit_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw,
                        preregistration_raw=preregistration_raw)
    if not audit["identityCompatible"]:
        raise ValueError("generated identity chain failed audit: " +
                         "; ".join(audit["errors"]))
    if preregistration_raw is not None and not audit["sourceBytesCompatible"]:
        raise ValueError("preregistration source bytes do not match registry pin: " +
                         "; ".join(audit["sourceErrors"]))
    return {"planRaw": plan_raw, "evaluationRaw": evaluation_raw, "audit": audit}
