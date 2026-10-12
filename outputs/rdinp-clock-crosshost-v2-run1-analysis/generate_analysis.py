#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import math
import pathlib
import statistics
from collections import Counter


ROOT = pathlib.Path(__file__).resolve().parent
CLIENT = ROOT / "sources" / "client" / "client-certificate.json"
CLIENT_EVENTS = ROOT / "sources" / "client" / "client-events.jsonl"
SERVER_EVENTS = ROOT / "sources" / "server" / "data" / "server-events.jsonl"
SERVER_SUMMARY = ROOT / "sources" / "server" / "data" / "server-summary.json"
ANALYSIS = ROOT / "sources" / "calibration-analysis.json"
V1_SUMMARY = ROOT / "sources" / "v1-data-summary.json"
CLIENT_META = ROOT / "sources" / "client" / "client-run.meta"
SERVER_META = ROOT / "sources" / "server" / "data" / "server-run.meta"
CLIENT_CLOCK = ROOT / "sources" / "client" / "client-clock-context.txt"
SERVER_CLOCK = ROOT / "sources" / "server" / "data" / "server-clock-context.txt"
SMOKE_REPORT = ROOT / "sources" / "protocol" / "SMOKE-TEST-REPORT.md"


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def describe(values):
    return {
        "mean": statistics.mean(values),
        "sampleStdDev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "minimum": min(values),
        "q1": percentile(values, 0.25),
        "median": statistics.median(values),
        "q3": percentile(values, 0.75),
        "p95": percentile(values, 0.95),
        "maximum": max(values),
    }


def wilson_interval(successes, total, z=1.959963984540054):
    proportion = float(successes) / float(total)
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2.0 * total)) / denominator
    margin = (z / denominator) * math.sqrt(
        proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total))
    lower = 0.0 if successes == 0 else max(0.0, centre - margin)
    upper = 1.0 if successes == total else min(1.0, centre + margin)
    return [lower, upper]


def read_meta_integer(path, key):
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and name == key:
            return int(value)
    raise ValueError("missing %s in %s" % (key, path))


def svg_header(width, height, title):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' %
        (width, height, width, height),
        '<title>%s</title>' % title,
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#111}.axis{stroke:#111;stroke-width:1.5}.grid{stroke:#bbb;stroke-width:1;opacity:.35}</style>',
    ]


def write_outcome_comparison(v1_success, v1_timeout, v2_success, v2_timeout):
    width, height = 760, 520
    left, right, top, bottom = 100, 710, 70, 430
    scale = (bottom - top) / 25.0
    centers = [270, 535]
    labels = ["V1 single-send", "V2 bounded-retry"]
    success = [v1_success, v2_success]
    timeout = [v1_timeout, v2_timeout]
    lines = svg_header(width, height, "V1 and V2 cross-host probe outcomes")
    lines.append('<text x="380" y="32" text-anchor="middle" font-size="19" font-weight="bold">Cross-host probe outcomes</text>')
    for tick in range(0, 26, 5):
        yy = bottom - tick * scale
        lines.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' %
                     (left, yy, right, yy))
        lines.append('<text x="88" y="%.1f" text-anchor="end" font-size="11">%d</text>' %
                     (yy + 4, tick))
    for index, center in enumerate(centers):
        success_height = success[index] * scale
        timeout_height = timeout[index] * scale
        lines.append('<rect x="%d" y="%.1f" width="130" height="%.1f" fill="#0072B2" stroke="#111"/>' %
                     (center - 65, bottom - success_height, success_height))
        if timeout[index]:
            lines.append('<rect x="%d" y="%.1f" width="130" height="%.1f" fill="#E69F00" stroke="#111"/>' %
                         (center - 65, bottom - success_height - timeout_height, timeout_height))
        lines.append('<text x="%d" y="%.1f" text-anchor="middle" font-size="15" fill="white">%d success</text>' %
                     (center, bottom - success_height / 2.0 + 5, success[index]))
        if timeout[index]:
            lines.append('<text x="%d" y="%.1f" text-anchor="middle" font-size="13">%d timeout</text>' %
                         (center, bottom - success_height - timeout_height / 2.0 + 4, timeout[index]))
        lines.append('<text x="%d" y="465" text-anchor="middle" font-size="13">%s</text>' %
                     (center, labels[index]))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, bottom, right, bottom))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, top, left, bottom))
    lines.append('<text x="24" y="250" transform="rotate(-90 24 250)" text-anchor="middle" font-size="13">Probe count (exact, n=25 per run)</text>')
    lines.append('<rect x="535" y="52" width="14" height="14" fill="#0072B2"/><text x="555" y="64" font-size="11">response</text>')
    lines.append('<rect x="625" y="52" width="14" height="14" fill="#E69F00"/><text x="645" y="64" font-size="11">timeout</text>')
    lines.append('<text x="380" y="503" text-anchor="middle" font-size="11">Descriptive comparison only; one sequential run per version</text>')
    lines.append('</svg>')
    (ROOT / "figures" / "figure-01-v1-v2-outcomes.svg").write_text("\n".join(lines), encoding="utf-8")


