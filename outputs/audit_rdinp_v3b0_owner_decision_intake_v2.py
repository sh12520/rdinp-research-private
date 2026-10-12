#!/usr/bin/env python3
"""Read-only completeness audit for the RDINP V3-B0 owner intake v2.

This tool never edits the intake and can never approve, freeze, or authorize a
host run. It separates JSON Schema validity from semantic completeness.
"""
from __future__ import print_function

import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_INTAKE = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.json"
DEFAULT_SCHEMA = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.schema.json"


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_utc(value):
    if not isinstance(value, str) or not re.match(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


def _has_evidence(value):
    return isinstance(value, list) and len(value) > 0 and all(_nonblank(item) for item in value)


def _metadata_errors(record, prefix, errors):
    if not _nonblank(record.get("rationale")):
        errors.append(prefix + ".rationale is required")
    if not _nonblank(record.get("recordedBy")):
        errors.append(prefix + ".recordedBy is required")
    if not _valid_utc(record.get("recordedAtUtc")):
        errors.append(prefix + ".recordedAtUtc must be a real UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
    if not _has_evidence(record.get("evidenceRefs")):
        errors.append(prefix + ".evidenceRefs must contain at least one nonblank reference")


def _select_error(record, prefix, errors):
    options = record.get("options")
    selected = record.get("selectedOption")
    if selected is None or not isinstance(options, list) or selected not in options:
        errors.append(prefix + ".selectedOption must choose one of its declared options")


def audit_intake(record, schema, register_path=None):
    """Return a deterministic audit result; this function does not mutate input."""
    schema_errors = []
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for error in validator.iter_errors(record):
            schema_errors.append("%s: %s" % ("/".join(str(x) for x in error.absolute_path), error.message))
    except Exception as exc:
        schema_errors.append("schema validation failed: %s: %s" % (type(exc).__name__, exc))

    semantic_errors = []
    ref = record.get("sourceDecisionRegister", {})
    if register_path is not None and isinstance(ref, dict):
        try:
            actual = hashlib.sha256(Path(register_path).read_bytes()).hexdigest()
        except OSError as exc:
            semantic_errors.append("cannot read pinned decision register: %s" % exc)
        else:
            if actual != ref.get("sha256"):
                semantic_errors.append("sourceDecisionRegister.sha256 does not match the register file")

    if record.get("approved") is not False:
        semantic_errors.append("approved must remain false in an intake record")
    if record.get("protocolDecisionFrozen") is not False:
        semantic_errors.append("protocolDecisionFrozen must remain false in an intake record")
    if record.get("formalHostRunAllowed") is not False:
        semantic_errors.append("formalHostRunAllowed must remain false in an intake record")
    if record.get("recordStatus") != "OPEN_FOR_REVIEW":
        semantic_errors.append("recordStatus must remain OPEN_FOR_REVIEW")

    decisions = record.get("decisions", {})
    if not isinstance(decisions, dict):
        decisions = {}

    common_ids = ("D1", "D4", "D5", "D6", "D8", "D9")
    for decision_id in common_ids:
        decision = decisions.get(decision_id, {})
        prefix = "decisions." + decision_id
        if not isinstance(decision, dict):
            semantic_errors.append(prefix + " must be an object")
            continue
        _select_error(decision, prefix, semantic_errors)
        _metadata_errors(decision, prefix, semantic_errors)

    d1 = decisions.get("D1", {})
    d1_choice = d1.get("selectedOption") if isinstance(d1, dict) else None

    d2 = decisions.get("D2", {})
    if isinstance(d2, dict):
        _select_error(d2, "decisions.D2", semantic_errors)
        _metadata_errors(d2, "decisions.D2", semantic_errors)
        profiles = d2.get("operationProfiles")
        if not isinstance(profiles, list) or not profiles:
            semantic_errors.append("decisions.D2.operationProfiles must define the selected retry/deadline profile")
        else:
            classes = []
            rtos = []
            for index, profile in enumerate(profiles):
                if not isinstance(profile, dict):
                    semantic_errors.append("decisions.D2.operationProfiles[%d] must be an object" % index)
                    continue
                operation_class = profile.get("operationClass")
                if not _nonblank(operation_class):
                    semantic_errors.append("decisions.D2.operationProfiles[%d].operationClass is required" % index)
                else:
                    classes.append(operation_class)
                if not isinstance(profile.get("rtoNs"), str) or not profile["rtoNs"].isdigit():
                    semantic_errors.append("decisions.D2.operationProfiles[%d].rtoNs must be an integer string" % index)
                else:
                    rtos.append(profile["rtoNs"])
                if not isinstance(profile.get("maxAttempts"), int) or isinstance(profile.get("maxAttempts"), bool) or profile["maxAttempts"] < 1:
                    semantic_errors.append("decisions.D2.operationProfiles[%d].maxAttempts must be a positive integer" % index)
            if len(classes) != len(set(classes)):
                semantic_errors.append("decisions.D2.operationProfiles must not duplicate operationClass")
            if d2.get("selectedOption") == "UNIFIED_RTO_PROFILE" and len(set(rtos)) > 1:
                semantic_errors.append("UNIFIED_RTO_PROFILE requires one common rtoNs across operation profiles")

    d3 = decisions.get("D3", {})
    if isinstance(d3, dict):
        _select_error(d3, "decisions.D3", semantic_errors)
        _metadata_errors(d3, "decisions.D3", semantic_errors)
        if not _nonblank(d3.get("runtimeDomain")):
            semantic_errors.append("decisions.D3.runtimeDomain is required")
        if d3.get("selectedOption") == "A":
            for field in ("dispatchLagBoundNs", "successfulCompletionBoundNs"):
                value = d3.get(field)
                if not isinstance(value, str) or not value.isdigit():
                    semantic_errors.append("decisions.D3.%s is required for a hard-bound decision" % field)
    d3_choice = d3.get("selectedOption") if isinstance(d3, dict) else None
    if d1_choice == "A" and d3_choice != "A":
        semantic_errors.append("D1=A conditional deterministic qualification requires D3=A hard runtime bounds")
    elif d1_choice == "B" and d3_choice != "B":
        semantic_errors.append("D1=B statistical qualification requires D3=B measured runtime profile")

    d7 = decisions.get("D7", {})
    if isinstance(d7, dict):
        _metadata_errors(d7, "decisions.D7", semantic_errors)
        expected_applicability = None
        if d1_choice == "A":
            expected_applicability = "NOT_APPLICABLE"
        elif d1_choice in ("B", "C"):
            expected_applicability = "APPLICABLE"
        if expected_applicability is None:
            semantic_errors.append("decisions.D7 cannot be resolved until D1 is selected")
        elif d7.get("applicability") != expected_applicability:
            semantic_errors.append("decisions.D7.applicability must be %s for D1=%s" % (expected_applicability, d1_choice))
        elif expected_applicability == "APPLICABLE":
            for field in ("targetSuccessProbability", "familyWiseConfidence"):
                value = d7.get(field)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 < value <= 1:
                    semantic_errors.append("decisions.D7.%s must be in (0, 1]" % field)
            for field in ("claimCountM", "plannedBlocksPerClaim"):
                value = d7.get(field)
                if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                    semantic_errors.append("decisions.D7.%s must be a positive integer" % field)
            value = d7.get("retryTransitionsPerBlock")
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                semantic_errors.append("decisions.D7.retryTransitionsPerBlock must be a nonnegative integer")
            if not _nonblank(d7.get("independentUnitDefinition")):
                semantic_errors.append("decisions.D7.independentUnitDefinition is required")
        else:
            unused_fields = ("targetSuccessProbability", "familyWiseConfidence", "claimCountM",
                             "independentUnitDefinition", "retryTransitionsPerBlock", "plannedBlocksPerClaim")
            if any(d7.get(field) is not None for field in unused_fields):
                semantic_errors.append("D7 statistical parameters must be null when D7 is NOT_APPLICABLE")

    for decision_id in ("D8",):
        decision = decisions.get(decision_id, {})
        if (isinstance(decision, dict) and decision.get("selectedOption") == "A" and
                isinstance(d7, dict) and d7.get("applicability") == "APPLICABLE"):
            transitions = d7.get("retryTransitionsPerBlock")
            if not isinstance(transitions, int) or isinstance(transitions, bool) or transitions < 8:
                semantic_errors.append("D8=A requires at least 8 D7 retry transitions per block for the A=9 worst path")

    d10 = decisions.get("D10", {})
    if isinstance(d10, dict):
        selected = d10.get("selectedOptions")
        if not isinstance(selected, list) or not selected:
            semantic_errors.append("decisions.D10.selectedOptions must select at least one mechanism")
        _metadata_errors(d10, "decisions.D10", semantic_errors)
        for field in ("trustRootAndAuthority", "revocationAndRotationPolicy", "implementationProvenancePolicy"):
            if not _nonblank(d10.get(field)):
                semantic_errors.append("decisions.D10.%s is required" % field)

    d11 = decisions.get("D11", {})
    d11_axis_names = (
        "attemptRetirement", "receiveProcessingAdmission", "terminalLinearization",
        "rtoRetirementEndpoint", "operationDeadlineEndpoint", "rmaxEndpoint",
        "serverStateConsistency", "finishReadLatchRelation",
    )
    if isinstance(d11, dict):
        if not _nonblank(d11.get("recordedBy")):
            semantic_errors.append("decisions.D11.recordedBy is required")
        if not _valid_utc(d11.get("recordedAtUtc")):
            semantic_errors.append("decisions.D11.recordedAtUtc must be a real UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
        for axis_name in d11_axis_names:
            axis = d11.get(axis_name, {})
            prefix = "decisions.D11." + axis_name
            if not isinstance(axis, dict):
                semantic_errors.append(prefix + " must be an object")
                continue
            _select_error(axis, prefix, semantic_errors)
            if not _nonblank(axis.get("rationale")):
                semantic_errors.append(prefix + ".rationale is required")
            if not _has_evidence(axis.get("evidenceRefs")):
                semantic_errors.append(prefix + ".evidenceRefs must contain at least one nonblank reference")
        receive = d11.get("receiveProcessingAdmission", {})
        if isinstance(receive, dict):
            if receive.get("selectedOption") == "C_RECEIVE_PLUS_EXECUTION_RESERVE":
                reserve = receive.get("executionReserveNs")
                if not isinstance(reserve, str) or not reserve.isdigit() or int(reserve) <= 0:
                    semantic_errors.append("D11 receive executionReserveNs must be a positive integer string for option C")
                if not _nonblank(receive.get("reserveEvidenceRef")):
                    semantic_errors.append("D11 option C requires reserveEvidenceRef")
            elif receive.get("selectedOption") == "NO_ADDITIONAL_RESERVE":
                if receive.get("executionReserveNs") is not None or receive.get("reserveEvidenceRef") is not None:
                    semantic_errors.append("NO_ADDITIONAL_RESERVE requires executionReserveNs and reserveEvidenceRef to be null")
        terminal = d11.get("terminalLinearization", {})
        if (d1_choice == "A" and isinstance(terminal, dict) and
                terminal.get("selectedOption") == "L2_ATOMIC_TERMINAL_LATCH"):
            latch_reserve = d3.get("semanticToLatchReserveBoundNs") if isinstance(d3, dict) else None
            if not isinstance(latch_reserve, str) or not latch_reserve.isdigit():
                semantic_errors.append("D1=A with D11 L2 requires a registered D3.semanticToLatchReserveBoundNs")

    result_errors = sorted(set(schema_errors + semantic_errors))
    return {
        "schemaValid": not schema_errors,
        "completeForIndependentReview": not result_errors,
        "errors": result_errors,
        "decisionSelectionsMadeByThisTool": False,
        "approved": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "notAReleaseManifest": True,
        "notAnApproval": True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INTAKE))
    parser.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    args = parser.parse_args(argv)
    try:
        with open(args.input, "r", encoding="utf-8") as stream:
            record = json.load(stream)
        with open(args.schema, "r", encoding="utf-8") as stream:
            schema = json.load(stream)
        register_ref = record.get("sourceDecisionRegister", {}).get("path")
        register_path = REPO_ROOT / register_ref if register_ref else None
        result = audit_intake(record, schema, register_path)
    except Exception as exc:
        result = {
            "schemaValid": False,
            "completeForIndependentReview": False,
            "errors": ["%s: %s" % (type(exc).__name__, exc)],
            "decisionSelectionsMadeByThisTool": False,
            "approved": False,
            "protocolDecisionFrozen": False,
            "formalHostRunAllowed": False,
            "notAReleaseManifest": True,
            "notAnApproval": True,
        }
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["completeForIndependentReview"] else 1


if __name__ == "__main__":
    sys.exit(main())
