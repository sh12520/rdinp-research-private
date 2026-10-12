#!/usr/bin/env python3
"""Pure V3-B0 certificate derivation and fail-closed consumption rules.

This module is deliberately transport-free. It freezes the semantics that a
later cross-host runner must implement and validate against captured evidence.
"""

from __future__ import print_function

import hashlib
import json


PROTOCOL = "6G-RDINP"
VERSION = "clock-certificate-v3b0"
CERTIFICATE_TYPE = "FORMALLY_QUALIFIED_BOUNDED_OFFSET_INTERVAL"
QUALIFICATION_BOUNDARY = "CONDITIONAL_ON_DECLARED_DELAY_TIMESTAMP_AND_DRIFT_ASSUMPTIONS"
INTEGRITY_MECHANISM = "SHA256_EVIDENCE_BINDING_NOT_AUTHENTICATION"
CLOCK_MODEL = "WALL_OFFSET_TRACKED_BY_LOCAL_MONOTONIC"


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_json(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def drift_allowance_ns(duration_ns, relative_drift_ppb):
    if int(duration_ns) < 0 or int(relative_drift_ppb) < 0:
        raise ValueError("duration and drift must be non-negative")
    numerator = int(duration_ns) * int(relative_drift_ppb)
    return (numerator + 1000000000 - 1) // 1000000000


def derive_sample_interval(sample, maximum_one_way_delay_ns, timestamp_error_ns):
    c1 = int(sample["clientSendNs"])
    s2 = int(sample["serverReceiveNs"])
    s3 = int(sample["serverSendNs"])
    c4 = int(sample["clientReceiveNs"])
    if not (c1 <= c4 and s2 <= s3):
        raise ValueError("non-monotonic local timestamp order")
    delay = int(maximum_one_way_delay_ns)
    error = int(timestamp_error_ns)
    request_lower = s2 - c1 - delay - error
    request_upper = s2 - c1 + error
    response_lower = s3 - c4 - error
    response_upper = s3 - c4 + delay + error
    lower = max(request_lower, response_lower)
    upper = min(request_upper, response_upper)
    if lower > upper:
        raise ValueError("empty sample interval")
    return lower, upper


def derive_intersection(samples, maximum_one_way_delay_ns, timestamp_error_ns):
    intervals = [derive_sample_interval(item, maximum_one_way_delay_ns, timestamp_error_ns) for item in samples]
    if not intervals:
        raise ValueError("at least one sample is required")
    lower = max(item[0] for item in intervals)
    upper = min(item[1] for item in intervals)
    if lower > upper:
        raise ValueError("empty cross-sample intersection")
    return lower, upper


def derive_intersection_at_issue(samples, issuance, maximum_one_way_delay_ns, timestamp_error_ns, relative_drift_ppb):
    intervals = []
    for sample in samples:
        lower, upper = derive_sample_interval(sample, maximum_one_way_delay_ns, timestamp_error_ns)
        client_age = int(issuance["issuedClientMonotonicNs"]) - int(sample["clientSampleMonotonicNs"])
        server_age = int(issuance["issuedServerMonotonicNs"]) - int(sample["serverSampleMonotonicNs"])
        if client_age < 0 or server_age < 0:
            raise ValueError("sample monotonic anchor after issuance")
        pad = drift_allowance_ns(max(client_age, server_age), relative_drift_ppb)
        intervals.append((lower - pad, upper + pad))
    if not intervals:
        raise ValueError("at least one sample is required")
    lower = max(item[0] for item in intervals)
    upper = min(item[1] for item in intervals)
    if lower > upper:
        raise ValueError("empty cross-sample intersection at issue")
    return lower, upper


def expected_derived_fields(certificate):
    valid_for = int(certificate["validForNs"])
    drift = drift_allowance_ns(valid_for, certificate["maxRelativeDriftPpb"])
    at_issue = max(abs(int(certificate["offsetLowerAtIssueNs"])), abs(int(certificate["offsetUpperAtIssueNs"])))
    return at_issue, drift, at_issue + drift


def build_certificate(samples, issuance, profile, evidence_sha256):
    lower, upper = derive_intersection_at_issue(
        samples,
        issuance,
        profile["maximumOneWayDelayNs"],
        profile["maximumTimestampErrorNs"],
        profile["maximumRelativeDriftPpb"],
    )
    validity = int(profile["certificateValidityNs"])
    at_issue = max(abs(lower), abs(upper))
    drift = drift_allowance_ns(validity, profile["maximumRelativeDriftPpb"])
    certified = at_issue + drift
    return {
        "protocol": PROTOCOL,
        "version": VERSION,
        "certificateType": CERTIFICATE_TYPE,
        "formalQualification": bool(issuance["formalQualification"]),
        "qualificationBoundary": QUALIFICATION_BOUNDARY,
        "integrityMechanism": INTEGRITY_MECHANISM,
        "clockModel": CLOCK_MODEL,
        "certificateId": issuance["certificateId"],
        "profileId": profile["profileId"],
        "studyRunId": issuance["studyRunId"],
        "trialId": issuance["trialId"],
        "planSha256": issuance["planSha256"],
        "challengeNonce": issuance["challengeNonce"],
        "qualificationReportSha256": issuance["qualificationReportSha256"],
        "issuerBuildSha256": issuance["issuerBuildSha256"],
        "verifierBuildSha256": issuance["verifierBuildSha256"],
        "clientId": issuance["clientId"],
        "serverId": issuance["serverId"],
        "clientBootId": issuance["clientBootId"],
        "serverBootId": issuance["serverBootId"],
        "issuedClientWallNs": int(issuance["issuedClientWallNs"]),
        "issuedServerWallNs": int(issuance["issuedServerWallNs"]),
        "issuedClientMonotonicNs": int(issuance["issuedClientMonotonicNs"]),
        "issuedServerMonotonicNs": int(issuance["issuedServerMonotonicNs"]),
        "expiresClientMonotonicNs": int(issuance["issuedClientMonotonicNs"]) + validity,
        "expiresServerMonotonicNs": int(issuance["issuedServerMonotonicNs"]) + validity,
        "validForNs": validity,
        "maxOneWayDelayNs": int(profile["maximumOneWayDelayNs"]),
        "timestampErrorNs": int(profile["maximumTimestampErrorNs"]),
        "maxRelativeDriftPpb": int(profile["maximumRelativeDriftPpb"]),
        "offsetLowerAtIssueNs": lower,
        "offsetUpperAtIssueNs": upper,
        "certifiedAbsoluteOffsetAtIssueNs": at_issue,
        "driftAllowanceAtExpiryNs": drift,
        "certifiedAbsoluteOffsetAtExpiryNs": certified,
        "profileMaximumAbsoluteOffsetNs": int(profile["profileMaximumAbsoluteOffsetNs"]),
        "wallClockStepDetected": bool(issuance.get("wallClockStepDetected", False)),
        "evidenceSha256": evidence_sha256,
        "assumptions": [
            "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
            "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
            "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
            "BOTH_BOOT_IDENTITIES_UNCHANGED",
        ],
    }


def evaluate_for_v3b(certificate, context, profile):
    """Return a deterministic fail-closed V3-B consumption decision."""
    reasons = []
    required_fields = (
        "protocol", "version", "certificateType", "formalQualification",
        "qualificationBoundary", "integrityMechanism", "clockModel", "certificateId",
        "profileId", "studyRunId", "trialId", "planSha256", "challengeNonce",
        "qualificationReportSha256", "issuerBuildSha256", "verifierBuildSha256",
        "clientId", "serverId", "clientBootId", "serverBootId",
        "issuedClientWallNs", "issuedServerWallNs", "issuedClientMonotonicNs", "issuedServerMonotonicNs",
        "expiresClientMonotonicNs", "expiresServerMonotonicNs", "validForNs",
        "maxOneWayDelayNs", "timestampErrorNs", "maxRelativeDriftPpb",
        "offsetLowerAtIssueNs", "offsetUpperAtIssueNs", "certifiedAbsoluteOffsetAtIssueNs",
        "driftAllowanceAtExpiryNs", "certifiedAbsoluteOffsetAtExpiryNs", "profileMaximumAbsoluteOffsetNs",
        "wallClockStepDetected", "evidenceSha256", "assumptions",
    )
    missing = [name for name in required_fields if name not in certificate]
    if missing:
        early_reasons = ["MISSING_REQUIRED_FIELDS"] + ["MISSING:%s" % name for name in missing]
        if certificate.get("version") != VERSION or certificate.get("certificateType") != CERTIFICATE_TYPE:
            early_reasons.append("UNSUPPORTED_CERTIFICATE_VERSION")
        if certificate.get("formalQualification") is not True:
            early_reasons.append("FORMAL_QUALIFICATION_MISSING")
        boot_anchor_fields = {
            "clientBootId", "serverBootId", "issuedClientMonotonicNs", "issuedServerMonotonicNs",
            "expiresClientMonotonicNs", "expiresServerMonotonicNs",
        }
        if boot_anchor_fields.intersection(missing):
            early_reasons.append("MONOTONIC_BOOT_BINDINGS_MISSING")
        if "expiresClientMonotonicNs" in missing or "expiresServerMonotonicNs" in missing:
            early_reasons.append("CERTIFICATE_EXPIRY_UNPROVABLE")
        return {"accepted": False, "reasons": early_reasons}

    required_context = (
        "studyRunId", "trialId", "planSha256", "challengeNonce", "clientId", "serverId",
        "clientBootId", "serverBootId", "clientNowMonotonicNs", "serverNowMonotonicNs",
        "clientNowWallNs", "serverNowWallNs", "evidenceSha256",
        "approvedQualificationReportSha256", "approvedIssuerBuildSha256", "approvedVerifierBuildSha256",
    )
    missing_context = [name for name in required_context if name not in context]
    if missing_context:
        return {"accepted": False, "reasons": ["MISSING_CONSUMPTION_CONTEXT"] + ["MISSING_CONTEXT:%s" % name for name in missing_context]}

    if certificate["protocol"] != PROTOCOL:
        reasons.append("PROTOCOL_MISMATCH")
    if certificate["version"] != VERSION or certificate["certificateType"] != CERTIFICATE_TYPE:
        reasons.append("UNSUPPORTED_CERTIFICATE_VERSION")
    if not certificate["formalQualification"]:
        reasons.append("FORMAL_QUALIFICATION_MISSING")
    if certificate["qualificationBoundary"] != QUALIFICATION_BOUNDARY:
        reasons.append("QUALIFICATION_BOUNDARY_MISMATCH")
    if certificate["integrityMechanism"] != INTEGRITY_MECHANISM:
        reasons.append("INTEGRITY_MECHANISM_MISMATCH")
    if certificate["clockModel"] != CLOCK_MODEL:
        reasons.append("CLOCK_MODEL_MISMATCH")
    if certificate["profileId"] != profile["profileId"]:
        reasons.append("PROFILE_MISMATCH")

    bindings = (
        ("studyRunId", "studyRunId", "STUDY_RUN_MISMATCH"),
        ("trialId", "trialId", "TRIAL_ID_MISMATCH"),
        ("planSha256", "planSha256", "PLAN_MISMATCH"),
        ("challengeNonce", "challengeNonce", "CHALLENGE_NONCE_MISMATCH"),
        ("clientId", "clientId", "CLIENT_ID_MISMATCH"),
        ("serverId", "serverId", "SERVER_ID_MISMATCH"),
        ("clientBootId", "clientBootId", "CLIENT_BOOT_ID_MISMATCH"),
        ("serverBootId", "serverBootId", "SERVER_BOOT_ID_MISMATCH"),
        ("evidenceSha256", "evidenceSha256", "EVIDENCE_DIGEST_MISMATCH"),
        ("qualificationReportSha256", "approvedQualificationReportSha256", "QUALIFICATION_REPORT_MISMATCH"),
        ("issuerBuildSha256", "approvedIssuerBuildSha256", "ISSUER_BUILD_MISMATCH"),
        ("verifierBuildSha256", "approvedVerifierBuildSha256", "VERIFIER_BUILD_MISMATCH"),
    )
    for certificate_field, context_field, reason in bindings:
        if certificate[certificate_field] != context[context_field]:
            reasons.append(reason)

    valid_for = int(certificate["validForNs"])
    issued_client = int(certificate["issuedClientMonotonicNs"])
    issued_server = int(certificate["issuedServerMonotonicNs"])
    expires_client = int(certificate["expiresClientMonotonicNs"])
    expires_server = int(certificate["expiresServerMonotonicNs"])
    now_client = int(context["clientNowMonotonicNs"])
    now_server = int(context["serverNowMonotonicNs"])
    client_age = now_client - issued_client
    server_age = now_server - issued_server

    if valid_for != int(profile["certificateValidityNs"]):
        reasons.append("VALIDITY_PROFILE_MISMATCH")
    if expires_client - issued_client != valid_for or expires_server - issued_server != valid_for:
        reasons.append("MONOTONIC_ANCHOR_SPAN_MISMATCH")
    if client_age < 0 or server_age < 0:
        reasons.append("CERTIFICATE_NOT_YET_VALID")
    if now_client >= expires_client:
        reasons.append("CLIENT_CERTIFICATE_EXPIRED")
    if now_server >= expires_server:
        reasons.append("SERVER_CERTIFICATE_EXPIRED")
    minimum_remaining = int(profile["minimumRemainingValidityNsAtV3BStart"])
    if expires_client - now_client < minimum_remaining or expires_server - now_server < minimum_remaining:
        reasons.append("INSUFFICIENT_REMAINING_VALIDITY")

    if int(certificate["maxOneWayDelayNs"]) > int(profile["maximumOneWayDelayNs"]):
        reasons.append("DELAY_ASSUMPTION_EXCEEDS_PROFILE")
    if int(certificate["timestampErrorNs"]) > int(profile["maximumTimestampErrorNs"]):
        reasons.append("TIMESTAMP_ERROR_EXCEEDS_PROFILE")
    if int(certificate["maxRelativeDriftPpb"]) > int(profile["maximumRelativeDriftPpb"]):
        reasons.append("DRIFT_ASSUMPTION_EXCEEDS_PROFILE")
    if int(certificate["offsetLowerAtIssueNs"]) > int(certificate["offsetUpperAtIssueNs"]):
        reasons.append("EMPTY_OFFSET_INTERVAL")
    try:
        expected_at_issue, expected_drift, expected_certified = expected_derived_fields(certificate)
        if int(certificate["certifiedAbsoluteOffsetAtIssueNs"]) != expected_at_issue:
            reasons.append("ISSUE_OFFSET_INCONSISTENT")
        if int(certificate["driftAllowanceAtExpiryNs"]) != expected_drift:
            reasons.append("DRIFT_ALLOWANCE_INCONSISTENT")
        if int(certificate["certifiedAbsoluteOffsetAtExpiryNs"]) != expected_certified:
            reasons.append("CERTIFIED_OFFSET_INCONSISTENT")
    except (TypeError, ValueError):
        reasons.append("DERIVED_FIELD_EVALUATION_FAILED")
    if int(certificate["profileMaximumAbsoluteOffsetNs"]) != int(profile["profileMaximumAbsoluteOffsetNs"]):
        reasons.append("OFFSET_PROFILE_BINDING_MISMATCH")
    if int(certificate["certifiedAbsoluteOffsetAtExpiryNs"]) > int(profile["profileMaximumAbsoluteOffsetNs"]):
        reasons.append("OFFSET_PROFILE_EXCEEDED")
    if client_age >= 0 and server_age >= 0:
        current_drift = drift_allowance_ns(max(client_age, server_age), certificate["maxRelativeDriftPpb"])
        lower_now = int(certificate["offsetLowerAtIssueNs"]) - current_drift
        upper_now = int(certificate["offsetUpperAtIssueNs"]) + current_drift
        if max(abs(lower_now), abs(upper_now)) > int(profile["profileMaximumAbsoluteOffsetNs"]):
            reasons.append("PROPAGATED_OFFSET_BOUND_EXCEEDED")
    client_wall_delta = int(context["clientNowWallNs"]) - int(certificate["issuedClientWallNs"])
    server_wall_delta = int(context["serverNowWallNs"]) - int(certificate["issuedServerWallNs"])
    tolerance = int(profile["maximumWallMonotonicDivergenceNs"])
    if abs(client_wall_delta - client_age) > tolerance or abs(server_wall_delta - server_age) > tolerance:
        reasons.append("WALL_CLOCK_STEP_DETECTED")
    if certificate["wallClockStepDetected"]:
        reasons.append("WALL_CLOCK_STEP_DETECTED")

    required_assumptions = {
        "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
        "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
        "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
        "BOTH_BOOT_IDENTITIES_UNCHANGED",
    }
    if set(certificate["assumptions"]) != required_assumptions:
        reasons.append("ASSUMPTION_SET_MISMATCH")

    return {"accepted": not reasons, "reasons": reasons}
