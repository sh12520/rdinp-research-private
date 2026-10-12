#!/usr/bin/env python3
"""Create, validate and activate a V3-B0 qualification report.

The qualification run emits short-lived *candidate* certificates.  A report
qualifies the unchanged issuer/verifier build tuple; it never promotes or
reuses one of those candidates.  Loading an approved report returns the digest
that a later, fresh formal certificate must carry.

This module deliberately has no dependency outside the Python 3.6 standard
library.  Validation is fail closed and does not rely on a permissive JSON
Schema implementation.
"""

from __future__ import print_function

import hashlib
import json
import re
from pathlib import Path

try:
    from plan import PROTOCOL, VERSION, validate_plan
except ImportError:  # Package import (for example ``common.qualification_report``).
    from .plan import PROTOCOL, VERSION, validate_plan


REPORT_VERSION = "clock-implementation-qualification-report-v3b0.1"
PROFILE_ID = "RDINP-V3B-CLOCK-100MS-10S-8S"
QUALIFICATION_BOUNDARY = (
    "CONDITIONAL_CROSS_HOST_CLOCK_IMPLEMENTATION_QUALIFICATION_"
    "NOT_UTC_AUTHENTICATION_OR_KERNEL_LOSS"
)
QUALIFICATION_RUN_CERTIFICATE_CLASS = "CANDIDATE_ONLY"
ACTIVATION_POLICY = "FRESH_CERTIFICATES_ONLY"
ZERO_HASH = "0" * 64
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)

REPORT_FIELDS = {
    "protocol",
    "version",
    "qualificationReportId",
    "profileId",
    "studyRunId",
    "formalNetworkQualification",
    "selectedAttemptOrdinal",
    "maximumFreshRunAttempts",
    "qualificationPlanSha256",
    "v3bCompositionPlanSha256",
    "issuerBuildSha256",
    "verifierBuildSha256",
    "instrumentBuildSha256",
    "rawEvidenceArchiveSha256",
    "analysisSha256",
    "qualifiedCases",
    "errors",
    "claimBoundary",
    "qualificationRunCertificateClass",
    "activationPolicy",
}


def canonical_bytes(document):
    return json.dumps(
        document, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_digest(value, allow_zero=False):
    return bool(
        isinstance(value, str) and HEX64.match(value) and
        (allow_zero or value != ZERO_HASH))


def _unique(values):
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _analysis_errors(analysis, plan):
    """Return reasons an analysis cannot authorize a qualification report."""

    errors = []
    if not isinstance(analysis, dict):
        return ["analysis-not-object"]
    if analysis.get("analysisValid") is not True:
        errors.append("analysis-not-valid")
    if analysis.get("formalNetworkQualification") is not True:
        errors.append("analysis-not-formal-network-qualification")
    if analysis.get("reportEligible") is not True:
        errors.append("analysis-not-report-eligible")
    if analysis.get("errors") != []:
        errors.append("analysis-errors")
    expected_bindings = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "profileId": plan.get("profile", {}).get("profileId"),
        "qualificationPlanSha256": plan.get("planSha256"),
        "v3bCompositionPlanSha256": plan.get("v3bCompositionPlanSha256"),
        "issuerBuildSha256": plan.get("issuerBuildSha256"),
        "verifierBuildSha256": plan.get("verifierBuildSha256"),
        "instrumentBuildSha256": plan.get("instrumentBuildSha256"),
    }
    for name, expected in sorted(expected_bindings.items()):
        if analysis.get(name) != expected:
            errors.append("analysis-binding:" + name)
    expected_cases = [item["trialId"] for item in plan.get("trials", [])]
    if analysis.get("qualifiedCases") != expected_cases:
        errors.append("analysis-qualified-cases")
    if analysis.get("candidateCertificatesValidated") != plan.get("trialCount"):
        errors.append("analysis-candidate-count")
    if analysis.get("formalCertificatesIssued") != 0:
        errors.append("analysis-formal-certificate-emission")
    if analysis.get("samplesValidated") != 75:
        errors.append("analysis-sample-count")
    if analysis.get("lifecycleObservationsValidated") != 12:
        errors.append("analysis-lifecycle-count")
    if analysis.get("wallMonotonicContinuityChecks") != 150:
        errors.append("analysis-wall-monotonic-continuity")
    model = analysis.get("modelMatrix", {})
    if (model.get("valid") is not True or model.get("total") != 66 or
            model.get("accepted") != 9 or model.get("rejected") != 57 or
            model.get("oldV2Rejected") != 3):
        errors.append("analysis-model-matrix")
    return errors


