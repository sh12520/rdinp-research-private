#!/usr/bin/env python3
"""Generate closed JSON Schemas for candidate, formal and report artifacts."""

from __future__ import print_function

import json
from pathlib import Path


HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
NONZERO_HASH = {"type": "string", "pattern": "^(?!0{64}$)[0-9a-f]{64}$"}
INTEGER = {"type": "integer"}
NONNEGATIVE = {"type": "integer", "minimum": 0}
STRING = {"type": "string", "minLength": 1}


def certificate_properties(formal):
    properties = {
        "protocol": {"const": "6G-RDINP"},
        "version": {"const": "clock-certificate-v3b0.1"},
        "certificateType": {"const": ("FORMALLY_QUALIFIED_BOUNDED_OFFSET_INTERVAL"
                                           if formal else
                                           "QUALIFICATION_CANDIDATE_BOUNDED_OFFSET_INTERVAL")},
        "formalQualification": {"const": bool(formal)},
        "qualificationCandidate": {"const": not bool(formal)},
        "qualificationBoundary": {"const": "CONDITIONAL_ON_DECLARED_DELAY_TIMESTAMP_AND_DRIFT_ASSUMPTIONS"},
        "integrityMechanism": {"const": "SHA256_EVIDENCE_BINDING_NOT_AUTHENTICATION"},
        "clockModel": {"const": "WALL_OFFSET_TRACKED_BY_LOCAL_MONOTONIC"},
        "certificateId": STRING,
        "profileId": {"const": "RDINP-V3B-CLOCK-100MS-10S-8S"},
        "studyRunId": STRING, "trialId": STRING,
        "planSha256": HASH, "qualificationPlanSha256": HASH,
        "challengeRequestId": STRING, "challengeNonce": HASH,
        "qualificationReportSha256": NONZERO_HASH if formal else {"const": "0" * 64},
        "issuerBuildSha256": HASH, "verifierBuildSha256": HASH,
        "clientId": STRING, "serverId": STRING,
        "clientBootId": STRING, "serverBootId": STRING,
        "issuedClientWallNs": INTEGER, "issuedServerWallNs": INTEGER,
        "issuedClientMonotonicNs": NONNEGATIVE, "issuedServerMonotonicNs": NONNEGATIVE,
        "expiresClientMonotonicNs": NONNEGATIVE, "expiresServerMonotonicNs": NONNEGATIVE,
        "validForNs": {"const": 10000000000},
        "maxOneWayDelayNs": NONNEGATIVE, "timestampErrorNs": NONNEGATIVE,
        "maxRelativeDriftPpb": NONNEGATIVE,
        "offsetLowerAtIssueNs": INTEGER, "offsetUpperAtIssueNs": INTEGER,
        "certifiedAbsoluteOffsetAtIssueNs": NONNEGATIVE,
        "driftAllowanceAtExpiryNs": NONNEGATIVE,
        "certifiedAbsoluteOffsetAtExpiryNs": NONNEGATIVE,
        "profileMaximumAbsoluteOffsetNs": {"const": 100000000},
        "maximumWallMonotonicDivergenceNs": {"const": 2000000},
        "sampleCount": {"const": 25},
        "sampleTranscriptSha256": HASH, "evidenceSha256": HASH,
        "wallClockStepDetected": {"const": False},
        "assumptions": {
            "type": "array", "minItems": 4, "maxItems": 4, "uniqueItems": True,
            "items": {"enum": [
                "ONE_WAY_DELAY_AT_MOST_PROFILE_BOUND",
                "TIMESTAMP_ERROR_AT_MOST_PROFILE_BOUND",
                "RELATIVE_DRIFT_AT_MOST_PROFILE_BOUND",
                "BOTH_BOOT_IDENTITIES_UNCHANGED",
            ]},
        },
    }
    return properties


def certificate_schema(formal):
    properties = certificate_properties(formal)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object", "additionalProperties": False,
            "required": sorted(properties), "properties": properties}


def report_schema():
    properties = {
        "protocol": {"const": "6G-RDINP"},
        "version": {"const": "clock-implementation-qualification-report-v3b0.1"},
        "qualificationReportId": STRING,
        "profileId": {"const": "RDINP-V3B-CLOCK-100MS-10S-8S"},
        "studyRunId": STRING,
        "formalNetworkQualification": {"const": True},
        "selectedAttemptOrdinal": {"type": "integer", "minimum": 1, "maximum": 3},
        "maximumFreshRunAttempts": {"const": 3},
        "qualificationPlanSha256": HASH,
        "v3bCompositionPlanSha256": HASH,
        "issuerBuildSha256": HASH, "verifierBuildSha256": HASH,
        "instrumentBuildSha256": HASH,
        "rawEvidenceArchiveSha256": HASH, "analysisSha256": HASH,
        "qualifiedCases": {
            "type": "object", "additionalProperties": False,
            "required": ["trialIds", "candidateCertificates", "clockSamples",
                         "lifecycleObservations", "modelAccepted", "modelRejected",
                         "modelTotal", "oldV2Rejected"],
            "properties": {
                "trialIds": {"type": "array", "minItems": 3, "maxItems": 3,
                             "uniqueItems": True, "items": STRING},
                "candidateCertificates": {"const": 3},
                "clockSamples": {"const": 75},
                "lifecycleObservations": {"const": 12},
                "modelAccepted": {"const": 9},
                "modelRejected": {"const": 57},
                "modelTotal": {"const": 66},
                "oldV2Rejected": {"const": 3},
            },
        },
        "errors": {"type": "array", "maxItems": 0},
        "claimBoundary": {"const": "CONDITIONAL_CROSS_HOST_CLOCK_IMPLEMENTATION_QUALIFICATION_NOT_UTC_AUTHENTICATION_OR_KERNEL_LOSS"},
        "qualificationRunCertificateClass": {"const": "CANDIDATE_ONLY"},
        "activationPolicy": {"const": "FRESH_CERTIFICATES_ONLY"},
    }
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object", "additionalProperties": False,
            "required": sorted(properties), "properties": properties}


def main():
    root = Path(__file__).resolve().parent
    output = root / "schemas"
    output.mkdir(exist_ok=True)
    artifacts = {
        "qualification-candidate-certificate.schema.json": certificate_schema(False),
        "formal-clock-certificate.schema.json": certificate_schema(True),
        "implementation-qualification-report.schema.json": report_schema(),
    }
    for name, document in artifacts.items():
        (output / name).write_text(
            json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"schemas": len(artifacts)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
