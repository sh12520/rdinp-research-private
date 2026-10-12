#!/usr/bin/env python3
"""Compare exact D7 schedule bytes with the candidate fault-aware registry."""

import argparse
import hashlib
import json
import re
from pathlib import Path


METRIC_MAP = {
    "JOINT_D_RMAX": "JOINT_D_AND_RMAX",
    "D": "RETRY_DISPATCH_LAG",
    "RMAX": "SUCCESSFUL_RESPONSE_LATENCY",
}
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)


def audit_bytes(schedule_raw, registry_raw):
    errors = []
    schedule_sha = hashlib.sha256(schedule_raw).hexdigest()
    registry_sha = hashlib.sha256(registry_raw).hexdigest()
    try:
        schedule = read_json(schedule_raw)
        registry = read_json(registry_raw)
    except (UnicodeError, ValueError) as exc:
        return {"structurallyCompatible": False, "errors": [str(exc)],
                "scheduleSha256": schedule_sha, "registrySha256": registry_sha,
                "freezeReady": False, "hostQualified": False}
    if not isinstance(schedule, dict) or not isinstance(registry, dict):
        errors.append("both roots must be JSON objects")
        return {"structurallyCompatible": False, "errors": errors,
                "scheduleSha256": schedule_sha, "registrySha256": registry_sha,
                "freezeReady": False, "hostQualified": False}
    if schedule.get("recordVersion") != "rdinp-v3b0-statistical-claim-schedule-v1":
        errors.append("unsupported D7 schedule version")
    if registry.get("registryVersion") != "rdinp-v3b0-registered-claim-registry-v2-candidate":
        errors.append("unsupported candidate registry version")
    if registry.get("registryStatus") != "CANDIDATE" or registry.get("approved") is not False or registry.get("formalHostRunAllowed") is not False:
        errors.append("registry must remain unapproved candidate")
    if not SHA256.fullmatch(str(registry.get("sourceD7ScheduleSha256", ""))) or registry.get("sourceD7ScheduleSha256") != schedule_sha:
        errors.append("registry sourceD7ScheduleSha256 does not bind exact schedule bytes")
    strata = schedule.get("strata")
    schedule_claims = schedule.get("claims")
    registry_claims = registry.get("claims")
    if not all(isinstance(value, list) and value for value in (strata, schedule_claims, registry_claims)):
        errors.append("schedule strata/claims and registry claims must all be non-empty")
        strata, schedule_claims, registry_claims = [], [], []
    stratum_by_id = {}
    stratum_by_pair = {}
    for item in strata:
        if not isinstance(item, dict) or not isinstance(item.get("stratumId"), str):
            errors.append("invalid schedule stratum")
            continue
        key = item["stratumId"]
        if key in stratum_by_id:
            errors.append("duplicate schedule stratumId: " + key)
        stratum_by_id[key] = item
        runtime_id = item.get("runtimeStratumId")
        fault_id = item.get("faultStratumId")
        if not isinstance(runtime_id, str) or not runtime_id or not isinstance(fault_id, str) or not fault_id:
            errors.append("invalid runtime/fault stratum identity: " + key)
            continue
        pair = (runtime_id, fault_id)
        if pair in stratum_by_pair and stratum_by_pair[pair] != key:
            errors.append("duplicate runtime/fault stratum identity: %s/%s" % pair)
        stratum_by_pair[pair] = key
    schedule_by_id = {}
    for item in schedule_claims:
        if not isinstance(item, dict) or not isinstance(item.get("claimId"), str):
            errors.append("invalid schedule claim")
            continue
        key = item["claimId"]
        if key in schedule_by_id:
            errors.append("duplicate schedule claimId: " + key)
        schedule_by_id[key] = item
    registry_by_id = {}
    for item in registry_claims:
        if not isinstance(item, dict) or not isinstance(item.get("claimId"), str):
            errors.append("invalid registry claim")
            continue
        key = item["claimId"]
        if key in registry_by_id:
            errors.append("duplicate registry claimId: " + key)
        registry_by_id[key] = item
    if set(schedule_by_id) != set(registry_by_id):
        errors.append("schedule and registry claimId multisets differ")
    for claim_id in sorted(set(schedule_by_id) & set(registry_by_id)):
        source = schedule_by_id[claim_id]
        target = registry_by_id[claim_id]
        stratum = stratum_by_id.get(source.get("stratumId"))
        if stratum is None:
            errors.append("claim has unknown stratumId: " + claim_id)
            continue
        expected = {
            "operationClassId": source.get("operationClassId"),
            "runtimeStratumId": stratum.get("runtimeStratumId"),
            "faultStratumId": stratum.get("faultStratumId"),
            "claimMetric": METRIC_MAP.get(source.get("metric")),
        }
        for field, value in expected.items():
            if value is None or target.get(field) != value:
                errors.append("claim %s %s mismatch" % (claim_id, field))
    return {
        "recordVersion": "rdinp-v3b0-d7-registry-v2-structural-audit-candidate",
        "scheduleSha256": schedule_sha,
        "registrySha256": registry_sha,
        "scheduleClaimCount": len(schedule_claims),
        "registryClaimCount": len(registry_claims),
        "structurallyCompatible": not errors,
        "errors": sorted(set(errors)),
        "freezeReady": False,
        "hostQualified": False,
        "scope": "Exact-byte D7 source binding and per-claim field identity only; no p/c/M/N, independent-block, builder, evaluator, plan-key, approval or host qualification gate.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schedule")
    parser.add_argument("registry")
    args = parser.parse_args()
    result = audit_bytes(Path(args.schedule).read_bytes(), Path(args.registry).read_bytes())
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["structurallyCompatible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
