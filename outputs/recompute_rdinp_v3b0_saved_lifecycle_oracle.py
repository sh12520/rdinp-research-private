#!/usr/bin/env python3
"""Independently recompute saved V2 candidate-certificate lifecycle decisions.

Read-only compatibility audit. This file intentionally does not import the
archived V2 clock_math module. It checks certificate/profile bindings exposed
by the saved client ledger, then recomputes lifecycle age, remaining validity,
drift-expanded offset bounds, wall/monotonic residuals, and the compact V3
decision-code projection with integer arithmetic.
"""
from __future__ import print_function

import argparse
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_PLAN = ROOT / "rdinp-v3b0-clock-qualification-v2-attempt3" / "qualification-plan.json"
DEFAULT_TRIALS = ROOT / "rdinp-v3b0-clock-qualification-v2-attempt3" / "data" / "client" / "client-trials.jsonl"
NS_PER_SECOND = 1000000000
ZERO_HASH = "0" * 64


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key: " + key)
        value[key] = item
    return value


def read_json(path):
    with open(str(path), "r", encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=unique_object)


def read_jsonl(path):
    records = []
    with open(str(path), "r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line, object_pairs_hook=unique_object)
            except ValueError as error:
                raise ValueError("%s:%d: %s" % (path, line_number, error))
            if not isinstance(record, dict):
                raise ValueError("%s:%d: JSONL entry is not an object" % (path, line_number))
            records.append(record)
    return records


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def ceil_ppb(duration_ns, drift_ppb):
    if not is_integer(duration_ns) or not is_integer(drift_ppb):
        raise ValueError("duration and drift must be integers")
    if duration_ns < 0 or drift_ppb < 0:
        raise ValueError("negative duration or drift")
    return (duration_ns * drift_ppb + NS_PER_SECOND - 1) // NS_PER_SECOND


def checked_certificate(record, certificate, plan):
    errors = []
    profile = plan["profile"]
    required_identity = ("studyRunId", "trialId", "challengeRequestId", "challengeNonce",
                         "clientBootId", "serverBootId")
    for name in required_identity:
        if not isinstance(certificate.get(name), str) or not certificate.get(name):
            errors.append("MISSING_CERT_ID:" + name)
    ledger_bindings = (
        ("studyRunId", "studyRunId"),
        ("trialId", "trialId"),
        ("challengeNonce", "challengeNonce"),
        ("challengeRequestId", "challengeRequestId"),
        ("clientBootId", "clientBootId"),
        ("serverBootId", "serverBootId"),
    )
    for cert_field, ledger_field in ledger_bindings:
        if certificate.get(cert_field) != record.get(ledger_field):
            errors.append("LEDGER_BINDING_MISMATCH:" + cert_field)

    if record.get("candidateCertificateSha256") != digest(certificate):
        errors.append("CANDIDATE_CERTIFICATE_DIGEST_MISMATCH")
    if certificate.get("protocol") != "6G-RDINP":
        errors.append("PROTOCOL_MISMATCH")
    if certificate.get("version") != "clock-certificate-v3b0.1":
        errors.append("CERTIFICATE_VERSION_MISMATCH")
    if certificate.get("certificateType") != "QUALIFICATION_CANDIDATE_BOUNDED_OFFSET_INTERVAL":
        errors.append("CERTIFICATE_TYPE_MISMATCH")
    if certificate.get("qualificationCandidate") is not True or certificate.get("formalQualification") is not False:
        errors.append("CANDIDATE_MODE_MISMATCH")
    if certificate.get("qualificationReportSha256") != ZERO_HASH:
        errors.append("CANDIDATE_REPORT_HASH_NOT_ZERO")
    if certificate.get("profileId") != profile.get("profileId"):
        errors.append("PROFILE_ID_MISMATCH")
    if certificate.get("planSha256") != plan.get("v3bCompositionPlanSha256"):
        errors.append("COMPOSITION_PLAN_BINDING_MISMATCH")
    if certificate.get("qualificationPlanSha256") != plan.get("planSha256"):
        errors.append("QUALIFICATION_PLAN_BINDING_MISMATCH")
    if certificate.get("issuerBuildSha256") != plan.get("issuerBuildSha256"):
        errors.append("ISSUER_BUILD_BINDING_MISMATCH")
    if certificate.get("verifierBuildSha256") != plan.get("verifierBuildSha256"):
        errors.append("VERIFIER_BUILD_BINDING_MISMATCH")

    samples = record.get("samples")
    if not isinstance(samples, list) or certificate.get("sampleCount") != len(samples):
        errors.append("SAMPLE_COUNT_BINDING_MISMATCH")
    elif certificate.get("sampleTranscriptSha256") != digest(samples):
        errors.append("SAMPLE_TRANSCRIPT_DIGEST_MISMATCH")

    numeric_profile_bindings = (
        ("validForNs", "certificateValidityNs"),
        ("maxOneWayDelayNs", "maximumOneWayDelayNs"),
        ("timestampErrorNs", "maximumTimestampErrorNs"),
        ("maxRelativeDriftPpb", "maximumRelativeDriftPpb"),
        ("profileMaximumAbsoluteOffsetNs", "profileMaximumAbsoluteOffsetNs"),
        ("maximumWallMonotonicDivergenceNs", "maximumWallMonotonicDivergenceNs"),
    )
    for cert_field, profile_field in numeric_profile_bindings:
        value = certificate.get(cert_field)
        if not is_integer(value) or value != profile.get(profile_field):
            errors.append("PROFILE_PARAMETER_MISMATCH:" + cert_field)

    assumptions = {
        "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
        "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
        "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
        "BOTH_BOOT_IDENTITIES_UNCHANGED",
    }
    if set(certificate.get("assumptions", [])) != assumptions:
        errors.append("ASSUMPTION_SET_MISMATCH")
    if certificate.get("wallClockStepDetected") is not False:
        errors.append("CERTIFICATE_WALL_STEP_FLAG_SET")

    try:
        valid_for = certificate["validForNs"]
        relative_drift = certificate["maxRelativeDriftPpb"]
        lower = certificate["offsetLowerAtIssueNs"]
        upper = certificate["offsetUpperAtIssueNs"]
        at_issue = max(abs(lower), abs(upper))
        expiry_drift = ceil_ppb(valid_for, relative_drift)
        if lower > upper:
            errors.append("ISSUE_INTERVAL_EMPTY")
        if certificate.get("certifiedAbsoluteOffsetAtIssueNs") != at_issue:
            errors.append("ISSUE_OFFSET_CERTIFICATE_MISMATCH")
        if certificate.get("driftAllowanceAtExpiryNs") != expiry_drift:
            errors.append("EXPIRY_DRIFT_CERTIFICATE_MISMATCH")
        if certificate.get("certifiedAbsoluteOffsetAtExpiryNs") != at_issue + expiry_drift:
            errors.append("EXPIRY_OFFSET_CERTIFICATE_MISMATCH")
        if at_issue + expiry_drift > profile["profileMaximumAbsoluteOffsetNs"]:
            errors.append("EXPIRY_PROFILE_BOUND_EXCEEDED")
        for host in ("Client", "Server"):
            if certificate.get("expires%sMonotonicNs" % host) - certificate.get("issued%sMonotonicNs" % host) != valid_for:
                errors.append("CERTIFICATE_LIFETIME_MISMATCH:" + host.lower())
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append("MALFORMED_CERTIFICATE_NUMERIC_FIELDS")
    return sorted(set(errors))


def independent_decision(certificate, observation, profile):
    client_age = observation["clientNowMonotonicNs"] - certificate["issuedClientMonotonicNs"]
    server_age = observation["serverNowMonotonicNs"] - certificate["issuedServerMonotonicNs"]
    client_remaining = certificate["expiresClientMonotonicNs"] - observation["clientNowMonotonicNs"]
    server_remaining = certificate["expiresServerMonotonicNs"] - observation["serverNowMonotonicNs"]
    age = max(client_age, server_age)
    remaining = min(client_remaining, server_remaining)
    temporal = []
    if client_age < 0 or server_age < 0:
        temporal.append("CERTIFICATE_NOT_YET_VALID")
    if client_remaining <= 0 or server_remaining <= 0:
        temporal.append("CERTIFICATE_EXPIRED")

    if client_age >= 0 and server_age >= 0:
        allowance = ceil_ppb(age, certificate["maxRelativeDriftPpb"])
        lower = certificate["offsetLowerAtIssueNs"] - allowance
        upper = certificate["offsetUpperAtIssueNs"] + allowance
        absolute_offset = max(abs(lower), abs(upper))
        if absolute_offset > profile["profileMaximumAbsoluteOffsetNs"]:
            temporal.append("DRIFT_PROPAGATED_BOUND_EXCEEDED")
    else:
        allowance = lower = upper = absolute_offset = None

    client_residual = (
        observation["clientNowWallNs"] - certificate["issuedClientWallNs"] - client_age
    )
    server_residual = (
        observation["serverNowWallNs"] - certificate["issuedServerWallNs"] - server_age
    )
    if (abs(client_residual) > profile["maximumWallMonotonicDivergenceNs"] or
            abs(server_residual) > profile["maximumWallMonotonicDivergenceNs"] or
            certificate["wallClockStepDetected"] is True):
        temporal.append("WALL_CLOCK_STEP_DETECTED")

    temporal = sorted(set(temporal))
    admission = list(temporal)
    if remaining < profile["minimumRemainingValidityNsAtV3BStart"]:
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
        "driftAllowanceNowNs": allowance,
        "offsetLowerNowNs": lower,
        "offsetUpperNowNs": upper,
        "certifiedAbsoluteOffsetNowNs": absolute_offset,
        "clientWallMonotonicResidualNs": client_residual,
        "serverWallMonotonicResidualNs": server_residual,
    }


