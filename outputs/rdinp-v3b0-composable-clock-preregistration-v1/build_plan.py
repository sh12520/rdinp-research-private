#!/usr/bin/env python3
"""Build the deterministic V3-B0 lifecycle qualification plan."""

from __future__ import print_function

import copy
import hashlib
import json


SCENARIOS = [
    ("VALID_AT_ISSUE", 0, "NONE", True, "ACCEPT"),
    ("VALID_WITH_NINE_SECONDS_REMAINING", 1000000000, "NONE", True, "ACCEPT"),
    ("VALID_AT_EXACT_MINIMUM_REMAINING", 2000000000, "NONE", True, "ACCEPT"),
    ("INSUFFICIENT_REMAINING_BY_ONE_NS", 2000000001, "NONE", False, "INSUFFICIENT_REMAINING_VALIDITY"),
    ("PRE_EXPIRY_BUT_NOT_COMPOSABLE", 9999999999, "NONE", False, "INSUFFICIENT_REMAINING_VALIDITY"),
    ("EXPIRED_ON_BOTH_ENDPOINTS", 10000000000, "NONE", False, "CLIENT_CERTIFICATE_EXPIRED"),
    ("CLIENT_BOOT_CHANGED", 0, "CLIENT_BOOT_ID", False, "CLIENT_BOOT_ID_MISMATCH"),
    ("SERVER_BOOT_CHANGED", 0, "SERVER_BOOT_ID", False, "SERVER_BOOT_ID_MISMATCH"),
    ("CHALLENGE_SUBSTITUTED", 0, "CHALLENGE_NONCE", False, "CHALLENGE_NONCE_MISMATCH"),
    ("STUDY_RUN_SUBSTITUTED", 0, "STUDY_RUN_ID", False, "STUDY_RUN_MISMATCH"),
    ("TRIAL_ID_SUBSTITUTED", 0, "TRIAL_ID", False, "TRIAL_ID_MISMATCH"),
    ("PLAN_SUBSTITUTED", 0, "PLAN_SHA256", False, "PLAN_MISMATCH"),
    ("EVIDENCE_SUBSTITUTED", 0, "EVIDENCE_SHA256", False, "EVIDENCE_DIGEST_MISMATCH"),
    ("QUALIFICATION_REPORT_SUBSTITUTED", 0, "QUALIFICATION_REPORT", False, "QUALIFICATION_REPORT_MISMATCH"),
    ("ISSUER_BUILD_SUBSTITUTED", 0, "ISSUER_BUILD", False, "ISSUER_BUILD_MISMATCH"),
    ("VERIFIER_BUILD_SUBSTITUTED", 0, "VERIFIER_BUILD", False, "VERIFIER_BUILD_MISMATCH"),
    ("OFFSET_PROFILE_EXCEEDED", 0, "OFFSET_BOUND", False, "OFFSET_PROFILE_EXCEEDED"),
    ("DRIFT_PROFILE_EXCEEDED", 0, "DRIFT_BOUND", False, "DRIFT_ASSUMPTION_EXCEEDS_PROFILE"),
    ("EMPTY_OFFSET_INTERVAL", 0, "EMPTY_INTERVAL", False, "EMPTY_OFFSET_INTERVAL"),
    ("MONOTONIC_ANCHOR_SPAN_TAMPERED", 0, "ANCHOR_SPAN", False, "MONOTONIC_ANCHOR_SPAN_MISMATCH"),
    ("WALL_CLOCK_STEP_OBSERVED", 0, "WALL_CLOCK_STEP", False, "WALL_CLOCK_STEP_DETECTED"),
    ("OLD_V2_CERTIFICATE", 0, "OLD_V2_SHAPE", False, "UNSUPPORTED_CERTIFICATE_VERSION"),
]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def plan_sha256(plan):
    material = copy.deepcopy(plan)
    material.pop("planSha256", None)
    return hashlib.sha256(canonical(material)).hexdigest()


def build_plan():
    trials = []
    for scenario, elapsed_ns, mutation, accepted, primary_reason in SCENARIOS:
        for repetition in range(1, 4):
            trials.append({
                "trialId": "V3B0-%s-R%d" % (scenario, repetition),
                "scenario": scenario,
                "repetition": repetition,
                "clientElapsedSinceIssueNs": elapsed_ns,
                "serverElapsedSinceIssueNs": elapsed_ns,
                "mutation": mutation,
                "expectedAcceptedForV3B": accepted,
                "expectedPrimaryReason": primary_reason,
            })
    plan = {
        "protocol": "6G-RDINP",
        "study": "RDINP V3-B0 composable clock certificate lifecycle qualification",
        "version": "clock-preregistration-v1",
        "status": "DESIGN_FROZEN_FORMAL_NETWORK_RUN_BLOCKED",
        "formalNetworkRunAuthorized": False,
        "profileId": "RDINP-V3B-CLOCK-100MS-10S-8S",
        "certificateValidityNs": 10000000000,
        "minimumRemainingValidityNsAtV3BStart": 8000000000,
        "v3bPlanSha256": "a98dc75a06dd20082f6ea2d9ee3a4a583974878dff52c189f936e26953c09ae2",
        "scenarioCount": len(SCENARIOS),
        "repetitionsPerScenario": 3,
        "expectedTrials": len(trials),
        "trials": trials,
    }
    plan["planSha256"] = plan_sha256(plan)
    return plan


def main():
    plan = build_plan()
    with open("v3b0-clock-plan.json", "w", encoding="utf-8") as handle:
        json.dump(plan, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"expectedTrials": plan["expectedTrials"], "planSha256": plan["planSha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