def _qualified_cases(plan):
    return {
        "trialIds": [item["trialId"] for item in plan.get("trials", [])],
        "candidateCertificates": 3,
        "clockSamples": 75,
        "lifecycleObservations": 12,
        "modelAccepted": 9,
        "modelRejected": 57,
        "modelTotal": 66,
        "oldV2Rejected": 3,
    }


def create_report(analysis, plan, provenance=None, **provenance_fields):
    """Create a report document from a successful strict analysis.

    ``provenance`` may be a mapping.  Keyword values are merged over it.  The
    raw evidence archive digest is mandatory.  ``analysisSha256`` should be
    supplied when the analysis was serialized to a file; otherwise the digest
    of its canonical JSON representation is used.
    """

    if provenance is None:
        material = {}
    elif isinstance(provenance, dict):
        material = dict(provenance)
    else:
        raise ValueError("provenance must be an object")
    material.update(provenance_fields)

    errors = _analysis_errors(analysis, plan)
    if errors:
        raise ValueError("analysis is not report eligible: " + ",".join(errors))

    raw_digest = material.get(
        "rawEvidenceArchiveSha256",
        material.get("evidenceArchiveSha256",
                     analysis.get("rawEvidenceArchiveSha256")))
    if not _is_digest(raw_digest):
        raise ValueError("rawEvidenceArchiveSha256 must be a nonzero SHA-256")
    analysis_digest = material.get("analysisSha256")
    if analysis_digest is None:
        analysis_digest = sha256_bytes(canonical_bytes(analysis))
    if not _is_digest(analysis_digest):
        raise ValueError("analysisSha256 must be a nonzero SHA-256")

    study_run_id = analysis.get("studyRunId")
    report_id = material.get("qualificationReportId")
    if report_id is None:
        report_id = "v3b0q-report-%s" % study_run_id
    selected_attempt = material.get(
        "selectedAttemptOrdinal", analysis.get("attemptOrdinal"))
    report = {
        "protocol": PROTOCOL,
        "version": REPORT_VERSION,
        "qualificationReportId": report_id,
        "profileId": plan["profile"]["profileId"],
        "studyRunId": study_run_id,
        "formalNetworkQualification": True,
        "selectedAttemptOrdinal": selected_attempt,
        "maximumFreshRunAttempts": plan["maximumFreshRunAttempts"],
        "qualificationPlanSha256": plan["planSha256"],
        "v3bCompositionPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "instrumentBuildSha256": plan["instrumentBuildSha256"],
        "rawEvidenceArchiveSha256": raw_digest,
        "analysisSha256": analysis_digest,
        "qualifiedCases": _qualified_cases(plan),
        "errors": [],
        "claimBoundary": QUALIFICATION_BOUNDARY,
        "qualificationRunCertificateClass":
            QUALIFICATION_RUN_CERTIFICATE_CLASS,
        "activationPolicy": ACTIVATION_POLICY,
    }
    report_errors = validate_report(report, plan, material.get("root"))
    if report_errors:
        raise ValueError("generated invalid qualification report: " +
                         ",".join(report_errors))
    return report


def validate_report(report, plan, root=None):
    """Return a deterministic list of validation errors for ``report``.

    If ``root`` is supplied, the frozen plan is also recomputed against the
    source tree.  This is the build-identity check used by activation.
    """

    errors = []
    if not isinstance(report, dict):
        return ["report-not-object"]
    if set(report) != REPORT_FIELDS:
        missing = sorted(REPORT_FIELDS - set(report))
        extra = sorted(set(report) - REPORT_FIELDS)
        for name in missing:
            errors.append("missing-field:" + name)
        for name in extra:
            errors.append("unknown-field:" + name)

    if root is not None:
        try:
            plan_errors = validate_plan(plan, Path(root))
        except (IOError, OSError, TypeError, ValueError) as exc:
            errors.append("plan-validation:" + str(exc))
        else:
            for item in plan_errors:
                errors.append("plan:" + item)

    expected = {
        "protocol": PROTOCOL,
        "version": REPORT_VERSION,
        "profileId": plan.get("profile", {}).get("profileId"),
        "formalNetworkQualification": True,
        "maximumFreshRunAttempts": plan.get("maximumFreshRunAttempts"),
        "qualificationPlanSha256": plan.get("planSha256"),
        "v3bCompositionPlanSha256": plan.get("v3bCompositionPlanSha256"),
        "issuerBuildSha256": plan.get("issuerBuildSha256"),
        "verifierBuildSha256": plan.get("verifierBuildSha256"),
        "instrumentBuildSha256": plan.get("instrumentBuildSha256"),
        "qualifiedCases": _qualified_cases(plan),
        "errors": [],
        "claimBoundary": QUALIFICATION_BOUNDARY,
        "qualificationRunCertificateClass":
            QUALIFICATION_RUN_CERTIFICATE_CLASS,
        "activationPolicy": ACTIVATION_POLICY,
    }
    for name, value in sorted(expected.items()):
        if report.get(name) != value:
            errors.append("field:" + name)

    report_id = report.get("qualificationReportId")
    if (not isinstance(report_id, str) or not report_id or
            report_id == "TEMPLATE_NOT_A_QUALIFICATION_RESULT" or
            "TEMPLATE" in report_id.upper()):
        errors.append("qualification-report-id")
    run_id = report.get("studyRunId")
    if not isinstance(run_id, str) or not run_id:
        errors.append("study-run-id")
    ordinal = report.get("selectedAttemptOrdinal")
    if (not isinstance(ordinal, int) or isinstance(ordinal, bool) or
            ordinal < 1 or
            ordinal > int(plan.get("maximumFreshRunAttempts", 0))):
        errors.append("selected-attempt-ordinal")
    for name in ("qualificationPlanSha256", "v3bCompositionPlanSha256",
                 "issuerBuildSha256", "verifierBuildSha256",
                 "instrumentBuildSha256", "rawEvidenceArchiveSha256",
                 "analysisSha256"):
        if not _is_digest(report.get(name)):
            errors.append("digest:" + name)
    cases = report.get("qualifiedCases")
    if not isinstance(cases, dict) or cases != _qualified_cases(plan):
        errors.append("qualified-cases-shape")
    return _unique(errors)