def decision_code(decision):
    temporal = decision["temporalReasons"]
    if not decision["temporalValid"]:
        if "CERTIFICATE_EXPIRED" in temporal:
            return "CERTIFICATE_EXPIRED"
        if "CERTIFICATE_NOT_YET_VALID" in temporal:
            return "CERTIFICATE_NOT_YET_VALID"
        return "TEMPORAL_INVALID_OTHER"
    if not decision["profileAdmissibleIfQualified"]:
        return "INSUFFICIENT_REMAINING_VALIDITY"
    return "ADMISSIBLE"


def run(plan_path, trials_path):
    plan = read_json(plan_path)
    records = read_jsonl(trials_path)
    expected_plan_trials = dict((item["trialId"], item) for item in plan["trials"])
    results = []
    errors = []
    seen_trials = set()
    for record in records:
        trial_id = record.get("trialId")
        if trial_id not in expected_plan_trials or trial_id in seen_trials:
            errors.append("UNPLANNED_OR_DUPLICATE_TRIAL:" + str(trial_id))
            continue
        seen_trials.add(trial_id)
        certificate = record.get("candidateCertificate")
        if not isinstance(certificate, dict):
            errors.append("MISSING_CANDIDATE_CERTIFICATE:" + str(trial_id))
            continue
        certificate_errors = checked_certificate(record, certificate, plan)
        if certificate_errors:
            errors.extend([trial_id + ":" + item for item in certificate_errors])
        expected_by_name = dict((item["name"], item)
                                for item in expected_plan_trials[trial_id]["observations"])
        entries = record.get("lifecycleObservations")
        if not isinstance(entries, list) or set(item.get("name") for item in entries) != set(expected_by_name):
            errors.append("OBSERVATION_SET_MISMATCH:" + str(trial_id))
            continue
        for entry in entries:
            name = entry.get("name")
            if name not in expected_by_name:
                errors.append("UNPLANNED_OBSERVATION:%s/%s" % (trial_id, name))
                continue
            try:
                actual = independent_decision(certificate, entry, plan["profile"])
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                errors.append("ORACLE_INPUT_INVALID:%s/%s:%s" % (trial_id, name, error))
                continue
            saved = entry.get("decision")
            if saved != actual:
                mismatched_fields = sorted(set(saved or {}).union(actual) - set(
                    key for key in actual if saved and saved.get(key) == actual[key]))
                errors.append("ORACLE_DECISION_MISMATCH:%s/%s:%s" %
                              (trial_id, name, ",".join(mismatched_fields)))
            expected = expected_by_name[name]
            projected = decision_code(actual)
            plan_code = {
                "ACCEPT": "ADMISSIBLE",
                "INSUFFICIENT_REMAINING_VALIDITY": "INSUFFICIENT_REMAINING_VALIDITY",
                "CERTIFICATE_EXPIRED": "CERTIFICATE_EXPIRED",
                "CERTIFICATE_NOT_YET_VALID": "CERTIFICATE_NOT_YET_VALID",
            }.get(expected["expectedPrimaryReason"])
            if plan_code is None or projected != plan_code:
                errors.append("PLAN_PROJECTION_MISMATCH:%s/%s" % (trial_id, name))
            if actual["temporalValid"] != expected["expectedTemporalValid"]:
                errors.append("PLAN_TEMPORAL_FLAG_MISMATCH:%s/%s" % (trial_id, name))
            if actual["profileAdmissibleIfQualified"] != expected["expectedProfileAdmissibleIfQualified"]:
                errors.append("PLAN_ADMISSION_FLAG_MISMATCH:%s/%s" % (trial_id, name))
            results.append({
                "trialId": trial_id,
                "observationId": name,
                "decisionCode": projected,
                "temporalValid": actual["temporalValid"],
                "profileAdmissibleIfQualified": actual["profileAdmissibleIfQualified"],
                "matchedSavedFullDecision": saved == actual,
                "matchedFrozenPlan": (
                    actual["temporalValid"] == expected["expectedTemporalValid"] and
                    actual["profileAdmissibleIfQualified"] == expected["expectedProfileAdmissibleIfQualified"] and
                    projected == plan_code
                ),
            })
    if seen_trials != set(expected_plan_trials):
        errors.append("TRIAL_SET_DOES_NOT_MATCH_PLAN")
    code_counts = {}
    for item in results:
        code_counts[item["decisionCode"]] = code_counts.get(item["decisionCode"], 0) + 1
    return results, errors, code_counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=str(DEFAULT_PLAN))
    parser.add_argument("--trials", default=str(DEFAULT_TRIALS))
    parser.add_argument("--output", help="create a new result JSON file; refuses overwrite")
    args = parser.parse_args()
    observations, errors, counts = run(Path(args.plan), Path(args.trials))
    result = {
        "status": "PASS_INDEPENDENT_SAVED_ORACLE_RECOMPUTATION" if not errors else "FAIL",
        "scope": "read-only independent integer re-evaluation of saved V2 candidate lifecycle decisions; not a V3 endpoint or network qualification",
        "trialCount": len(set(item["trialId"] for item in observations)),
        "observationCount": len(observations),
        "savedDecisionMatches": sum(1 for item in observations if item["matchedSavedFullDecision"]),
        "frozenPlanMatches": sum(1 for item in observations if item["matchedFrozenPlan"]),
        "decisionCodeCounts": dict(sorted(counts.items())),
        "observations": observations,
        "errors": errors,
        "inputSha256": {
            "plan": sha256_file(args.plan),
            "clientTrials": sha256_file(args.trials),
            "archivedV2ClockMathProvenance": sha256_file(
                ROOT / "rdinp-v3b0-clock-qualification-v2-attempt3" / "common" / "clock_math.py"),
        },
        "checkerSha256": sha256_file(Path(__file__).resolve()),
        "limitations": [
            "The saved V2 log is read-only historical evidence; no experiment or original oracle was rerun.",
            "This checker is an independently written integer implementation for the saved valid candidate certificates; it does not implement every malformed-input reason path.",
            "The candidate certificate is checked for plan/ledger/hash consistency, but its raw evidence digest is not independently reconstructed here.",
            "No V3 client/server ACK, runtime drift bound, endpoint serializer, or network path is qualified.",
        ],
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        with open(args.output, "x", encoding="utf-8") as destination:
            destination.write(rendered)
    sys.stdout.write(rendered)
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (IOError, OSError, ValueError, KeyError, TypeError) as error:
        sys.stderr.write("independent lifecycle recomputation failed: %s\n" % error)
        sys.exit(1)
