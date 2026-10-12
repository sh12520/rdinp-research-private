#!/usr/bin/env python3
"""Integer-only clock-bound derivation and lifecycle consumption oracle."""

from __future__ import print_function

import hashlib
import json


PROTOCOL = "6G-RDINP"
CERTIFICATE_VERSION = "clock-certificate-v3b0.1"
CANDIDATE_TYPE = "QUALIFICATION_CANDIDATE_BOUNDED_OFFSET_INTERVAL"
FORMAL_TYPE = "FORMALLY_QUALIFIED_BOUNDED_OFFSET_INTERVAL"
CLOCK_MODEL = "WALL_OFFSET_TRACKED_BY_LOCAL_MONOTONIC"
BOUNDARY = "CONDITIONAL_ON_DECLARED_DELAY_TIMESTAMP_AND_DRIFT_ASSUMPTIONS"
INTEGRITY = "SHA256_EVIDENCE_BINDING_NOT_AUTHENTICATION"
ZERO_HASH = "0" * 64


def is_sha256_hex(value, allow_zero=True):
    return bool(
        isinstance(value, str) and len(value) == 64 and
        all(character in "0123456789abcdef" for character in value) and
        (allow_zero or value != ZERO_HASH))


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_document(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def ceil_drift_ns(duration_ns, relative_drift_ppb):
    duration = int(duration_ns)
    drift = int(relative_drift_ppb)
    if duration < 0 or drift < 0:
        raise ValueError("negative duration or drift")
    return (duration * drift + 1000000000 - 1) // 1000000000


def sample_interval(sample, maximum_one_way_delay_ns, timestamp_error_ns):
    c1 = int(sample["clientSendWallNs"])
    s2 = int(sample["serverReceiveWallNs"])
    s3 = int(sample["serverSendWallNs"])
    c4 = int(sample["clientReceiveWallNs"])
    if int(sample["clientSendMonotonicNs"]) > int(sample["clientReceiveMonotonicNs"]):
        raise ValueError("client monotonic order")
    if int(sample["serverReceiveMonotonicNs"]) > int(sample["serverSendMonotonicNs"]):
        raise ValueError("server monotonic order")
    delay = int(maximum_one_way_delay_ns)
    error = int(timestamp_error_ns)
    lower = max(s2 - c1 - delay - error, s3 - c4 - error)
    upper = min(s2 - c1 + error, s3 - c4 + delay + error)
    if lower > upper:
        raise ValueError("empty sample interval")
    return lower, upper


def interval_at_issue(samples, issuance, profile):
    intervals = []
    for sample in samples:
        client_continuity = wall_step_residual_ns(
            sample["clientReceiveWallNs"], sample["clientSendWallNs"],
            sample["clientReceiveMonotonicNs"], sample["clientSendMonotonicNs"])
        server_continuity = wall_step_residual_ns(
            sample["serverSendWallNs"], sample["serverReceiveWallNs"],
            sample["serverSendMonotonicNs"], sample["serverReceiveMonotonicNs"])
        tolerance = int(profile["maximumWallMonotonicDivergenceNs"])
        if abs(client_continuity) > tolerance or abs(server_continuity) > tolerance:
            raise ValueError("sample wall-monotonic discontinuity")
        lower, upper = sample_interval(
            sample, profile["maximumOneWayDelayNs"], profile["maximumTimestampErrorNs"])
        client_age = int(issuance["issuedClientMonotonicNs"]) - int(sample["clientReceiveMonotonicNs"])
        server_age = int(issuance["issuedServerMonotonicNs"]) - int(sample["serverSendMonotonicNs"])
        if client_age < 0 or server_age < 0:
            raise ValueError("sample after issuance")
        pad = ceil_drift_ns(max(client_age, server_age), profile["maximumRelativeDriftPpb"])
        intervals.append((lower - pad, upper + pad))
    if not intervals:
        raise ValueError("no samples")
    lower = max(item[0] for item in intervals)
    upper = min(item[1] for item in intervals)
    if lower > upper:
        raise ValueError("empty intersection at issue")
    return lower, upper


def wall_step_residual_ns(wall_now, wall_issued, mono_now, mono_issued):
    return (int(wall_now) - int(wall_issued)) - (int(mono_now) - int(mono_issued))


def build_certificate(samples, issuance, plan, evidence_sha256,
                      formal_qualification=False, qualification_report_sha256=ZERO_HASH):
    profile = plan["profile"]
    if not is_sha256_hex(evidence_sha256, allow_zero=False):
        raise ValueError("evidence digest must be a nonzero lowercase SHA-256")
    if formal_qualification:
        if not is_sha256_hex(qualification_report_sha256, allow_zero=False):
            raise ValueError("formal mode requires approved qualification report digest")
    elif qualification_report_sha256 != ZERO_HASH:
        raise ValueError("candidate mode must not claim a qualification report")
    lower, upper = interval_at_issue(samples, issuance, profile)
    at_issue = max(abs(lower), abs(upper))
    validity = int(profile["certificateValidityNs"])
    expiry_drift = ceil_drift_ns(validity, profile["maximumRelativeDriftPpb"])
    at_expiry = at_issue + expiry_drift
    if at_expiry > int(profile["profileMaximumAbsoluteOffsetNs"]):
        raise ValueError("expiry offset profile exceeded")
    transcript_sha = sha256_document(samples)
    certificate = {
        "protocol": PROTOCOL,
        "version": CERTIFICATE_VERSION,
        "certificateType": FORMAL_TYPE if formal_qualification else CANDIDATE_TYPE,
        "formalQualification": bool(formal_qualification),
        "qualificationCandidate": not bool(formal_qualification),
        "qualificationBoundary": BOUNDARY,
        "integrityMechanism": INTEGRITY,
        "clockModel": CLOCK_MODEL,
        "certificateId": issuance["certificateId"],
        "profileId": profile["profileId"],
        "studyRunId": issuance["studyRunId"],
        "trialId": issuance["trialId"],
        "planSha256": plan["v3bCompositionPlanSha256"],
        "qualificationPlanSha256": plan["planSha256"],
        "challengeRequestId": issuance["challengeRequestId"],
        "challengeNonce": issuance["challengeNonce"],
        "qualificationReportSha256": qualification_report_sha256,
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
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
        "driftAllowanceAtExpiryNs": expiry_drift,
        "certifiedAbsoluteOffsetAtExpiryNs": at_expiry,
        "profileMaximumAbsoluteOffsetNs": int(profile["profileMaximumAbsoluteOffsetNs"]),
        "maximumWallMonotonicDivergenceNs": int(profile["maximumWallMonotonicDivergenceNs"]),
        "sampleCount": len(samples),
        "sampleTranscriptSha256": transcript_sha,
        "evidenceSha256": evidence_sha256,
        "wallClockStepDetected": False,
        "assumptions": [
            "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
            "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
            "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
            "BOTH_BOOT_IDENTITIES_UNCHANGED",
        ],
    }
    return certificate


def evaluate_lifecycle(certificate, context, plan, allow_candidate=False,
                       approved_report_sha256=None):
    profile = plan["profile"]
    temporal = []
    admission = []
    required_fields = (
        "protocol", "version", "certificateType", "formalQualification",
        "qualificationCandidate", "qualificationBoundary", "integrityMechanism",
        "clockModel", "certificateId", "profileId", "studyRunId", "trialId",
        "planSha256", "qualificationPlanSha256", "challengeRequestId",
        "challengeNonce", "qualificationReportSha256", "issuerBuildSha256",
        "verifierBuildSha256", "clientId", "serverId", "clientBootId",
        "serverBootId", "issuedClientWallNs", "issuedServerWallNs",
        "issuedClientMonotonicNs", "issuedServerMonotonicNs",
        "expiresClientMonotonicNs", "expiresServerMonotonicNs", "validForNs",
        "maxOneWayDelayNs", "timestampErrorNs", "maxRelativeDriftPpb",
        "offsetLowerAtIssueNs", "offsetUpperAtIssueNs",
        "certifiedAbsoluteOffsetAtIssueNs", "driftAllowanceAtExpiryNs",
        "certifiedAbsoluteOffsetAtExpiryNs", "profileMaximumAbsoluteOffsetNs",
        "maximumWallMonotonicDivergenceNs", "sampleCount",
        "sampleTranscriptSha256", "evidenceSha256", "wallClockStepDetected",
        "assumptions",
    )
    if any(name not in certificate for name in required_fields):
        temporal.append("MISSING_REQUIRED_FIELDS")
    required_context = (
        "studyRunId", "trialId", "planSha256", "qualificationPlanSha256",
        "challengeNonce", "clientId", "serverId", "clientBootId",
        "serverBootId", "issuerBuildSha256", "verifierBuildSha256",
        "evidenceSha256", "clientNowMonotonicNs", "serverNowMonotonicNs",
        "clientNowWallNs", "serverNowWallNs",
    )
    if any(name not in context for name in required_context):
        temporal.append("MISSING_CONSUMPTION_CONTEXT")
    for name in ("certificateId", "studyRunId", "trialId", "challengeRequestId",
                 "clientId", "serverId", "clientBootId", "serverBootId"):
        if not isinstance(certificate.get(name), str) or not certificate.get(name):
            temporal.append("MALFORMED_IDENTITY_BINDING")
    for name in ("planSha256", "qualificationPlanSha256", "challengeNonce",
                 "issuerBuildSha256", "verifierBuildSha256", "evidenceSha256",
                 "sampleTranscriptSha256"):
        if not is_sha256_hex(certificate.get(name), allow_zero=False):
            temporal.append("MALFORMED_DIGEST_BINDING")
    for name in ("studyRunId", "trialId", "clientId", "serverId",
                 "clientBootId", "serverBootId"):
        if not isinstance(context.get(name), str) or not context.get(name):
            temporal.append("MALFORMED_CONSUMPTION_BINDING")
    for name in ("planSha256", "qualificationPlanSha256", "challengeNonce",
                 "issuerBuildSha256", "verifierBuildSha256", "evidenceSha256"):
        if not is_sha256_hex(context.get(name), allow_zero=False):
            temporal.append("MALFORMED_CONSUMPTION_BINDING")
    if certificate.get("protocol") != PROTOCOL or certificate.get("version") != CERTIFICATE_VERSION:
        temporal.append("CERTIFICATE_PROFILE_VERSION_UNSUPPORTED")
    if certificate.get("qualificationBoundary") != BOUNDARY:
        temporal.append("QUALIFICATION_BOUNDARY_MISMATCH")
    if certificate.get("integrityMechanism") != INTEGRITY:
        temporal.append("INTEGRITY_MECHANISM_MISMATCH")
    if certificate.get("clockModel") != CLOCK_MODEL:
        temporal.append("CLOCK_MODEL_MISMATCH")
    if certificate.get("profileId") != profile["profileId"]:
        temporal.append("PROFILE_MISMATCH")
    if allow_candidate:
        if (certificate.get("qualificationCandidate") is not True or
                certificate.get("formalQualification") is not False or
                certificate.get("certificateType") != CANDIDATE_TYPE or
                certificate.get("qualificationReportSha256") != ZERO_HASH):
            temporal.append("CANDIDATE_MODE_MISMATCH")
    else:
        if (certificate.get("formalQualification") is not True or
                certificate.get("qualificationCandidate") is not False or
                certificate.get("certificateType") != FORMAL_TYPE):
            temporal.append("FORMAL_QUALIFICATION_MISSING")
        if (not is_sha256_hex(approved_report_sha256, allow_zero=False) or
                not is_sha256_hex(certificate.get("qualificationReportSha256"), allow_zero=False) or
                certificate.get("qualificationReportSha256") != approved_report_sha256):
            temporal.append("QUALIFICATION_REPORT_MISMATCH")
    bindings = (
        ("studyRunId", "studyRunId", "STUDY_RUN_MISMATCH"),
        ("trialId", "trialId", "TRIAL_ID_MISMATCH"),
        ("planSha256", "planSha256", "PLAN_MISMATCH"),
        ("qualificationPlanSha256", "qualificationPlanSha256", "QUALIFICATION_PLAN_MISMATCH"),
        ("challengeNonce", "challengeNonce", "CHALLENGE_NONCE_MISMATCH"),
        ("clientId", "clientId", "CLIENT_ID_MISMATCH"),
        ("serverId", "serverId", "SERVER_ID_MISMATCH"),
        ("clientBootId", "clientBootId", "CLIENT_BOOT_ID_MISMATCH"),
        ("serverBootId", "serverBootId", "SERVER_BOOT_ID_MISMATCH"),
        ("issuerBuildSha256", "issuerBuildSha256", "ISSUER_BUILD_MISMATCH"),
        ("verifierBuildSha256", "verifierBuildSha256", "VERIFIER_BUILD_MISMATCH"),
        ("evidenceSha256", "evidenceSha256", "EVIDENCE_DIGEST_MISMATCH"),
    )
    for certificate_name, context_name, reason in bindings:
        if certificate.get(certificate_name) != context.get(context_name):
            temporal.append(reason)
    try:
        valid_for = int(certificate["validForNs"])
        maximum_delay = int(certificate["maxOneWayDelayNs"])
        timestamp_error = int(certificate["timestampErrorNs"])
        relative_drift = int(certificate["maxRelativeDriftPpb"])
        lower_at_issue = int(certificate["offsetLowerAtIssueNs"])
        upper_at_issue = int(certificate["offsetUpperAtIssueNs"])
        at_issue = max(abs(lower_at_issue), abs(upper_at_issue))
        expiry_drift = ceil_drift_ns(valid_for, relative_drift)
        at_expiry = at_issue + expiry_drift
        if valid_for != int(profile["certificateValidityNs"]):
            temporal.append("CERTIFICATE_LIFETIME_INVALID")
        if maximum_delay < 0 or timestamp_error < 0 or relative_drift < 0:
            temporal.append("NEGATIVE_PROFILE_PARAMETER")
        if maximum_delay > int(profile["maximumOneWayDelayNs"]):
            temporal.append("DELAY_ASSUMPTION_EXCEEDS_PROFILE")
        if timestamp_error > int(profile["maximumTimestampErrorNs"]):
            temporal.append("TIMESTAMP_ERROR_EXCEEDS_PROFILE")
        if relative_drift > int(profile["maximumRelativeDriftPpb"]):
            temporal.append("DRIFT_ASSUMPTION_EXCEEDS_PROFILE")
        if lower_at_issue > upper_at_issue:
            temporal.append("EMPTY_OFFSET_INTERVAL")
        if int(certificate["certifiedAbsoluteOffsetAtIssueNs"]) != at_issue:
            temporal.append("ISSUE_OFFSET_INCONSISTENT")
        if int(certificate["driftAllowanceAtExpiryNs"]) != expiry_drift:
            temporal.append("DRIFT_ALLOWANCE_INCONSISTENT")
        if int(certificate["certifiedAbsoluteOffsetAtExpiryNs"]) != at_expiry:
            temporal.append("CERTIFIED_OFFSET_INCONSISTENT")
        if int(certificate["profileMaximumAbsoluteOffsetNs"]) != int(profile["profileMaximumAbsoluteOffsetNs"]):
            temporal.append("OFFSET_PROFILE_BINDING_MISMATCH")
        if int(certificate["maximumWallMonotonicDivergenceNs"]) != int(profile["maximumWallMonotonicDivergenceNs"]):
            temporal.append("WALL_MONOTONIC_PROFILE_BINDING_MISMATCH")
        if at_expiry > int(profile["profileMaximumAbsoluteOffsetNs"]):
            temporal.append("OFFSET_PROFILE_EXCEEDED")
        expected_assumptions = {
            "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
            "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
            "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
            "BOTH_BOOT_IDENTITIES_UNCHANGED",
        }
        if set(certificate["assumptions"]) != expected_assumptions:
            temporal.append("ASSUMPTION_SET_MISMATCH")
        if int(certificate["sampleCount"]) != 25:
            temporal.append("SAMPLE_COUNT_MISMATCH")
        client_age = int(context["clientNowMonotonicNs"]) - int(certificate["issuedClientMonotonicNs"])
        server_age = int(context["serverNowMonotonicNs"]) - int(certificate["issuedServerMonotonicNs"])
        client_remaining = int(certificate["expiresClientMonotonicNs"]) - int(context["clientNowMonotonicNs"])
        server_remaining = int(certificate["expiresServerMonotonicNs"]) - int(context["serverNowMonotonicNs"])
        age = max(client_age, server_age)
        remaining = min(client_remaining, server_remaining)
        if client_age < 0 or server_age < 0:
            temporal.append("CERTIFICATE_NOT_YET_VALID")
        if client_remaining <= 0 or server_remaining <= 0:
            temporal.append("CERTIFICATE_EXPIRED")
        if (int(certificate["expiresClientMonotonicNs"]) - int(certificate["issuedClientMonotonicNs"]) !=
                valid_for or
                int(certificate["expiresServerMonotonicNs"]) - int(certificate["issuedServerMonotonicNs"]) !=
                valid_for):
            temporal.append("CERTIFICATE_LIFETIME_INVALID")
        if client_age >= 0 and server_age >= 0:
            drift = ceil_drift_ns(age, relative_drift)
            lower_now = int(certificate["offsetLowerAtIssueNs"]) - drift
            upper_now = int(certificate["offsetUpperAtIssueNs"]) + drift
            absolute_now = max(abs(lower_now), abs(upper_now))
            if absolute_now > int(profile["profileMaximumAbsoluteOffsetNs"]):
                temporal.append("DRIFT_PROPAGATED_BOUND_EXCEEDED")
        else:
            drift = None
            lower_now = None
            upper_now = None
            absolute_now = None
        client_residual = wall_step_residual_ns(
            context["clientNowWallNs"], certificate["issuedClientWallNs"],
            context["clientNowMonotonicNs"], certificate["issuedClientMonotonicNs"])
        server_residual = wall_step_residual_ns(
            context["serverNowWallNs"], certificate["issuedServerWallNs"],
            context["serverNowMonotonicNs"], certificate["issuedServerMonotonicNs"])
        tolerance = int(profile["maximumWallMonotonicDivergenceNs"])
        if abs(client_residual) > tolerance or abs(server_residual) > tolerance:
            temporal.append("WALL_CLOCK_STEP_DETECTED")
        if certificate.get("wallClockStepDetected"):
            temporal.append("WALL_CLOCK_STEP_DETECTED")
    except (KeyError, TypeError, ValueError, OverflowError):
        client_age = server_age = age = None
        client_remaining = server_remaining = remaining = None
        drift = lower_now = upper_now = absolute_now = None
        client_residual = server_residual = None
        temporal.append("MALFORMED_TIME_FIELDS")
    temporal = sorted(set(temporal))
    admission.extend(temporal)
    if remaining is None or remaining < int(profile["minimumRemainingValidityNsAtV3BStart"]):
        admission.append("INSUFFICIENT_REMAINING_VALIDITY")
    admission = sorted(set(admission))
    return {
        "temporalValid": not temporal,
        "profileAdmissibleIfQualified": not admission,
        "temporalReasons": temporal,
        "admissionReasons": admission,
        "clientAgeNs": client_age,
        "serverAgeNs": server_age,
        "ageNs": age,
        "clientRemainingNs": client_remaining,
        "serverRemainingNs": server_remaining,
        "remainingNs": remaining,
        "driftAllowanceNowNs": drift,
        "offsetLowerNowNs": lower_now,
        "offsetUpperNowNs": upper_now,
        "certifiedAbsoluteOffsetNowNs": absolute_now,
        "clientWallMonotonicResidualNs": client_residual,
        "serverWallMonotonicResidualNs": server_residual,
    }
