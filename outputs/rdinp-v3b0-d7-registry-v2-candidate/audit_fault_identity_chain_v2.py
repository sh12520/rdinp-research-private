#!/usr/bin/env python3
"""Candidate exact-byte D7 schedule -> registry -> plan -> evaluation identity audit.

This checks key coverage only; it cannot establish independent blocks, timing
bounds, p/c/M/N, or protocol/host qualification.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator

from audit_schedule_registry_v2 import audit_bytes, unique_object


ROOT = Path(__file__).resolve().parent
IDENTITY = ("claimId", "operationClassId", "runtimeStratumId",
            "faultStratumId", "claimMetric", "independentBlockId")
SCHEMAS = {
    "registry": "registered-claim-registry-v2-candidate.schema.json",
    "plan": "fault-identity-plan-v2-candidate.schema.json",
    "evaluation": "fault-identity-evaluation-v2-candidate.schema.json",
}


def _read(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(
                          ValueError("invalid JSON constant: " + value)))


def _key(item):
    return tuple(item[field] for field in IDENTITY)


def audit_chain(schedule_raw, registry_raw, plan_raw, evaluation_raw,
                preregistration_raw=None):
    errors = []
    source = audit_bytes(schedule_raw, registry_raw)
    if not source["structurallyCompatible"]:
        errors.extend("schedule-registry: " + item for item in source["errors"])
    try:
        registry, plan, evaluation = (_read(raw) for raw in
                                      (registry_raw, plan_raw, evaluation_raw))
    except (UnicodeError, ValueError) as exc:
        errors.append("strict JSON decoding: " + str(exc))
        registry = plan = evaluation = None
    if registry is not None:
        for label, item in (("registry", registry), ("plan", plan),
                            ("evaluation", evaluation)):
            schema = json.loads((ROOT / SCHEMAS[label]).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            for violation in Draft202012Validator(schema).iter_errors(item):
                errors.append(label + " schema: " + violation.message)
    expected = Counter()
    planned = Counter()
    observed = Counter()
    source_errors = []
    preregistration_sha = None
    if preregistration_raw is not None:
        if not isinstance(preregistration_raw, bytes):
            source_errors.append("preregistration source must be raw bytes")
        else:
            preregistration_sha = hashlib.sha256(preregistration_raw).hexdigest()
            if (registry is None or not isinstance(registry, dict) or
                    registry.get("sourcePreregistrationSha256") != preregistration_sha):
                source_errors.append("registry does not bind exact preregistration bytes")
    if not errors:
        if plan["sourceRegistrySha256"] != hashlib.sha256(registry_raw).hexdigest():
            errors.append("plan does not bind exact registry bytes")
        if evaluation["sourcePlanSha256"] != hashlib.sha256(plan_raw).hexdigest():
            errors.append("evaluation does not bind exact plan bytes")
        for claim in registry["claims"]:
            for block in claim["independentBlockIds"]:
                identity = {field: claim[field] for field in IDENTITY if field != "independentBlockId"}
                identity["independentBlockId"] = block
                expected[_key(identity)] += 1
        planned.update(_key(item) for item in plan["keys"])
        observed.update(_key(item) for item in evaluation["entries"])
        if any(count != 1 for count in expected.values()):
            errors.append("registry expands to duplicate full identity keys")
        if any(count != 1 for count in planned.values()):
            errors.append("plan has duplicate full identity keys")
        if any(count != 1 for count in observed.values()):
            errors.append("evaluation has duplicate full identity keys")
        if planned != expected:
            errors.append("registry-to-plan full identity multiset mismatch")
        if observed != planned:
            errors.append("plan-to-evaluation full identity multiset mismatch")
    return {
        "recordVersion": "rdinp-v3b0-d7-fault-identity-chain-audit-v2-candidate",
        "scheduleSha256": hashlib.sha256(schedule_raw).hexdigest(),
        "registrySha256": hashlib.sha256(registry_raw).hexdigest(),
        "planSha256": hashlib.sha256(plan_raw).hexdigest(),
        "evaluationSha256": hashlib.sha256(evaluation_raw).hexdigest(),
        "preregistrationSha256": preregistration_sha,
        "preregistrationSourceVerified": preregistration_sha is not None and not source_errors,
        "sourceErrors": source_errors,
        "expectedKeys": sum(expected.values()),
        "plannedKeys": sum(planned.values()),
        "observedKeys": sum(observed.values()),
        "identityCompatible": not errors,
        "sourceBytesCompatible": not errors and preregistration_sha is not None and not source_errors,
        "errors": sorted(set(errors)),
        "freezeReady": False, "hostQualified": False,
        "qualificationStatus": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("schedule", "registry", "plan", "evaluation"):
        parser.add_argument(name)
    parser.add_argument("--preregistration", help="raw preregistration document to bind")
    args = parser.parse_args()
    result = audit_chain(*(Path(getattr(args, name)).read_bytes() for name in
                           ("schedule", "registry", "plan", "evaluation")),
                         preregistration_raw=(Path(args.preregistration).read_bytes()
                                              if args.preregistration else None))
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if (result["sourceBytesCompatible"] if args.preregistration
                 else result["identityCompatible"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
