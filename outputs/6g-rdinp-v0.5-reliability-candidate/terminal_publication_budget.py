#!/usr/bin/env python3
"""Check terminal-publication arithmetic in an unqualified V0.5 sidecar."""

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from jcs_integer_profile import MAX_SAFE
from negotiation_phase_plan import validate_plan
from roundtrip_reliability import reject_constant, unique_object


ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "terminal-publication-budget.schema.json"


def _decode(raw, label):
    if not isinstance(raw, bytes):
        raise ValueError(label + " must be exact source bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=reject_constant)
    except (UnicodeError, ValueError) as exc:
        raise ValueError(label + " strict JSON decode failed: " + str(exc)) from exc
    if not isinstance(value, dict):
        raise ValueError(label + " root must be an object")
    return value


def audit_terminal_publication_budget(phase_plan_raw, budget_raw):
    """Return arithmetic status while explicitly keeping proof/qualification open."""
    errors = []
    try:
        plan = _decode(phase_plan_raw, "phase plan")
        budget = _decode(budget_raw, "publication budget")
    except ValueError as exc:
        return {"arithmeticallyConsistent": False,
                "terminalPublicationProofStatus": "OPEN",
                "qualificationStatus": "SYNTHETIC_ONLY",
                "fullProtocolQualified": False,
                "errors": [str(exc)]}

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors.extend("publication budget schema: " + item.message
                  for item in Draft202012Validator(schema).iter_errors(budget))
    errors.extend("phase plan: " + item for item in validate_plan(plan))

    plan_sha256 = hashlib.sha256(phase_plan_raw).hexdigest()
    if budget.get("sourcePhasePlanSha256") != plan_sha256:
        errors.append("publication budget does not bind exact phase-plan bytes")

    reject_slack = None
    commit_slack = None
    if not errors:
        phases = plan["phases"]
        reject_allocated_ms = (phases[0]["phaseDeadlineMs"] +
                               phases[0]["transitionBudgetMs"] +
                               phases[1]["phaseDeadlineMs"])
        commit_allocated_ms = sum(
            phase["phaseDeadlineMs"] + phase["transitionBudgetMs"]
            for phase in phases)
        reject_required_ms = (reject_allocated_ms +
                              budget["rejectTerminalPublishBoundMs"])
        commit_required_ms = (commit_allocated_ms +
                              budget["commitTerminalPublishBoundMs"])
        if reject_required_ms > MAX_SAFE:
            errors.append("computed reject terminal budget exceeds the cross-runtime exact integer limit")
        else:
            reject_slack = plan["rejectTerminalDeadlineMs"] - reject_required_ms
        if commit_required_ms > MAX_SAFE:
            errors.append("computed commit terminal budget exceeds the cross-runtime exact integer limit")
        else:
            commit_slack = plan["terminalDeadlineMs"] - commit_required_ms
        if reject_slack is not None and reject_slack <= 0:
            errors.append("reject terminal deadline must strictly exceed allocated phase budget plus terminal publication bound")
        if commit_slack is not None and commit_slack <= 0:
            errors.append("commit terminal deadline must strictly exceed allocated phase budget plus terminal publication bound")

    return {
        "recordVersion": "rdinp-v05-terminal-publication-budget-audit-candidate",
        "phasePlanSha256": plan_sha256,
        "rejectTerminalPublishBoundMs": budget.get("rejectTerminalPublishBoundMs"),
        "commitTerminalPublishBoundMs": budget.get("commitTerminalPublishBoundMs"),
        "rejectStrictSlackMs": reject_slack,
        "commitStrictSlackMs": commit_slack,
        "arithmeticallyConsistent": not errors,
        "terminalPublicationProofStatus": "OPEN",
        "qualificationStatus": "SYNTHETIC_ONLY",
        "fullProtocolQualified": False,
        "errors": sorted(set(errors)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase_plan")
    parser.add_argument("publication_budget")
    args = parser.parse_args()
    try:
        result = audit_terminal_publication_budget(
            Path(args.phase_plan).read_bytes(),
            Path(args.publication_budget).read_bytes())
    except OSError as exc:
        result = {"arithmeticallyConsistent": False,
                  "terminalPublicationProofStatus": "OPEN",
                  "qualificationStatus": "SYNTHETIC_ONLY",
                  "fullProtocolQualified": False, "errors": [str(exc)]}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["arithmeticallyConsistent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
