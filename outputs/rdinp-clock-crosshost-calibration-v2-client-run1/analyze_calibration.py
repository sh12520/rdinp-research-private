#!/usr/bin/env python3
from __future__ import print_function

import argparse
import json
import pathlib
import statistics
import sys


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--certificate", type=pathlib.Path, required=True)
    parser.add_argument("--client-events", type=pathlib.Path, required=True)
    parser.add_argument("--server-events", type=pathlib.Path, required=True)
    parser.add_argument("--server-summary", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("refusing to overwrite analysis")

    certificate = json.loads(args.certificate.read_text(encoding="utf-8-sig"))
    client_events = read_jsonl(args.client_events)
    server_events = read_jsonl(args.server_events)
    server_summary = json.loads(args.server_summary.read_text(encoding="utf-8-sig"))
    samples = certificate.get("samples", [])
    errors = []
    probe_id = certificate.get("certificateId")
    sample_target = int(certificate.get("sampleTarget", 0))
    expected_sequences = list(range(1, sample_target + 1))
    sample_sequences = sorted(int(item["sequence"]) for item in samples)

    if certificate.get("calibrationVersion") != "calibration-v2":
        errors.append("certificate-version")
    if not certificate.get("valid"):
        errors.append("certificate-invalid")
    if sample_sequences != expected_sequences:
        errors.append("certificate-sequence-set")
    if certificate.get("observedSamples") != sample_target:
        errors.append("certificate-sample-count")
    if not certificate.get("completedBeforeDeadline"):
        errors.append("client-deadline")
    finish = certificate.get("finishHandshake", {})
    if not finish.get("acknowledged") or not finish.get("accepted"):
        errors.append("client-finish-handshake")
    if server_summary.get("probeId") != probe_id:
        errors.append("server-probe-id")
    if not server_summary.get("valid"):
        errors.append("server-summary-invalid")
    if server_summary.get("uniqueSequences") != expected_sequences:
        errors.append("server-sequence-set")
    if not server_summary.get("finishAccepted"):
        errors.append("server-finish-handshake")
    if server_summary.get("burstBound") != certificate.get("burstBound"):
        errors.append("burst-bound-mismatch")
    if server_summary.get("maxAttemptsPerRoundTrip") != certificate.get("maxAttemptsPerRoundTrip"):
        errors.append("attempt-budget-mismatch")

    client_sends = [item for item in client_events if item.get("event") == "CLIENT_SEND"]
    client_responses = [item for item in client_events if item.get("event") == "CLIENT_RESPONSE"]
    client_timeouts = [item for item in client_events if item.get("event") == "CLIENT_ATTEMPT_TIMEOUT"]
    server_responses = [item for item in server_events if item.get("event") == "SERVER_RESPONSE"]
    server_replays = [item for item in server_events if item.get("event") == "SERVER_DUPLICATE_REPLAY"]
    if len(client_sends) != certificate.get("totalProbeAttempts"):
        errors.append("client-send-count")
    if len(client_responses) != sample_target:
        errors.append("client-response-count")
    if len(server_responses) != server_summary.get("uniqueAttemptRecords"):
        errors.append("server-response-count")

    server_keys = set((item.get("sequence"), item.get("attempt")) for item in server_responses)
    for sample in samples:
        if (sample.get("sequence"), sample.get("attempt")) not in server_keys:
            errors.append("missing-server-attempt:%s:%s" %
                          (sample.get("sequence"), sample.get("attempt")))

    rtts = []
    widths = []
    for sample in samples:
        rtts.append((sample["clientReceiveNs"] - sample["clientSendNs"])
                    - (sample["serverSendNs"] - sample["serverReceiveNs"]))
        widths.append(sample["upperOffsetNs"] - sample["lowerOffsetNs"])
    attempts_used = [int(item["attemptsUsed"])
                     for item in certificate.get("sampleAttemptCounts", [])]
    retry_samples = [int(item["sequence"])
                     for item in certificate.get("sampleAttemptCounts", [])
                     if int(item["attemptsUsed"]) > 1]
    request_loss_lower_bound = max(0, len(client_sends) - len(server_responses))
    response_loss_opportunities = max(0, len(server_responses) - len(client_responses))

    def milliseconds(value):
        return value / 1000000.0 if value is not None else None

    analysis = {
        "study": "RDINP cross-host bounded-retry clock calibration",
        "version": "calibration-v2",
        "evidenceClass": "CALIBRATION_ONLY_NOT_FORMAL_QUALIFICATION",
        "probeId": probe_id,
        "sampleTarget": sample_target,
        "observedSamples": len(samples),
        "burstBound": certificate.get("burstBound"),
        "maxAttemptsPerRoundTrip": certificate.get("maxAttemptsPerRoundTrip"),
        "clientProbeAttempts": len(client_sends),
        "serverUniqueProbeAttempts": len(server_responses),
        "clientResponses": len(client_responses),
        "clientAttemptTimeouts": len(client_timeouts),
        "serverDuplicateReplays": len(server_replays),
        "requestLossLowerBound": request_loss_lower_bound,
        "responseLossOpportunities": response_loss_opportunities,
        "retrySamples": retry_samples,
        "attemptsUsed": {
            "minimum": min(attempts_used) if attempts_used else None,
            "median": statistics.median(attempts_used) if attempts_used else None,
            "maximum": max(attempts_used) if attempts_used else None,
        },
        "observedRttMs": {
            "minimum": milliseconds(min(rtts)) if rtts else None,
            "median": milliseconds(statistics.median(rtts)) if rtts else None,
            "p95": milliseconds(percentile(rtts, 0.95)) if rtts else None,
            "maximum": milliseconds(max(rtts)) if rtts else None,
        },
        "offsetIntervalWidthMs": {
            "minimum": milliseconds(min(widths)) if widths else None,
            "median": milliseconds(statistics.median(widths)) if widths else None,
            "p95": milliseconds(percentile(widths, 0.95)) if widths else None,
            "maximum": milliseconds(max(widths)) if widths else None,
        },
        "intersectionLowerOffsetMs": milliseconds(certificate.get("intersectionLowerOffsetNs")),
        "intersectionUpperOffsetMs": milliseconds(certificate.get("intersectionUpperOffsetNs")),
        "observedCertifiedAbsoluteOffsetAtExpiryMs": milliseconds(
            certificate.get("certifiedAbsoluteOffsetAtExpiryNs")),
        "clientElapsedMs": milliseconds(certificate.get("elapsedNs")),
        "serverTerminationReason": server_summary.get("terminationReason"),
        "errors": errors,
        "analysisValid": not errors,
        "formalQualification": False,
        "qualificationWarning": (
            "This run evaluates bounded-retry evidence acquisition. Formal clock bounds "
            "require a separately preregistered qualification matrix and a justified drift assumption."),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(analysis, sort_keys=True))
    return 0 if analysis["analysisValid"] else 1


if __name__ == "__main__":
    sys.exit(main())
