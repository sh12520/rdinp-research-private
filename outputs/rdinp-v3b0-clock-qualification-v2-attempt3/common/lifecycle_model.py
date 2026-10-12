#!/usr/bin/env python3
"""Frozen 66-case V3-B certificate-consumption model matrix."""

from __future__ import print_function

import copy

from clock_math import FORMAL_TYPE, evaluate_lifecycle, ceil_drift_ns


MODEL_REPORT_SHA256 = "a" * 64

SCENARIOS = [
    ("VALID_AT_ISSUE", 0, "NONE", True, "ACCEPT"),
    ("VALID_WITH_NINE_SECONDS_REMAINING", 1000000000, "NONE", True, "ACCEPT"),
    ("VALID_AT_EXACT_MINIMUM_REMAINING", 2000000000, "NONE", True, "ACCEPT"),
    ("INSUFFICIENT_REMAINING_BY_ONE_NS", 2000000001, "NONE", False, "INSUFFICIENT_REMAINING_VALIDITY"),
    ("PRE_EXPIRY_BUT_NOT_COMPOSABLE", 9999999999, "NONE", False, "INSUFFICIENT_REMAINING_VALIDITY"),
    ("EXPIRED_ON_BOTH_ENDPOINTS", 10000000000, "NONE", False, "CERTIFICATE_EXPIRED"),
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
    ("MONOTONIC_ANCHOR_SPAN_TAMPERED", 0, "ANCHOR_SPAN", False, "CERTIFICATE_LIFETIME_INVALID"),
    ("WALL_CLOCK_STEP_OBSERVED", 0, "WALL_CLOCK_STEP", False, "WALL_CLOCK_STEP_DETECTED"),
    ("OLD_V2_CERTIFICATE", 0, "OLD_V2_SHAPE", False, "CERTIFICATE_PROFILE_VERSION_UNSUPPORTED"),
]


def formal_model_certificate(candidate):
    certificate = copy.deepcopy(candidate)
    certificate["certificateType"] = FORMAL_TYPE
    certificate["formalQualification"] = True
    certificate["qualificationCandidate"] = False
    certificate["qualificationReportSha256"] = MODEL_REPORT_SHA256
    return certificate


def context_for(certificate, plan, elapsed_ns):
    return {
        "studyRunId": certificate.get("studyRunId"),
        "trialId": certificate.get("trialId"),
        "planSha256": certificate.get("planSha256"),
        "qualificationPlanSha256": certificate.get("qualificationPlanSha256"),
        "challengeNonce": certificate.get("challengeNonce"),
        "clientId": certificate.get("clientId"),
        "serverId": certificate.get("serverId"),
        "clientBootId": certificate.get("clientBootId"),
        "serverBootId": certificate.get("serverBootId"),
        "issuerBuildSha256": certificate.get("issuerBuildSha256"),
        "verifierBuildSha256": certificate.get("verifierBuildSha256"),
        "evidenceSha256": certificate.get("evidenceSha256"),
        "clientNowMonotonicNs": int(certificate.get("issuedClientMonotonicNs", 0)) + elapsed_ns,
        "serverNowMonotonicNs": int(certificate.get("issuedServerMonotonicNs", 0)) + elapsed_ns,
        "clientNowWallNs": int(certificate.get("issuedClientWallNs", 0)) + elapsed_ns,
        "serverNowWallNs": int(certificate.get("issuedServerWallNs", 0)) + elapsed_ns,
    }


def update_derived(certificate):
    at_issue = max(abs(int(certificate["offsetLowerAtIssueNs"])),
                   abs(int(certificate["offsetUpperAtIssueNs"])))
    drift = ceil_drift_ns(certificate["validForNs"],
                          certificate["maxRelativeDriftPpb"])
    certificate["certifiedAbsoluteOffsetAtIssueNs"] = at_issue
    certificate["driftAllowanceAtExpiryNs"] = drift
    certificate["certifiedAbsoluteOffsetAtExpiryNs"] = at_issue + drift


