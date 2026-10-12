"""Exact-integer candidate lease/deadline clock-rate arithmetic, never qualification."""

import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
V05 = ROOT.parent / "6g-rdinp-v0.5-reliability-candidate"
sys.path.insert(0, str(V05))
from negotiation_phase_plan import validate_plan  # noqa: E402

SCALE = 1_000_000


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


def _validate(value, schema_raw, label):
    schema = _parse(schema_raw, label + " schema")
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(value))
    if errors:
        raise ValueError(label + " schema invalid: " + errors[0].message)


def audit_lease_clock_rate(plan_raw, contract_raw):
    """Check a sufficient overlap inequality from *asserted* rate bounds.

    Causal premise: server lease anchor is no earlier in physical time than the
    client's t0. The lease is required to outlive the *whole* client terminal
    deadline, which is conservative relative to only the COMMIT linearization.
    """
    result = {"arithmeticallySufficient": False, "errors": [],
              "sourcePlanSchemaValidated": False, "contractSchemaValidated": False,
              "causalAnchorVerified": False, "clockRateBoundsProven": False,
              "crossHostTimingDomainQualified": False,
              "leaseEffectTimingVerified": False, "hostQualified": False,
              "fullProtocolQualified": False,
              "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    try:
        plan = _parse(plan_raw, "phase plan")
        contract = _parse(contract_raw, "clock-rate contract")
        plan_errors = validate_plan(plan)
        if plan_errors:
            raise ValueError("phase plan arithmetic invalid: " + "; ".join(plan_errors))
        _validate(plan, (V05 / "negotiation-phase-plan.schema.json").read_bytes(),
                  "phase plan")
        result["sourcePlanSchemaValidated"] = True
        _validate(contract, (ROOT / "lease-clock-rate-candidate.schema.json").read_bytes(),
                  "clock-rate contract")
        result["contractSchemaValidated"] = True
        if contract["sourcePhasePlanSha256"] != hashlib.sha256(plan_raw).hexdigest():
            raise ValueError("contract does not pin exact phase plan bytes")
        client_min = SCALE - contract["clientClockSlowPpm"]
        server_max = SCALE + contract["serverClockFastPpm"]
        lease_ms = plan["resourceLeaseMs"]
        deadline_ms = plan["terminalDeadlineMs"]
        # L/(1+serverFast) > T/(1-clientSlow); both denominators positive.
        left = lease_ms * client_min
        right = deadline_ms * server_max
        result.update({"leaseMs": lease_ms, "clientTerminalDeadlineMs": deadline_ms,
                       "clientClockSlowPpm": contract["clientClockSlowPpm"],
                       "serverClockFastPpm": contract["serverClockFastPpm"],
                       "strictInequalityLeft": left, "strictInequalityRight": right,
                       "arithmeticallySufficient": left > right})
    except (KeyError, TypeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return result