def write_report(report, report_path, sidecar_path=None):
    """Atomically create a report and conventional sha256sum sidecar.

    Existing paths are never overwritten.  The returned digest is over the
    exact UTF-8 bytes on disk, which is the digest carried by formal
    certificates after activation.
    """

    report_path = Path(report_path)
    if sidecar_path is None:
        sidecar_path = Path(str(report_path) + ".sha256")
    else:
        sidecar_path = Path(sidecar_path)
    if report_path.exists() or sidecar_path.exists():
        raise ValueError("refusing to overwrite qualification report or sidecar")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
    digest = sha256_bytes(payload)
    with report_path.open("xb") as handle:
        handle.write(payload)
    try:
        with sidecar_path.open("x", encoding="ascii", newline="\n") as handle:
            handle.write("%s  %s\n" % (digest, report_path.name))
    except Exception:
        # The report is intentionally left in place: silently deleting a
        # material result after partial publication would hide the failure.
        raise
    return digest


def _read_sidecar(sidecar_path):
    text = sidecar_path.read_text(encoding="ascii").strip()
    if not text:
        raise ValueError("empty qualification report sidecar")
    try:
        value = json.loads(text, parse_constant=reject_nonfinite)
    except ValueError:
        value = None
    if isinstance(value, dict):
        digest = value.get("sha256")
        filename = value.get("file") or value.get("filename")
    else:
        parts = text.split()
        if len(parts) not in (1, 2):
            raise ValueError("invalid qualification report sidecar")
        digest = parts[0]
        filename = parts[1].lstrip("*") if len(parts) == 2 else None
    if not _is_digest(digest):
        raise ValueError("invalid qualification report sidecar digest")
    return digest, filename


def load_approved_report(report_path, sidecar_path, plan, root):
    """Validate and activate an approved report/build tuple.

    The return value is an explicit activation object.  Callers must use
    ``qualificationReportSha256`` when minting a fresh formal certificate and
    ``approvedQualificationReportSha256`` when evaluating it.
    """

    report_path = Path(report_path)
    sidecar_path = Path(sidecar_path)
    expected_digest, expected_filename = _read_sidecar(sidecar_path)
    if expected_filename is not None and expected_filename != report_path.name:
        raise ValueError("qualification report sidecar filename mismatch")
    actual_digest = sha256_file(report_path)
    if actual_digest != expected_digest:
        raise ValueError("qualification report sidecar digest mismatch")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8-sig"),
                            parse_constant=reject_nonfinite)
    except (IOError, OSError, ValueError) as exc:
        raise ValueError("cannot read qualification report: " + str(exc))
    errors = validate_report(report, plan, root)
    if errors:
        raise ValueError("qualification report rejected: " + ",".join(errors))
    return {
        "activated": True,
        "report": report,
        "qualificationReportSha256": actual_digest,
        "approvedQualificationReportSha256": actual_digest,
        "qualificationReportId": report["qualificationReportId"],
        "qualificationPlanSha256": report["qualificationPlanSha256"],
        "v3bCompositionPlanSha256": report["v3bCompositionPlanSha256"],
        "issuerBuildSha256": report["issuerBuildSha256"],
        "verifierBuildSha256": report["verifierBuildSha256"],
        "instrumentBuildSha256": report["instrumentBuildSha256"],
        "activationPolicy": report["activationPolicy"],
    }


activate_report = load_approved_report