def apply_mutation(certificate, context, mutation):
    if mutation == "NONE":
        return certificate, context
    if mutation == "CLIENT_BOOT_ID": context["clientBootId"] = "changed-client-boot"
    elif mutation == "SERVER_BOOT_ID": context["serverBootId"] = "changed-server-boot"
    elif mutation == "CHALLENGE_NONCE": context["challengeNonce"] = "b" * 64
    elif mutation == "STUDY_RUN_ID": context["studyRunId"] = "substituted-run"
    elif mutation == "TRIAL_ID": context["trialId"] = "substituted-trial"
    elif mutation == "PLAN_SHA256": context["planSha256"] = "b" * 64
    elif mutation == "EVIDENCE_SHA256": context["evidenceSha256"] = "b" * 64
    elif mutation == "QUALIFICATION_REPORT": pass
    elif mutation == "ISSUER_BUILD": context["issuerBuildSha256"] = "b" * 64
    elif mutation == "VERIFIER_BUILD": context["verifierBuildSha256"] = "b" * 64
    elif mutation == "OFFSET_BOUND":
        certificate["offsetLowerAtIssueNs"] = -100000000
        certificate["offsetUpperAtIssueNs"] = 100000000
        update_derived(certificate)
    elif mutation == "DRIFT_BOUND":
        certificate["maxRelativeDriftPpb"] = 100001
        update_derived(certificate)
    elif mutation == "EMPTY_INTERVAL":
        certificate["offsetLowerAtIssueNs"] = 2
        certificate["offsetUpperAtIssueNs"] = 1
        update_derived(certificate)
    elif mutation == "ANCHOR_SPAN": certificate["expiresClientMonotonicNs"] += 1
    elif mutation == "WALL_CLOCK_STEP": certificate["wallClockStepDetected"] = True
    elif mutation == "OLD_V2_SHAPE":
        certificate = {"protocol": "6G-RDINP", "version": "clock-certificate-v2",
                       "certificateType": "BOUNDED_OFFSET_INTERVAL",
                       "formalQualification": False}
    else:
        raise ValueError("unknown model mutation: " + mutation)
    return certificate, context


def run_model_matrix(candidate, plan):
    records = []
    accepted = 0
    rejected = 0
    for scenario, elapsed, mutation, expected, primary_reason in SCENARIOS:
        for repetition in range(1, 4):
            certificate = formal_model_certificate(candidate)
            context = context_for(certificate, plan, elapsed)
            certificate, context = apply_mutation(certificate, context, mutation)
            approved = ("b" * 64 if mutation == "QUALIFICATION_REPORT"
                        else MODEL_REPORT_SHA256)
            decision = evaluate_lifecycle(
                certificate, context, plan, allow_candidate=False,
                approved_report_sha256=approved)
            actual = bool(decision["profileAdmissibleIfQualified"])
            reasons = sorted(set(decision["temporalReasons"] +
                                 decision["admissionReasons"]))
            matches = bool(actual == expected and
                           (primary_reason == "ACCEPT" or primary_reason in reasons))
            records.append({
                "trialId": "V3B0-%s-R%d" % (scenario, repetition),
                "scenario": scenario, "repetition": repetition,
                "mutation": mutation, "expectedAcceptedForV3B": expected,
                "expectedPrimaryReason": primary_reason,
                "actualAcceptedForV3B": actual, "reasons": reasons,
                "matchesFrozenOracle": matches,
            })
            if actual: accepted += 1
            else: rejected += 1
    return {"records": records, "total": len(records), "accepted": accepted,
            "rejected": rejected,
            "oldV2Rejected": sum(1 for item in records
                                  if item["scenario"] == "OLD_V2_CERTIFICATE" and
                                  not item["actualAcceptedForV3B"]),
            "valid": bool(len(records) == 66 and accepted == 9 and rejected == 57 and
                          all(item["matchesFrozenOracle"] for item in records))}