def write_v2_timing_figure(samples, lower_intersection, upper_intersection):
    width, height = 1050, 760
    left, right = 95, 995
    rtt_top, rtt_bottom = 75, 310
    offset_top, offset_bottom = 420, 690
    x_sequence = lambda sequence: left + (sequence - 1) * (right - left) / 24.0
    y_rtt = lambda value: rtt_bottom - value * (rtt_bottom - rtt_top) / 5.0
    offset_min, offset_max = 42.0, 54.0
    x_offset = lambda value: left + (value - offset_min) * (right - left) / (offset_max - offset_min)
    y_offset = lambda sequence: offset_top + (sequence - 1) * (offset_bottom - offset_top) / 24.0
    lines = svg_header(width, height, "V2 cross-host RTT and clock-offset intervals")
    lines.append('<text x="525" y="30" text-anchor="middle" font-size="19" font-weight="bold">V2 cross-host timing evidence</text>')
    for tick in range(0, 6):
        yy = y_rtt(tick)
        lines.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' %
                     (left, yy, right, yy))
        lines.append('<text x="82" y="%.1f" text-anchor="end" font-size="10">%d</text>' %
                     (yy + 3, tick))
    points = []
    for item in samples:
        points.append('%.1f,%.1f' % (x_sequence(item["sequence"]), y_rtt(item["rttMs"])))
    lines.append('<polyline points="%s" fill="none" stroke="#0072B2" stroke-width="2"/>' % " ".join(points))
    for item in samples:
        lines.append('<circle cx="%.1f" cy="%.1f" r="4" fill="#0072B2" stroke="#111"/>' %
                     (x_sequence(item["sequence"]), y_rtt(item["rttMs"])))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, rtt_bottom, right, rtt_bottom))
    lines.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, rtt_top, left, rtt_bottom))
    lines.append('<text x="25" y="195" transform="rotate(-90 25 195)" text-anchor="middle" font-size="12">RTT (ms)</text>')
    lines.append('<text x="525" y="340" text-anchor="middle" font-size="12">Probe sequence (all 25 succeeded on attempt 1)</text>')

    lines.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="#56B4E9" opacity="0.22"/>' %
                 (x_offset(lower_intersection), offset_top - 12,
                  x_offset(upper_intersection) - x_offset(lower_intersection),
                  offset_bottom - offset_top + 24))
    for tick in range(42, 55, 2):
        xx = x_offset(tick)
        lines.append('<line class="grid" x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>' %
                     (xx, offset_top - 12, xx, offset_bottom + 12))
        lines.append('<text x="%.1f" y="725" text-anchor="middle" font-size="10">%d</text>' %
                     (xx, tick))
    for item in samples:
        yy = y_offset(item["sequence"])
        lines.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#009E73" stroke-width="2.5"/>' %
                     (x_offset(item["lowerMs"]), yy, x_offset(item["upperMs"]), yy))
        lines.append('<circle cx="%.1f" cy="%.1f" r="2.5" fill="#111"/>' %
                     (x_offset((item["lowerMs"] + item["upperMs"]) / 2.0), yy))
    lines.append('<text x="990" y="400" text-anchor="end" font-size="11">Intersection [%.3f, %.3f] ms</text>' %
                 (lower_intersection, upper_intersection))
    lines.append('<text x="525" y="750" text-anchor="middle" font-size="12">Server − client offset (ms); shaded band is the common intersection</text>')
    lines.append('</svg>')
    (ROOT / "figures" / "figure-02-v2-rtt-offset.svg").write_text("\n".join(lines), encoding="utf-8")


