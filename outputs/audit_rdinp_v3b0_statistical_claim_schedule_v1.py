#!/usr/bin/env python3
"""Read-only D7 claim-schedule consistency audit for RDINP V3-B0.

The tool never edits owner input and cannot approve, freeze, or authorize a
formal host run. It verifies that D7's family-wise claim count M can be
reconstructed from an explicit operation/stratum/metric schedule.
Compatible with Python 3.6+.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from rdinp_v3b0_statistical_math import PPM, minimum_n_zero_fail

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_SCHEDULE = HERE / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.json"
DEFAULT_SCHEMA = HERE / "rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json"
DEFAULT_INTAKE = HERE / "rdinp-v3b0-owner-decision-intake-v2-20260924.json"
DEFAULT_INVENTORY = HERE / "rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json"
DEFAULT_STATISTICAL_MATH = HERE / "rdinp_v3b0_statistical_math.py"


def _read_json(path):
    with open(str(path), "r", encoding="utf-8") as stream:
        return json.load(stream)


def _sha256(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def _integer(value, minimum=0):
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _probability_ppm(value, name, errors):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        errors.append("D7.%s must be numeric for sample-size arithmetic" % name)
        return None
    try:
        scaled = Decimal(str(value)) * PPM
    except (InvalidOperation, ValueError):
        errors.append("D7.%s cannot be converted to integer ppm" % name)
        return None
    if scaled != scaled.to_integral_value():
        errors.append("D7.%s must be exactly representable in integer ppm" % name)
        return None
    result = int(scaled)
    if result < 1 or result >= PPM:
        errors.append("D7.%s must be in (0, 1) for finite sample-size arithmetic" % name)
        return None
    return result


def _cell_key(operation_class_id, stratum_id, metric):
    return (operation_class_id, stratum_id, metric)


def _resolve_ref(schema, ref):
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise ValueError("only local JSON Schema references are supported: %r" % (ref,))
    value = schema
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[token]
    return value


def _schema_errors(value, definition, root_schema, pointer=""):
    """Validate the closed subset of Draft 2020-12 used by this schema.

    This deliberately uses only the Python standard library, so the audit can
    run on the qualification host without installing a validator package.
    """
    errors = []
    if "$ref" in definition:
        try:
            target = _resolve_ref(root_schema, definition["$ref"])
        except (KeyError, ValueError) as exc:
            return ["schema %s: invalid local $ref: %s" % (pointer or "<root>", exc)]
        return _schema_errors(value, target, root_schema, pointer)

    if "anyOf" in definition:
        alternatives = []
        for alternative in definition["anyOf"]:
            alternative_errors = _schema_errors(value, alternative, root_schema, pointer)
            if not alternative_errors:
                return []
            alternatives.append(alternative_errors)
        return ["schema %s: value does not match any allowed alternative" % (pointer or "<root>")]

    const_value = definition.get("const")
    const_matches = value == const_value
    if isinstance(value, bool) or isinstance(const_value, bool):
        const_matches = type(value) is type(const_value) and value == const_value
    if "const" in definition and not const_matches:
        errors.append("schema %s: value must equal %r" % (pointer or "<root>", definition["const"]))
    if "enum" in definition and value not in definition["enum"]:
        errors.append("schema %s: value must be one of %r" % (pointer or "<root>", definition["enum"]))

    expected_type = definition.get("type")
    if expected_type is not None:
        accepted_types = expected_type if isinstance(expected_type, list) else [expected_type]
        type_matches = False
        for accepted in accepted_types:
            if accepted == "object" and isinstance(value, dict):
                type_matches = True
            elif accepted == "array" and isinstance(value, list):
                type_matches = True
            elif accepted == "string" and isinstance(value, str):
                type_matches = True
            elif accepted == "null" and value is None:
                type_matches = True
            elif accepted == "integer" and isinstance(value, int) and not isinstance(value, bool):
                type_matches = True
            elif accepted == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
                type_matches = True
        if not type_matches:
            errors.append("schema %s: expected type %r" % (pointer or "<root>", expected_type))
            return errors

    if isinstance(value, dict):
        for required in definition.get("required", []):
            if required not in value:
                errors.append("schema %s: required property %r is missing" % (pointer or "<root>", required))
        properties = definition.get("properties", {})
        if definition.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append("schema %s: additional property %r is not allowed" % (pointer or "<root>", key))
        for key, child_schema in properties.items():
            if key in value:
                child_pointer = pointer + "/" + str(key)
                errors.extend(_schema_errors(value[key], child_schema, root_schema, child_pointer))

    if isinstance(value, list):
        minimum = definition.get("minItems")
        if minimum is not None and len(value) < minimum:
            errors.append("schema %s: array has fewer than %d items" % (pointer or "<root>", minimum))
        if definition.get("uniqueItems") is True:
            canonical = [json.dumps(item, sort_keys=True, separators=(",", ":")) for item in value]
            if len(canonical) != len(set(canonical)):
                errors.append("schema %s: array items must be unique" % (pointer or "<root>"))
        item_schema = definition.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                errors.extend(_schema_errors(item, item_schema, root_schema,
                                             pointer + "/" + str(index)))

    if isinstance(value, str):
        minimum = definition.get("minLength")
        if minimum is not None and len(value) < minimum:
            errors.append("schema %s: string is shorter than %d characters" % (pointer or "<root>", minimum))
        pattern = definition.get("pattern")
        if pattern is not None and re.search(pattern, value) is None:
            errors.append("schema %s: string does not match the required pattern" % (pointer or "<root>"))
    return errors


def audit_schedule(schedule, schema, intake, inventory,
                   schedule_path=None, intake_path=None, inventory_path=None,
                   statistical_math_path=None):
    """Audit a schedule without mutating any input record."""
    errors = []
    try:
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            errors.append("schema validation failed: unexpected schema dialect")
        errors.extend(_schema_errors(schedule, schema, schema))
    except Exception as exc:
        errors.append("schema validation failed: %s: %s" % (type(exc).__name__, exc))

    source_inputs = schedule.get("sourceInputs", {}) if isinstance(schedule, dict) else {}
    for key, path in (("intakeSha256", intake_path), ("inventorySha256", inventory_path),
                      ("statisticalMathSha256", statistical_math_path)):
        if path is None:
            continue
        try:
            actual = _sha256(path)
        except OSError as exc:
            errors.append("cannot hash %s: %s" % (key, exc))
            continue
        if source_inputs.get(key) != actual:
            errors.append("sourceInputs.%s does not match the supplied file" % key)

    if not isinstance(intake, dict) or not isinstance(inventory, dict) or not isinstance(schedule, dict):
        errors.append("schedule, intake, and inventory must be JSON objects")
        return _result(errors, None, None, [], [], False)

    if schedule.get("approved") is not False:
        errors.append("approved must remain false")
    if schedule.get("protocolDecisionFrozen") is not False:
        errors.append("protocolDecisionFrozen must remain false")
    if schedule.get("formalHostRunAllowed") is not False:
        errors.append("formalHostRunAllowed must remain false")

    decisions = intake.get("decisions", {})
    d1 = decisions.get("D1", {}) if isinstance(decisions, dict) else {}
    d7 = decisions.get("D7", {}) if isinstance(decisions, dict) else {}
    d1_choice = d1.get("selectedOption") if isinstance(d1, dict) else None
    applicability = d7.get("applicability") if isinstance(d7, dict) else None

    if d1_choice not in ("A", "B", "C"):
        errors.append("D7 schedule is pending until owner selects D1")
        return _result(errors, applicability, d1_choice, [], [], False)

    if d1_choice == "A":
        if applicability != "NOT_APPLICABLE":
            errors.append("D1=A requires D7 applicability NOT_APPLICABLE")
        if (schedule.get("claimConstruction") is not None or
                schedule.get("coverageMode") is not None or
                schedule.get("runtimeDomain") is not None or
                schedule.get("strata") or schedule.get("claims") or schedule.get("excludedCells")):
            errors.append("D7=NOT_APPLICABLE requires an empty claim schedule")
        if (schedule.get("sampleSizeMethod") is not None or
                schedule.get("sampleSizeMethodEvidenceRef") is not None):
            errors.append("D7=NOT_APPLICABLE requires no sample-size method selection")
        return _result(errors, applicability, d1_choice, [], [], not errors,
                       {"method": None, "machineChecked": False, "minimumBlocksPerClaim": None,
                        "plannedBlocksPerClaim": None, "status": "NOT_APPLICABLE"})

    if applicability != "APPLICABLE":
        errors.append("D1=%s requires D7 applicability APPLICABLE" % d1_choice)

    for field in ("targetSuccessProbability", "familyWiseConfidence"):
        value = d7.get(field) if isinstance(d7, dict) else None
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 < value <= 1:
            errors.append("D7.%s must be a number in (0, 1]" % field)
    claim_count = d7.get("claimCountM") if isinstance(d7, dict) else None
    if not _integer(claim_count, 1):
        errors.append("D7.claimCountM must be a positive integer")
    if not _nonblank(d7.get("independentUnitDefinition") if isinstance(d7, dict) else None):
        errors.append("D7.independentUnitDefinition is required")
    if not _integer(d7.get("retryTransitionsPerBlock") if isinstance(d7, dict) else None, 0):
        errors.append("D7.retryTransitionsPerBlock must be a nonnegative integer")
    if not _integer(d7.get("plannedBlocksPerClaim") if isinstance(d7, dict) else None, 1):
        errors.append("D7.plannedBlocksPerClaim must be a positive integer")

    sample_method = schedule.get("sampleSizeMethod")
    method_ref = schedule.get("sampleSizeMethodEvidenceRef")
    sample_assessment = {
        "method": sample_method,
        "machineChecked": False,
        "minimumBlocksPerClaim": None,
        "plannedBlocksPerClaim": d7.get("plannedBlocksPerClaim") if isinstance(d7, dict) else None,
        "status": "NOT_ASSESSED",
    }
    if sample_method not in ("ZERO_VIOLATION_BONFERRONI_FIXED_N", "OTHER_PREREGISTERED_METHOD"):
        errors.append("sampleSizeMethod must be selected by the owner")
    elif sample_method == "ZERO_VIOLATION_BONFERRONI_FIXED_N":
        math_ref = schedule.get("sourceInputs", {}).get("statisticalMathPath")
        if method_ref != math_ref:
            errors.append("zero-violation sample-size method must reference the pinned statistical math implementation")
        p_ppm = _probability_ppm(d7.get("targetSuccessProbability") if isinstance(d7, dict) else None,
                                 "targetSuccessProbability", errors)
        confidence_ppm = _probability_ppm(d7.get("familyWiseConfidence") if isinstance(d7, dict) else None,
                                          "familyWiseConfidence", errors)
        if p_ppm is not None and confidence_ppm is not None and _integer(claim_count, 1):
            try:
                minimum_n = minimum_n_zero_fail(p_ppm, confidence_ppm, claim_count)
                sample_assessment["minimumBlocksPerClaim"] = minimum_n
                sample_assessment["machineChecked"] = True
                enough_n = _integer(d7.get("plannedBlocksPerClaim"), minimum_n)
                sample_assessment["status"] = "PASS" if enough_n else "INSUFFICIENT_N"
                if not enough_n:
                    errors.append("D7.plannedBlocksPerClaim is below the exact zero-violation Bonferroni minimum %d" % minimum_n)
            except (ValueError, OverflowError) as exc:
                sample_assessment["status"] = "CALCULATION_ERROR"
                errors.append("zero-violation sample-size calculation failed: %s" % exc)
    elif sample_method == "OTHER_PREREGISTERED_METHOD":
        if not _nonblank(method_ref):
            errors.append("OTHER_PREREGISTERED_METHOD requires a specification/evidence reference")
        else:
            sample_assessment["status"] = "OWNER_METHOD_REFERENCE_PRESENT_NOT_MACHINE_CHECKED"

    construction = schedule.get("claimConstruction")
    if construction not in ("JOINT_D_AND_RMAX", "SEPARATE_D_AND_RMAX"):
        errors.append("claimConstruction must be selected by the owner")
    mode = schedule.get("coverageMode")
    if mode not in ("FULL_COVERAGE", "EXPLICIT_EXCLUSIONS"):
        errors.append("coverageMode must be selected by the owner")
    if not _nonblank(schedule.get("runtimeDomain")):
        errors.append("runtimeDomain must define the target execution domain")

    operation_families = inventory.get("operationFamilies", [])
    if inventory.get("valid") is not True or not isinstance(operation_families, list) or not operation_families:
        errors.append("timing claim inventory must be valid and contain operationFamilies")
        operation_families = []
    operation_ids = []
    operation_by_id = {}
    for index, family in enumerate(operation_families):
        if not isinstance(family, dict) or not _nonblank(family.get("operationClassId")):
            errors.append("inventory operationFamilies[%d] has no operationClassId" % index)
            continue
        operation_id = family["operationClassId"]
        operation_ids.append(operation_id)
        operation_by_id[operation_id] = family
    if len(operation_ids) != len(set(operation_ids)):
        errors.append("inventory operationClassId values are not unique")

    strata = schedule.get("strata", [])
    if not isinstance(strata, list) or not strata:
        errors.append("at least one explicit runtime/fault stratum is required")
        strata = []
    stratum_ids = []
    for index, stratum in enumerate(strata):
        if not isinstance(stratum, dict):
            errors.append("strata[%d] must be an object" % index)
            continue
        stratum_id = stratum.get("stratumId")
        if not _nonblank(stratum_id):
            errors.append("strata[%d].stratumId is required" % index)
        else:
            stratum_ids.append(stratum_id)
    if len(stratum_ids) != len(set(stratum_ids)):
        errors.append("stratumId values must be unique")
    stratum_set = set(stratum_ids)
    operation_set = set(operation_ids)

    metrics = []
    if construction == "JOINT_D_AND_RMAX":
        metrics = ["JOINT_D_RMAX"]
    elif construction == "SEPARATE_D_AND_RMAX":
        metrics = ["D", "RMAX"]

    claims = schedule.get("claims", [])
    if not isinstance(claims, list):
        errors.append("claims must be an array")
        claims = []
    exclusions = schedule.get("excludedCells", [])
    if not isinstance(exclusions, list):
        errors.append("excludedCells must be an array")
        exclusions = []

    claimed_keys = []
    claim_ids = []
    resolved_claims = []
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            errors.append("claims[%d] must be an object" % index)
            continue
        claim_id = claim.get("claimId")
        operation_id = claim.get("operationClassId")
        stratum_id = claim.get("stratumId")
        metric = claim.get("metric")
        if _nonblank(claim_id):
            claim_ids.append(claim_id)
        if operation_id not in operation_set:
            errors.append("claims[%d] references unknown operationClassId %r" % (index, operation_id))
        if stratum_id not in stratum_set:
            errors.append("claims[%d] references unknown stratumId %r" % (index, stratum_id))
        if metric not in metrics:
            errors.append("claims[%d] metric %r is inconsistent with claimConstruction" % (index, metric))
        key = _cell_key(operation_id, stratum_id, metric)
        claimed_keys.append(key)
        family = operation_by_id.get(operation_id)
        if family is not None:
            resolved_claims.append({
                "claimId": claim_id,
                "operationClassId": operation_id,
                "stratumId": stratum_id,
                "metric": metric,
                "initiator": family.get("initiator"),
                "requestType": family.get("requestType"),
                "responseType": family.get("responseType"),
            })
    if len(claim_ids) != len(set(claim_ids)):
        errors.append("claimId values must be unique")
    if len(claimed_keys) != len(set(claimed_keys)):
        errors.append("duplicate operation/stratum/metric claim cells are not allowed")

    excluded_keys = []
    for index, exclusion in enumerate(exclusions):
        if not isinstance(exclusion, dict):
            errors.append("excludedCells[%d] must be an object" % index)
            continue
        operation_id = exclusion.get("operationClassId")
        stratum_id = exclusion.get("stratumId")
        metric = exclusion.get("metric")
        if operation_id not in operation_set:
            errors.append("excludedCells[%d] references unknown operationClassId %r" % (index, operation_id))
        if stratum_id not in stratum_set:
            errors.append("excludedCells[%d] references unknown stratumId %r" % (index, stratum_id))
        if metric not in metrics:
            errors.append("excludedCells[%d] metric %r is inconsistent with claimConstruction" % (index, metric))
        excluded_keys.append(_cell_key(operation_id, stratum_id, metric))
        if not _nonblank(exclusion.get("rationale")):
            errors.append("excludedCells[%d].rationale is required" % index)
        refs = exclusion.get("evidenceRefs")
        if not isinstance(refs, list) or not refs or not all(_nonblank(ref) for ref in refs):
            errors.append("excludedCells[%d].evidenceRefs must contain a nonblank reference" % index)
    if len(excluded_keys) != len(set(excluded_keys)):
        errors.append("duplicate excluded cells are not allowed")
    if set(claimed_keys).intersection(set(excluded_keys)):
        errors.append("a candidate cell cannot be both claimed and excluded")

    expected_keys = set()
    for operation_id in operation_ids:
        for stratum_id in stratum_ids:
            for metric in metrics:
                expected_keys.add(_cell_key(operation_id, stratum_id, metric))
    accounted_keys = set(claimed_keys).union(set(excluded_keys))
    if mode == "FULL_COVERAGE":
        if exclusions:
            errors.append("FULL_COVERAGE does not permit excludedCells")
        if set(claimed_keys) != expected_keys:
            errors.append("FULL_COVERAGE claims do not exactly cover the operation × stratum × metric universe")
    elif mode == "EXPLICIT_EXCLUSIONS" and accounted_keys != expected_keys:
        missing = sorted(expected_keys - accounted_keys)
        extra = sorted(accounted_keys - expected_keys)
        errors.append("EXPLICIT_EXCLUSIONS must partition the candidate universe; missing=%r extra=%r" % (missing, extra))

    if _integer(claim_count, 1) and len(claims) != claim_count:
        errors.append("claimCountM=%d but claims contains %d rows" % (claim_count, len(claims)))

    return _result(errors, applicability, d1_choice, resolved_claims,
                   sorted(expected_keys), not errors, sample_assessment)


def _result(errors, applicability, d1_choice, resolved_claims, expected_cells, ready,
            sample_assessment=None):
    if sample_assessment is None:
        sample_assessment = {
            "method": None,
            "machineChecked": False,
            "minimumBlocksPerClaim": None,
            "plannedBlocksPerClaim": None,
            "status": "NOT_ASSESSED",
        }
    return {
        "scheduleSchemaValid": not any(error.startswith("schema ") or error.startswith("schema validation")
                                        for error in errors),
        "statisticalScheduleReadyForIndependentReview": bool(ready),
        "d1Selection": d1_choice,
        "d7Applicability": applicability,
        "expectedCandidateCellCount": len(expected_cells),
        "observedClaimCount": len(resolved_claims),
        "sampleSizeAssessment": sample_assessment,
        "resolvedClaims": resolved_claims,
        "errors": sorted(set(errors)),
        "decisionSelectionsMadeByTool": False,
        "approved": False,
        "protocolDecisionFrozen": False,
        "formalHostRunAllowed": False,
        "notAReleaseManifest": True,
        "notAnApproval": True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schedule", default=str(DEFAULT_SCHEDULE))
    parser.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    parser.add_argument("--intake", default=str(DEFAULT_INTAKE))
    parser.add_argument("--inventory", default=str(DEFAULT_INVENTORY))
    parser.add_argument("--statistical-math", default=str(DEFAULT_STATISTICAL_MATH))
    args = parser.parse_args(argv)
    try:
        schedule_path = Path(args.schedule)
        schema_path = Path(args.schema)
        intake_path = Path(args.intake)
        inventory_path = Path(args.inventory)
        statistical_math_path = Path(args.statistical_math)
        result = audit_schedule(
            _read_json(schedule_path), _read_json(schema_path),
            _read_json(intake_path), _read_json(inventory_path),
            schedule_path, intake_path, inventory_path, statistical_math_path,
        )
    except Exception as exc:
        result = _result(["%s: %s" % (type(exc).__name__, exc)], None, None, [], [], False)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["statisticalScheduleReadyForIndependentReview"] else 1


if __name__ == "__main__":
    sys.exit(main())
