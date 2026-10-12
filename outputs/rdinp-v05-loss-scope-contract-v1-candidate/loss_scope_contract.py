"""Audit an unfrozen per-operation/phase fault-scope sidecar against a plan."""

import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
PHASE_ROOT = ROOT.parent / "6g-rdinp-v0.5-reliability-candidate"
sys.path.insert(0, str(PHASE_ROOT))
from negotiation_phase_plan import validate_plan  # noqa: E402


SCHEMA = ROOT / "loss-scope-contract-v1-candidate.schema.json"
PLAN_SCHEMA = PHASE_ROOT / "negotiation-phase-plan.schema.json"
FIELDS = ("phaseId", "requestType", "responseType", "requestLossBurstBound",
          "responseLossBurstBound", "maxAttempts")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _parse(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be exact bytes")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=lambda value: (_ for _ in ()).throw(
                              ValueError("invalid JSON constant: " + value)))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(label + " strict JSON decode failed: " + str(exc)) from exc


def audit_loss_scope_contract(plan_raw, contract_raw):
    """Check exact plan pin and phase identity; never qualify network behavior."""
    result = {"compatible": False, "errors": [],
              "sourcePlanSchemaValidated": False,
              "lossScopeContractSchemaValidated": False,
              "captureProvenanceVerified": False,
              "hardBoundQualified": False,
              "networkDuplicationQualified": False,
              "fullProtocolQualified": False,
              "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    try:
        plan = _parse(plan_raw, "plan")
        contract = _parse(contract_raw, "loss-scope contract")
        plan_errors = validate_plan(plan)
        if plan_errors:
            raise ValueError("source plan arithmetic invalid: " + "; ".join(plan_errors))
        plan_schema = _parse(PLAN_SCHEMA.read_bytes(), "plan schema")
        Draft202012Validator.check_schema(plan_schema)
        plan_schema_errors = sorted(Draft202012Validator(plan_schema).iter_errors(plan),
                                    key=lambda error: list(error.absolute_path))
        if plan_schema_errors:
            raise ValueError("source plan schema invalid: " + plan_schema_errors[0].message)
        result["sourcePlanSchemaValidated"] = True
        schema = _parse(SCHEMA.read_bytes(), "contract schema")
        Draft202012Validator.check_schema(schema)
        errors = sorted(Draft202012Validator(schema).iter_errors(contract),
                        key=lambda error: list(error.absolute_path))
        if errors:
            raise ValueError("loss-scope schema invalid: " + errors[0].message)
        result["lossScopeContractSchemaValidated"] = True
        if contract["sourcePhasePlanSha256"] != hashlib.sha256(plan_raw).hexdigest():
            raise ValueError("contract does not pin exact source plan bytes")
        if contract["initiatorId"] == contract["responderId"]:
            raise ValueError("initiator and responder IDs must differ")
        for index, (scope, phase) in enumerate(zip(contract["phaseScopes"], plan["phases"])):
            if any(scope[field] != phase[field] for field in FIELDS):
                raise ValueError("phaseScopes[%d] differs from pinned plan" % index)
        operations = [scope["operationId"] for scope in contract["phaseScopes"]]
        if not (operations[0] == operations[1] and
                operations[2] == operations[3] and
                operations[0] != operations[2]):
            raise ValueError("INTENT and COMMIT operation identity pairing invalid")
        result["compatible"] = True
        result["sourcePhasePlanSha256"] = hashlib.sha256(plan_raw).hexdigest()
        result["phaseCount"] = 4
    except (KeyError, TypeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return result