def main():
    certificate = json.loads(CLIENT.read_text(encoding="utf-8-sig"))
    client_events = [json.loads(line) for line in CLIENT_EVENTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    server_events = [json.loads(line) for line in SERVER_EVENTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    server_summary = json.loads(SERVER_SUMMARY.read_text(encoding="utf-8"))
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    v1 = json.loads(V1_SUMMARY.read_text(encoding="utf-8"))
    client_exit = read_meta_integer(CLIENT_META, "probeExitCode")
    server_exit = read_meta_integer(SERVER_META, "serverExitCode")
    client_clock = CLIENT_CLOCK.read_text(encoding="utf-8")
    server_clock = SERVER_CLOCK.read_text(encoding="utf-8")
    smoke_report = SMOKE_REPORT.read_text(encoding="utf-8")
    samples = []
    rtts = []
    widths = []
    for item in certificate["samples"]:
        rtt = ((item["clientReceiveNs"] - item["clientSendNs"]) -
               (item["serverSendNs"] - item["serverReceiveNs"])) / 1000000.0
        lower = item["lowerOffsetNs"] / 1000000.0
        upper = item["upperOffsetNs"] / 1000000.0
        samples.append({"sequence": item["sequence"], "attempt": item["attempt"],
                        "rttMs": rtt, "lowerMs": lower, "upperMs": upper})
        rtts.append(rtt)
        widths.append(upper - lower)
    v2_lower = certificate["intersectionLowerOffsetNs"] / 1000000.0
    v2_upper = certificate["intersectionUpperOffsetNs"] / 1000000.0
    v1_lower, v1_upper = v1["intersectionOffsetMs"]
    overlap_lower = max(v1_lower, v2_lower)
    overlap_upper = min(v1_upper, v2_upper)
    client_sends = [e for e in client_events if e.get("event") == "CLIENT_SEND"]
    client_responses = [e for e in client_events if e.get("event") == "CLIENT_RESPONSE"]
    server_responses = [e for e in server_events if e.get("event") == "SERVER_RESPONSE"]
    client_send_keys = Counter(
        (e["probeId"], e["sequence"], e["attempt"], e["clientSendNs"])
        for e in client_sends)
    server_send_keys = Counter(
        (e["probeId"], e["sequence"], e["attempt"], e["clientSendNs"])
        for e in server_responses)
    client_receive_keys = Counter(
        (e["probeId"], e["sequence"], e["attempt"], e["clientReceiveNs"])
        for e in client_responses)
    certificate_receive_keys = Counter(
        (certificate["certificateId"], e["sequence"], e["attempt"], e["clientReceiveNs"])
        for e in certificate["samples"])
    server_timestamp_keys = Counter(
        (e["probeId"], e["sequence"], e["attempt"], e["clientSendNs"],
         e["serverReceiveNs"], e["serverSendNs"])
        for e in server_responses)
    certificate_timestamp_keys = Counter(
        (certificate["certificateId"], e["sequence"], e["attempt"], e["clientSendNs"],
         e["serverReceiveNs"], e["serverSendNs"])
        for e in certificate["samples"])
    cross_layer_components = {
        "clientSendCount": len(client_sends),
        "clientResponseCount": len(client_responses),
        "serverResponseCount": len(server_responses),
        "certificateSampleCount": len(certificate["samples"]),
        "clientSendMatchesServerResponse": client_send_keys == server_send_keys,
        "clientReceiveMatchesCertificate": client_receive_keys == certificate_receive_keys,
        "serverTimestampsMatchCertificate": server_timestamp_keys == certificate_timestamp_keys,
        "probeIdMatchesServerSummary": certificate["certificateId"] == server_summary["probeId"],
        "noDuplicateClientSendIdentity": all(count == 1 for count in client_send_keys.values()),
        "noDuplicateServerResponseIdentity": all(count == 1 for count in server_send_keys.values()),
    }
    cross_layer_match = (
        len(client_sends) == len(client_responses) == len(server_responses) ==
        len(certificate["samples"]) == 25 and all(cross_layer_components.values()))
    client_clock_status = (
        "UNSYNCHRONIZED_FREE_RUNNING_REPORTED"
        if "未同步" in client_clock and "Free-running System Clock" in client_clock
        else "STATUS_NOT_CLASSIFIED")
    server_clock_status = (
        "UNAVAILABLE_TIMEDATECTL_SHOW_UNSUPPORTED_REPORTED"
        if "Unknown operation show" in server_clock else "STATUS_CAPTURED_UNCLASSIFIED")
    local_smoke_reported = all(token in smoke_report for token in (
        "deterministic two-direction loss",
        "sequence 2 succeeded on attempt 3",
        "sequence 4 succeeded on attempt 3",
        "analysisValid=true"))
    samples_with_timeout = len(analysis["retrySamples"])
    sample_collection_span_ns = (
        max(item["clientReceiveNs"] for item in certificate["samples"]) -
        min(item["clientSendNs"] for item in certificate["samples"]))
    maximum_collection_drift_ns = int(math.ceil(
        sample_collection_span_ns * certificate["maxRelativeDriftPpm"] / 1000000.0))
    summary = {
        "study": "RDINP cross-host bounded-retry clock calibration V2 run 1",
        "probeId": certificate["certificateId"],
        "analysisValid": analysis["analysisValid"],
        "analysisErrors": analysis["errors"],
        "certificateValid": certificate["valid"],
        "serverValid": server_summary["valid"],
        "crossLayerAttemptIdentityMatched": cross_layer_match,
        "crossLayerIdentityComponents": cross_layer_components,
        "expectedSamples": 25,
        "observedSamples": certificate["observedSamples"],
        "completionProportion": certificate["observedSamples"] / 25.0,
        "probeAttempts": certificate["totalProbeAttempts"],
        "maximumAttemptsAllowedPerSample": certificate["maxAttemptsPerRoundTrip"],
        "maximumAttemptsObservedPerSample": max(
            item["attemptsUsed"] for item in certificate["sampleAttemptCounts"]),
        "retrySamples": analysis["retrySamples"],
        "attemptTimeoutCount": analysis["clientAttemptTimeouts"],
        "logicalSamplesWithOneOrMoreTimeouts": samples_with_timeout,
        "logicalSampleTimeoutIncidenceProportion": samples_with_timeout / 25.0,
        "logicalSampleTimeoutIncidenceWilson95": wilson_interval(samples_with_timeout, 25),
        "requestLossLowerBound": analysis["requestLossLowerBound"],
        "responseLossOpportunities": analysis["responseLossOpportunities"],
        "finishAccepted": certificate["finishHandshake"]["accepted"],
        "endpointExitCodes": {"client": client_exit, "server": server_exit},
        "clientElapsedMs": certificate["elapsedNs"] / 1000000.0,
        "clientDeadlineMs": certificate["overallDeadlineNs"] / 1000000.0,
        "clientDeadlineHeadroomMs": (
            certificate["overallDeadlineNs"] - certificate["elapsedNs"]) / 1000000.0,
        "rttMs": describe(rtts),
        "offsetIntervalWidthMs": describe(widths),
        "intersectionOffsetMs": [v2_lower, v2_upper],
        "intersectionWidthMs": v2_upper - v2_lower,
        "sampleCollectionSpanMs": sample_collection_span_ns / 1000000.0,
        "maximumOffsetChangeAcrossCollectionAtAssumedDriftMs":
            maximum_collection_drift_ns / 1000000.0,
        "certificateCarriesSampleMonotonicTimestamps": False,
        "expiryAbsoluteBoundMs": certificate["certifiedAbsoluteOffsetAtExpiryNs"] / 1000000.0,
        "profileClockOffsetCeilingMs": certificate["profileMaxClockOffsetNs"] / 1000000.0,
        "profileHeadroomMs": ((certificate["profileMaxClockOffsetNs"] -
                               certificate["certifiedAbsoluteOffsetAtExpiryNs"]) / 1000000.0),
        "v1Comparison": {
            "v1Success": v1["successfulResponses"],
            "v1Timeouts": v1["timeoutCount"],
            "v2Success": certificate["observedSamples"],
            "v2Timeouts": analysis["clientAttemptTimeouts"],
            "successRateDifferencePercentagePoints":
                100.0 * (certificate["observedSamples"] - v1["successfulResponses"]) / 25.0,
            "offsetIntersectionOverlapMs":
                max(0.0, overlap_upper - overlap_lower),
        },
        "windowsClockStatus": client_clock_status,
        "serverClockStatus": server_clock_status,
        "retryPathExercisedCrossHost": bool(analysis["retrySamples"]),
        "retryPathExercisedLocalInjectedSmokeReported": local_smoke_reported,
        "formalQualification": False,
        "formalBlockers": [
            "single natural cross-host run",
            "cross-host retry path not exercised in this run",
            "Windows clock reported unsynchronized/free-running",
            "server synchronization state was not captured",
            "certificate lacks an explicit issuance/expiry anchor",
            "sample-age drift is not propagated to a common reference time",
            "certificate samples lack monotonic timestamps for independent wall-clock-step audit"
        ]
    }
    (ROOT / "data-summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_outcome_comparison(v1["successfulResponses"], v1["timeoutCount"],
                             certificate["observedSamples"], analysis["clientAttemptTimeouts"])
    write_v2_timing_figure(samples, v2_lower, v2_upper)
    hashes = {}
    for path in sorted((ROOT / "sources").rglob("*")):
        if path.is_file():
            hashes[path.relative_to(ROOT / "sources").as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ROOT / "source-hashes.json").write_text(
        json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    validation_gates = {
        "inputAnalyzerValid": summary["analysisValid"] and not summary["analysisErrors"],
        "endpointCertificatesValid": summary["certificateValid"] and summary["serverValid"],
        "endpointExitCodesZero": client_exit == 0 and server_exit == 0,
        "exactSampleCount": summary["expectedSamples"] == summary["observedSamples"] == 25,
        "strongCrossLayerIdentity": summary["crossLayerAttemptIdentityMatched"],
        "finishAccepted": summary["finishAccepted"],
        "deadlineMet": summary["clientDeadlineHeadroomMs"] > 0.0,
        "sourceEvidenceHashed": len(hashes) >= 22,
        "formalQualificationRemainsFalse": summary["formalQualification"] is False,
    }
    validation_errors = sorted(
        name for name, passed in validation_gates.items() if not passed)
    validation = {
        "analysisBundleValid": not validation_errors,
        "errors": validation_errors,
        "formalQualification": summary["formalQualification"],
        "gates": validation_gates,
        "sourceEvidenceFileCount": len(hashes),
    }
    (ROOT / "analysis-validation.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
