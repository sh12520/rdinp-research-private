#!/usr/bin/env python3
"""Reconcile planned operation/block keys against externally pinned claims.

Candidate accounting utility only. It verifies an exact frozen claim registry,
plan/registry equality, and builder claim-input digests. It never computes a
statistical bound or grants host qualification; all input pins are external.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


PLAN_KEYS = set([
    "$schema", "planVersion", "planStatus", "protocolVersion",
    "preregistrationSha256", "claimRegistrySha256", "timingProfileSha256",
    "operationInventorySha256", "claims",
])
CLAIM_KEYS = set([
    "claimId", "operationClassId", "runtimeStratumId", "claimMetric",
    "initiator", "rtoNs", "maxRetryDispatchLagNs",
    "maxSuccessfulResponseLatencyNs", "strictA9MarginNs",
    "minimumRetryTransitions", "allowedTerminalSemantics", "independentBlockIds",
])
PLAN_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
CLAIM_REGISTRY_SCHEMA = "https://rdinp.example/schemas/v3b0-registered-claim-registry-candidate-v1.schema.json"
PLAN_VERSION = "rdinp-v3b0-operation-block-plan-v1"
CLAIM_REGISTRY_VERSION = "rdinp-v3b0-registered-claim-registry-v1"
PROTOCOL_VERSION = "v3b0q-qualification-v3"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DECIMAL_RE = re.compile(r"^(0|[1-9][0-9]{0,19})$")
TERMINAL_SEMANTIC_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
OPERATION_CLASSES = set([
    "certificate_start", "probe", "lifecycle_observe", "trial_finish",
    "matrix_finish", "finalize_begin", "finalize_sample", "finalize_commit",
    "candidate_get", "transfer_chunk", "candidate_received", "candidate_activate",
])
CLAIM_METRICS = set(["JOINT_D_AND_RMAX", "RETRY_DISPATCH_LAG", "SUCCESSFUL_RESPONSE_LATENCY"])
CLAIM_REGISTRY_KEYS = set(["$schema", "registryVersion", "registryStatus", "protocolVersion",
                           "sourcePreregistrationSha256", "claims"])
KEY_FIELDS = ("claimId", "runtimeStratumId", "independentBlockId")
WRAPPER_KEYS = set(["plannedKey", "evaluation"])
EVALUATION_KEYS = set([
    "evaluable", "errors", "blockRecord", "blockEvaluation", "manifestVerification",
    "operationReduction", "endpointJoin", "rawEventContentCrossChecked",
    "claimInputSha256", "claimRegistrySha256", "hostEvidenceQualified", "scope",
])


class AggregationError(ValueError):
    pass


def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def claim_input_sha256(claim):
    """Hash the exact JSON value supplied to the block evaluator canonically."""
    raw = json.dumps(claim, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return sha256_bytes(raw)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise AggregationError("duplicate JSON key: %s" % key)
        result[key] = value
    return result


def _reject_constant(value):
    raise AggregationError("non-standard JSON constant: %s" % value)


def _decode_json(raw, description):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, TypeError) as error:
        raise AggregationError("invalid %s: %s" % (description, error))


def _is_sha(value):
    return isinstance(value, str) and SHA256_RE.match(value) is not None


def _validate_plan(plan):
    errors = []
    if not isinstance(plan, dict) or set(plan) != PLAN_KEYS:
        return ["plan root must use the exact closed v1 property set"]
    if plan.get("$schema") != PLAN_SCHEMA:
        errors.append("plan $schema mismatch")
    if plan.get("planVersion") != PLAN_VERSION:
        errors.append("unsupported planVersion")
    if plan.get("planStatus") != "FROZEN":
        errors.append("planStatus must be FROZEN")
    if plan.get("protocolVersion") != PROTOCOL_VERSION:
        errors.append("protocolVersion mismatch")
    for name in ("preregistrationSha256", "claimRegistrySha256", "timingProfileSha256",
                 "operationInventorySha256"):
        if not _is_sha(plan.get(name)):
            errors.append("%s must be lowercase SHA-256" % name)
    claims = plan.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("claims must be a non-empty array")
        return errors
    seen_claims = set()
    seen_keys = set()
    for index, claim in enumerate(claims):
        prefix = "claims[%d]" % index
        if not isinstance(claim, dict) or set(claim) != CLAIM_KEYS:
            errors.append("%s must use the exact closed claim property set" % prefix)
            continue
        for name in ("claimId", "runtimeStratumId"):
            value = claim.get(name)
            if not isinstance(value, str) or not value or len(value) > (160 if name == "claimId" else 96):
                errors.append("%s.%s is invalid" % (prefix, name))
        claim_id = claim.get("claimId")
        if isinstance(claim_id, str):
            if claim_id in seen_claims:
                errors.append("duplicate claimId: %s" % claim_id)
            seen_claims.add(claim_id)
        if not isinstance(claim.get("operationClassId"), str) or claim["operationClassId"] not in OPERATION_CLASSES:
            errors.append("%s.operationClassId is unsupported" % prefix)
        if not isinstance(claim.get("claimMetric"), str) or claim["claimMetric"] not in CLAIM_METRICS:
            errors.append("%s.claimMetric is unsupported" % prefix)
        if not isinstance(claim.get("initiator"), str) or claim["initiator"] not in ("CLIENT", "SERVER"):
            errors.append("%s.initiator is invalid" % prefix)
        for name in ("rtoNs", "maxRetryDispatchLagNs", "maxSuccessfulResponseLatencyNs", "strictA9MarginNs"):
            if not isinstance(claim.get(name), str) or DECIMAL_RE.match(claim[name]) is None:
                errors.append("%s.%s must be canonical decimal nanoseconds" % (prefix, name))
        if all(isinstance(claim.get(name), str) and DECIMAL_RE.match(claim[name]) is not None
               for name in ("rtoNs", "maxRetryDispatchLagNs", "maxSuccessfulResponseLatencyNs",
                            "strictA9MarginNs")):
            rto_ns = int(claim["rtoNs"])
            dispatch_cap_ns = int(claim["maxRetryDispatchLagNs"])
            response_cap_ns = int(claim["maxSuccessfulResponseLatencyNs"])
            declared_margin_ns = int(claim["strictA9MarginNs"])
            expected_margin_ns = rto_ns - 8 * dispatch_cap_ns - response_cap_ns
            if expected_margin_ns <= 0:
                errors.append("%s violates strict A=9 feasibility: RTO must exceed 8D+Rmax" % prefix)
            elif declared_margin_ns != expected_margin_ns:
                errors.append("%s.strictA9MarginNs does not equal RTO-8D-Rmax" % prefix)
        transitions = claim.get("minimumRetryTransitions")
        if type(transitions) is not int or transitions < 0 or transitions > 8:
            errors.append("%s.minimumRetryTransitions must be an integer from 0 to 8" % prefix)
        elif claim.get("claimMetric") in ("JOINT_D_AND_RMAX", "RETRY_DISPATCH_LAG") and transitions < 1:
            errors.append("%s requires at least one retry transition for a D claim" % prefix)
        allowed_semantics = claim.get("allowedTerminalSemantics")
        if (not isinstance(allowed_semantics, list) or not allowed_semantics or
                any(not isinstance(item, str) or TERMINAL_SEMANTIC_RE.match(item) is None
                    for item in allowed_semantics)):
            errors.append("%s.allowedTerminalSemantics must be a non-empty array of valid terminal semantic IDs" % prefix)
        elif len(set(allowed_semantics)) != len(allowed_semantics):
            errors.append("%s.allowedTerminalSemantics contains duplicates" % prefix)
        block_ids = claim.get("independentBlockIds")
        if not isinstance(block_ids, list) or not block_ids:
            errors.append("%s.independentBlockIds must be non-empty" % prefix)
            continue
        if any(not isinstance(item, str) or not item or len(item) > 128 for item in block_ids):
            errors.append("%s.independentBlockIds contains an invalid identifier" % prefix)
            continue
        if len(set(block_ids)) != len(block_ids):
            errors.append("%s.independentBlockIds contains duplicates" % prefix)
        stratum = claim.get("runtimeStratumId")
        for block_id in block_ids:
            key = (claim_id, stratum, block_id)
            if key in seen_keys:
                errors.append("duplicate expected claim/stratum/block key: %r" % (key,))
            seen_keys.add(key)
    return errors


def _validate_claim_registry(registry):
    if not isinstance(registry, dict) or set(registry) != CLAIM_REGISTRY_KEYS:
        return ["claim registry root must use the exact closed property set"]
    errors = []
    if registry.get("$schema") != CLAIM_REGISTRY_SCHEMA:
        errors.append("claim registry $schema mismatch")
    if registry.get("registryVersion") != CLAIM_REGISTRY_VERSION:
        errors.append("unsupported claim registry version")
    if registry.get("registryStatus") != "FROZEN":
        errors.append("claim registry status must be FROZEN")
    if registry.get("protocolVersion") != PROTOCOL_VERSION:
        errors.append("claim registry protocolVersion mismatch")
    if not _is_sha(registry.get("sourcePreregistrationSha256")):
        errors.append("claim registry sourcePreregistrationSha256 must be lowercase SHA-256")
    claims = registry.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("claim registry claims must be a non-empty array")
        return errors
    # Reuse the plan validator for the closed claim shape, enums, decimal values,
    # uniqueness rules, and retry-transition constraints.
    synthetic_plan = {
        "$schema": PLAN_SCHEMA,
        "planVersion": PLAN_VERSION,
        "planStatus": "FROZEN",
        "protocolVersion": PROTOCOL_VERSION,
        "preregistrationSha256": registry.get("sourcePreregistrationSha256", "0" * 64),
        "claimRegistrySha256": "0" * 64,
        "timingProfileSha256": "0" * 64,
        "operationInventorySha256": "0" * 64,
        "claims": claims,
    }
    errors.extend(_validate_plan(synthetic_plan))
    return errors


def _plan_index(plan):
    index = {}
    claims = {}
    for claim in plan["claims"]:
        claims[claim["claimId"]] = claim
        for block_id in claim["independentBlockIds"]:
            key = (claim["claimId"], claim["runtimeStratumId"], block_id)
            index[key] = claim
    return index


def _key_from_wrapper(wrapper):
    if not isinstance(wrapper, dict) or set(wrapper) != WRAPPER_KEYS:
        raise AggregationError("each JSONL row must use the exact plannedKey/evaluation property set")
    key_object = wrapper.get("plannedKey")
    if not isinstance(key_object, dict) or set(key_object) != set(KEY_FIELDS):
        raise AggregationError("each evaluation must contain exact plannedKey fields")
    values = tuple(key_object.get(field) for field in KEY_FIELDS)
    if any(not isinstance(value, str) or not value for value in values):
        raise AggregationError("plannedKey fields must be non-empty strings")
    # Internal tuple order matches the plan index: claim, stratum, block.
    return values


def _evaluation_outcome(wrapper, claim, plan, independent_block_id):
    evaluation = wrapper.get("evaluation")
    if not isinstance(evaluation, dict) or set(evaluation) != EVALUATION_KEYS:
        return "UNEVALUABLE", ["evaluation must use the exact block-builder result property set"]
    if evaluation.get("evaluable") is not True:
        return "UNEVALUABLE", ["block builder did not produce an evaluable block"]
    record = evaluation.get("blockRecord")
    block_evaluation = evaluation.get("blockEvaluation")
    if not isinstance(record, dict) or not isinstance(block_evaluation, dict):
        return "UNEVALUABLE", ["block record or block evaluation is absent"]
    expected_record = {
        "claimId": claim["claimId"],
        "runtimeStratumId": claim["runtimeStratumId"],
        "independentBlockId": independent_block_id,
        "operationClassId": claim["operationClassId"],
        "claimMetric": claim["claimMetric"],
        "initiator": claim["initiator"],
        "preregistrationSha256": plan["preregistrationSha256"],
        "timingProfileSha256": plan["timingProfileSha256"],
        "operationInventorySha256": plan["operationInventorySha256"],
    }
    for field, value in expected_record.items():
        if record.get(field) != value:
            return "IDENTITY_OR_BINDING_MISMATCH", ["blockRecord.%s does not match frozen plan" % field]
    if block_evaluation.get("evaluable") is not True or type(block_evaluation.get("claimPass")) is not bool:
        return "UNEVALUABLE", ["blockEvaluation is incomplete"]
    if evaluation.get("rawEventContentCrossChecked") is not True:
        return "EVIDENCE_INCOMPLETE", ["raw event content is not cross-checked"]
    manifest = evaluation.get("manifestVerification")
    if (not isinstance(manifest, dict) or manifest.get("valid") is not True or
            not _is_sha(manifest.get("manifestSha256"))):
        return "EVIDENCE_INCOMPLETE", ["verified evidence manifest is absent or invalid"]
    if (manifest.get("runIdentityMatched") is not True or
            manifest.get("sourceBindingsMatched") is not True):
        return "EVIDENCE_INCOMPLETE", ["manifest run identity or source bindings are not verified"]
    if evaluation.get("claimRegistrySha256") != plan["claimRegistrySha256"]:
        return "CLAIM_BINDING_MISSING", ["block builder registry digest does not match the independently pinned frozen registry"]
    try:
        expected_claim_digest = claim_input_sha256(claim)
    except (TypeError, ValueError):
        return "CLAIM_BINDING_MISSING", ["registered claim cannot be canonically encoded"]
    if evaluation.get("claimInputSha256") != expected_claim_digest:
        return "CLAIM_BINDING_MISSING", ["block evaluator input digest does not match the independently resolved registered claim"]
    if block_evaluation["claimPass"]:
        return "PASS", []
    return "VIOLATION", list(block_evaluation.get("violations", [])) or ["registered block claim failed"]


def _result_base(valid, errors, plan_sha, evaluations_sha, claim_registry_sha):
    return {
        "study": "RDINP V3-B0 planned operation/block key-set reconciliation candidate",
        "version": "operation-block-plan-aggregation-v2",
        "valid": bool(valid),
        "errors": list(errors),
        "inputBindings": {"planSha256": plan_sha, "evaluationsSha256": evaluations_sha,
                           "claimRegistrySha256": claim_registry_sha},
        "claimRegistryContentMatched": False,
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
        "scope": "Frozen registry content matching and exact key-set accounting only; no statistical bound, network attribution, execution attestation, or host qualification.",
    }


def aggregate_bytes(plan_raw, expected_plan_sha256, evaluations_raw, expected_evaluations_sha256,
                    claim_registry_raw, expected_claim_registry_sha256):
    plan_sha = sha256_bytes(plan_raw)
    evaluations_sha = sha256_bytes(evaluations_raw)
    claim_registry_sha = sha256_bytes(claim_registry_raw)
    initial_errors = []
    for name, actual, expected in (("plan", plan_sha, expected_plan_sha256),
                                   ("evaluations", evaluations_sha, expected_evaluations_sha256),
                                   ("claim registry", claim_registry_sha,
                                    expected_claim_registry_sha256)):
        if not _is_sha(expected):
            initial_errors.append("expected %s SHA-256 argument is invalid" % name)
        elif actual != expected:
            initial_errors.append("%s exact-byte SHA-256 mismatch" % name)
    if initial_errors:
        return _result_base(False, initial_errors, plan_sha, evaluations_sha, claim_registry_sha)
    try:
        plan = _decode_json(plan_raw, "plan JSON")
    except AggregationError as error:
        return _result_base(False, [str(error)], plan_sha, evaluations_sha, claim_registry_sha)
    plan_errors = _validate_plan(plan)
    if plan_errors:
        return _result_base(False, plan_errors, plan_sha, evaluations_sha, claim_registry_sha)
    try:
        registry = _decode_json(claim_registry_raw, "frozen claim registry JSON")
    except AggregationError as error:
        return _result_base(False, [str(error)], plan_sha, evaluations_sha, claim_registry_sha)
    registry_errors = _validate_claim_registry(registry)
    if registry_errors:
        return _result_base(False, registry_errors, plan_sha, evaluations_sha, claim_registry_sha)
    if plan["claimRegistrySha256"] != claim_registry_sha:
        return _result_base(False, ["plan claimRegistrySha256 does not match exact frozen claim-registry bytes"],
                            plan_sha, evaluations_sha, claim_registry_sha)
    if plan["preregistrationSha256"] != registry["sourcePreregistrationSha256"]:
        return _result_base(False, ["claim registry sourcePreregistrationSha256 does not match the pinned source preregistration in the plan"],
                            plan_sha, evaluations_sha, claim_registry_sha)
    plan_claims = dict((claim["claimId"], claim) for claim in plan["claims"])
    registry_claims = dict((claim["claimId"], claim) for claim in registry["claims"])
    if set(plan_claims) != set(registry_claims) or any(
            plan_claims.get(claim_id) != registry_claims.get(claim_id)
            for claim_id in set(plan_claims) | set(registry_claims)):
        return _result_base(False, ["plan claims do not exactly match the externally hash-bound frozen claim registry"],
                            plan_sha, evaluations_sha, claim_registry_sha)
    expected = _plan_index(plan)
    try:
        text = evaluations_raw.decode("utf-8")
        if not text or not text.endswith("\n"):
            raise AggregationError("evaluations JSONL must be non-empty and end with LF")
        wrappers = []
        for number, line in enumerate(text[:-1].split("\n"), 1):
            if not line:
                raise AggregationError("blank evaluation line at %d" % number)
            wrappers.append(_decode_json(line.encode("utf-8"), "evaluation line %d" % number))
    except (UnicodeDecodeError, AggregationError) as error:
        return _result_base(False, [str(error)], plan_sha, evaluations_sha, claim_registry_sha)

    grouped = {}
    unexpected = []
    row_errors = []
    for index, wrapper in enumerate(wrappers):
        try:
            key = _key_from_wrapper(wrapper)
        except AggregationError as error:
            row_errors.append("line %d: %s" % (index + 1, error))
            continue
        if key not in expected:
            unexpected.append({"claimId": key[0], "runtimeStratumId": key[1], "independentBlockId": key[2]})
            continue
        grouped.setdefault(key, []).append(wrapper)

    key_results = []
    counts = {name: 0 for name in ("PASS", "VIOLATION", "MISSING", "DUPLICATE", "UNEVALUABLE",
                                   "EVIDENCE_INCOMPLETE", "CLAIM_BINDING_MISSING", "IDENTITY_OR_BINDING_MISMATCH")}
    for key in sorted(expected):
        entries = grouped.get(key, [])
        if len(entries) == 0:
            outcome, errors = "MISSING", ["no evaluation exists for frozen plan key"]
        elif len(entries) > 1:
            outcome, errors = "DUPLICATE", ["multiple evaluations exist for frozen plan key"]
        else:
            outcome, errors = _evaluation_outcome(entries[0], expected[key], plan, key[2])
        counts[outcome] = counts.get(outcome, 0) + 1
        key_results.append({
            "claimId": key[0], "runtimeStratumId": key[1], "independentBlockId": key[2],
            "outcome": outcome, "errors": errors,
        })
    complete = (not unexpected and not row_errors and counts["MISSING"] == 0 and counts["DUPLICATE"] == 0
                and counts["UNEVALUABLE"] == 0 and counts["EVIDENCE_INCOMPLETE"] == 0
                and counts["CLAIM_BINDING_MISSING"] == 0 and counts["IDENTITY_OR_BINDING_MISMATCH"] == 0)
    result = _result_base(not row_errors, row_errors, plan_sha, evaluations_sha, claim_registry_sha)
    result.update({
        "planStatus": plan["planStatus"],
        "claimRegistryContentMatched": True,
        "expectedKeyCount": len(expected),
        "evaluationRowCount": len(wrappers),
        "unexpectedKeyCount": len(unexpected),
        "unexpectedKeys": unexpected,
        "outcomeCounts": counts,
        "expectedKeys": key_results,
        "allExpectedKeysAccountedExactlyOnce": counts["MISSING"] == 0 and counts["DUPLICATE"] == 0,
        "analysisEligible": complete,
        "allRegisteredBlockClaimsPass": complete and counts["VIOLATION"] == 0,
        "hostEvidenceQualified": False,
        "statisticalQualificationComputed": False,
    })
    if unexpected:
        result["errors"].append("evaluation ledger contains keys absent from frozen plan")
        result["valid"] = False
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--evaluations-jsonl", required=True)
    parser.add_argument("--expected-evaluations-sha256", required=True)
    parser.add_argument("--claim-registry", required=True,
                        help="Exact frozen machine-readable claim registry JSON")
    parser.add_argument("--expected-claim-registry-sha256", required=True,
                        help="SHA-256 obtained independently from the freeze ledger")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    plan_raw = Path(args.plan).read_bytes()
    evaluations_raw = Path(args.evaluations_jsonl).read_bytes()
    claim_registry_raw = Path(args.claim_registry).read_bytes()
    result = aggregate_bytes(plan_raw, args.expected_plan_sha256,
                             evaluations_raw, args.expected_evaluations_sha256,
                             claim_registry_raw, args.expected_claim_registry_sha256)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": result["valid"], "analysisEligible": result.get("analysisEligible", False),
                      "expectedKeyCount": result.get("expectedKeyCount", 0),
                      "hostEvidenceQualified": False, "output": str(output)}, sort_keys=True))
    return 0 if result["valid"] and result.get("analysisEligible") else 1


if __name__ == "__main__":
    sys.exit(main())
