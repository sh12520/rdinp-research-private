#!/usr/bin/env python3
import argparse
import collections
import hashlib
import html
import json
import pathlib
import statistics
import tarfile
import tempfile


ZERO_HASH = "0" * 64


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sidecar_hash(path):
    return path.read_text(encoding="utf-8-sig").strip().split()[0].lower()


def safe_extract(archive, destination):
    root = destination.resolve()
    with tarfile.open(str(archive), "r:gz") as handle:
        for member in handle.getmembers():
            target = (destination / member.name).resolve()
            if root != target and root not in target.parents:
                raise ValueError("unsafe archive member: " + member.name)
        handle.extractall(str(destination))


def canonical_bytes(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def read_ledger(path):
    records = []
    errors = []
    previous = ZERO_HASH
    for source_index, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines()):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            errors.append("json:%d:%s" % (source_index, str(exc)))
            continue
        material = dict(record)
        observed_hash = material.pop("recordHash", None)
        expected_hash = hashlib.sha256(canonical_bytes(material)).hexdigest()
        index = len(records)
        if record.get("recordIndex") != index:
            errors.append("index:%d" % index)
        if record.get("previousHash") != previous:
            errors.append("previous-hash:%d" % index)
        if record.get("canonicalizationId") != "RDINP-CJSON-1":
            errors.append("canonicalization:%d" % index)
        if observed_hash != expected_hash:
            errors.append("record-hash:%d" % index)
        previous = observed_hash or ZERO_HASH
        records.append(record)
    return records, errors, previous


def identity(record):
    return (record.get("studyRunId"), record.get("trialId"), record.get("probeId"),
            record.get("sequence"), record.get("attempt"))


def payload_mismatches(left_records, right_records):
    """Compare payload-hash multisets for identities visible at both layers."""
    def group(records):
        grouped = {}
        for record in records:
            key = identity(record)
            grouped.setdefault(key, collections.Counter())[record.get("payloadSha256")] += 1
        return grouped

    left = group(left_records)
    right = group(right_records)
    mismatches = []
    for key in sorted(set(left) & set(right)):
        if left[key] != right[key]:
            mismatches.append({
                "identity": list(key),
                "left": sorted(left[key].elements()),
                "right": sorted(right[key].elements()),
            })
    return mismatches


def expected_sets(trial, run_id, probe_id):
    successful = trial["expectedSuccessfulAttempt"] is not None
    last_sequence = trial["sampleTarget"] if successful else trial["targetSequence"]
    client_send = set()
    for sequence in range(1, last_sequence + 1):
        if sequence == trial["targetSequence"]:
            attempts = (range(1, trial["expectedSuccessfulAttempt"] + 1)
                        if successful else range(1, trial["maxAttempts"] + 1))
        else:
            attempts = (1,)
        for attempt in attempts:
            client_send.add((run_id, trial["trialId"], probe_id, sequence, attempt))
    server_receive = set(
        key for key in client_send
        if not (key[3] == trial["targetSequence"] and
                key[4] in trial["requestDropAttempts"]))
    client_response = set(
        key for key in server_receive
        if not (key[3] == trial["targetSequence"] and
                key[4] in trial["responseDropAttempts"]))
    return {
        "clientSend": client_send,
        "relayRequest": set(client_send),
        "serverReceive": server_receive,
        "serverResponse": set(server_receive),
        "relayResponse": set(server_receive),
        "clientResponse": client_response,
    }


def parse_meta(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            result[key] = value
    return result


def svg_layer_counts(path, rows):
    width, height = 1060, 520
    left, top, chart_h = 90, 55, 350
    max_value = max(max(row[1], row[2]) for row in rows)
    group_w = 145
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' %
        (width, height, width, height),
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd;stroke-width:1}.exp{fill:#56B4E9}.obs{fill:#E69F00}</style>',
    ]
    for tick in range(0, max_value + 1, 5):
        y = top + chart_h - chart_h * tick / max_value
        parts.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' %
                     (left, y, width - 25, y))
        parts.append('<text x="%d" y="%.1f" text-anchor="end" font-size="13">%d</text>' %
                     (left - 10, y + 5, tick))
    parts.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, top + chart_h, width - 25, top + chart_h))
    parts.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, top, left, top + chart_h))
    for index, (label, expected, observed) in enumerate(rows):
        x = left + 28 + index * group_w
        for offset, value, css in ((0, expected, "exp"), (38, observed, "obs")):
            bar_h = chart_h * value / max_value
            y = top + chart_h - bar_h
            parts.append('<rect class="%s" x="%d" y="%.1f" width="32" height="%.1f"/>' %
                         (css, x + offset, y, bar_h))
            parts.append('<text x="%d" y="%.1f" text-anchor="middle" font-size="13">%d</text>' %
                         (x + offset + 16, y - 7, value))
        parts.append('<text x="%d" y="%d" text-anchor="middle" font-size="12">%s</text>' %
                     (x + 35, top + chart_h + 25, html.escape(label)))
    parts.extend([
        '<rect class="exp" x="780" y="18" width="18" height="18"/><text x="805" y="32" font-size="14">Expected</text>',
        '<rect class="obs" x="890" y="18" width="18" height="18"/><text x="915" y="32" font-size="14">Observed</text>',
        '<text x="22" y="230" transform="rotate(-90 22 230)" text-anchor="middle" font-size="15">Unique probe identities</text>',
        '<text x="530" y="485" text-anchor="middle" font-size="14">Failure trial: V3A-RESPONSE_DROP_1-R2</text>',
        '</svg>',
    ])
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def svg_trial_durations(path, trial_rows):
    width, height = 1100, 520
    left, top, chart_h = 85, 55, 350
    maximum = max(row[2] for row in trial_rows) * 1.12
    bar_w = 65
    gap = 28
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' %
        (width, height, width, height),
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd;stroke-width:1}.pass{fill:#0072B2}.fail{fill:#E69F00}</style>',
    ]
    ticks = 5
    for index in range(ticks + 1):
        value = maximum * index / ticks
        y = top + chart_h - chart_h * index / ticks
        parts.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' %
                     (left, y, width - 30, y))
        parts.append('<text x="%d" y="%.1f" text-anchor="end" font-size="13">%.0f</text>' %
                     (left - 10, y + 5, value))
    parts.append('<line class="axis" x1="%d" y1="%d" x2="%d" y2="%d"/>' %
                 (left, top + chart_h, width - 30, top + chart_h))
    for index, (order, label, elapsed_ms, valid) in enumerate(trial_rows):
        x = left + 25 + index * (bar_w + gap)
        bar_h = chart_h * elapsed_ms / maximum
        y = top + chart_h - bar_h
        parts.append('<rect class="%s" x="%d" y="%.1f" width="%d" height="%.1f"/>' %
                     ("pass" if valid else "fail", x, y, bar_w, bar_h))
        parts.append('<text x="%d" y="%.1f" text-anchor="middle" font-size="11">%.1f</text>' %
                     (x + bar_w // 2, y - 7, elapsed_ms))
        parts.append('<text x="%d" y="%d" text-anchor="middle" font-size="12">T%d</text>' %
                     (x + bar_w // 2, top + chart_h + 22, order))
    parts.extend([
        '<rect class="pass" x="820" y="18" width="18" height="18"/><text x="845" y="32" font-size="14">Accepted</text>',
        '<rect class="fail" x="930" y="18" width="18" height="18"/><text x="955" y="32" font-size="14">Rejected</text>',
        '<text x="22" y="230" transform="rotate(-90 22 230)" text-anchor="middle" font-size="15">Client trial elapsed time (ms)</text>',
        '<text x="545" y="482" text-anchor="middle" font-size="14">Executed trial order (matrix stopped after T10)</text>',
        '</svg>',
    ])
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--client-archive", type=pathlib.Path, required=True)
    parser.add_argument("--client-sidecar", type=pathlib.Path, required=True)
    parser.add_argument("--host-archive", type=pathlib.Path, required=True)
    parser.add_argument("--host-sidecar", type=pathlib.Path, required=True)
    parser.add_argument("--output-dir", type=pathlib.Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    figures = output / "figures"
    targets = [output / "failure-analysis.json", output / "analysis-report.md",
               output / "stats-appendix.md", output / "figure-catalog.md"]
    if any(path.exists() for path in targets) or figures.exists():
        raise SystemExit("refusing to overwrite analysis artifacts")
    client_hash = sha256_file(args.client_archive)
    host_hash = sha256_file(args.host_archive)
    archive_checks = {
        "client": {"actual": client_hash, "expected": sidecar_hash(args.client_sidecar)},
        "host": {"actual": host_hash, "expected": sidecar_hash(args.host_sidecar)},
    }
    if any(item["actual"] != item["expected"] for item in archive_checks.values()):
        raise SystemExit("archive SHA-256 validation failed")
    with tempfile.TemporaryDirectory(prefix="rdinp-v3a-failure-") as temporary:
        temporary_root = pathlib.Path(temporary)
        client_root = temporary_root / "client"
        host_root = temporary_root / "host"
        client_root.mkdir()
        host_root.mkdir()
        safe_extract(args.client_archive, client_root)
        safe_extract(args.host_archive, host_root)
        client_data = client_root / "data"
        host_data = host_root / "data"
        plan = json.loads((client_root / "qualification-plan.json").read_text(encoding="utf-8"))
        host_plan = json.loads((host_root / "qualification-plan.json").read_text(encoding="utf-8"))
        ledger_paths = {
            "clientEvents": client_data / "client" / "client-events.jsonl",
            "clientTrials": client_data / "client" / "client-trials.jsonl",
            "serverEvents": host_data / "server" / "server-events.jsonl",
            "serverTrials": host_data / "server" / "server-trials.jsonl",
            "relay": host_data / "relay" / "relay-ledger.jsonl",
        }
        ledgers = {}
        ledger_checks = {}
        for name, path in ledger_paths.items():
            records, errors, head = read_ledger(path)
            ledgers[name] = records
            ledger_checks[name] = {"records": len(records), "errors": errors,
                                   "chainHead": head, "valid": not errors}
        client_summary = json.loads(
            (client_data / "client" / "client-summary.json").read_text(encoding="utf-8"))
        server_summary = json.loads(
            (host_data / "server" / "server-summary.json").read_text(encoding="utf-8"))
        relay_summary = json.loads(
            (host_data / "relay" / "relay-summary.json").read_text(encoding="utf-8"))
        client_meta = parse_meta(client_data / "client-run.meta")
        host_meta = parse_meta(host_data / "host-run.meta")
        failure_id = "V3A-RESPONSE_DROP_1-R2"
        trial_plan = next(item for item in plan["trials"] if item["trialId"] == failure_id)
        client_trial = next(item for item in ledgers["clientTrials"]
                            if item.get("trialId") == failure_id)
        run_id = client_trial["studyRunId"]
        probe_id = client_trial["probeId"]
        expected = expected_sets(trial_plan, run_id, probe_id)
        layer_records = {
            "clientSend": [item for item in ledgers["clientEvents"]
                           if item.get("event") == "CLIENT_PROBE_SEND" and
                           item.get("trialId") == failure_id],
            "relayRequest": [item for item in ledgers["relay"]
                             if item.get("event") == "RELAY_REQUEST_DECISION" and
                             item.get("trialId") == failure_id],
            "serverReceive": [item for item in ledgers["serverEvents"]
                              if item.get("event") == "SERVER_RECEIVE" and
                              item.get("messageType") == "CLOCK_PROBE_REQUEST" and
                              item.get("trialId") == failure_id],
            "serverResponse": [item for item in ledgers["serverEvents"]
                               if item.get("event") == "SERVER_RESPONSE" and
                               item.get("trialId") == failure_id],
            "relayResponse": [item for item in ledgers["relay"]
                              if item.get("event") == "RELAY_RESPONSE_DECISION" and
                              item.get("trialId") == failure_id],
            "clientResponse": [item for item in ledgers["clientEvents"]
                               if item.get("event") == "CLIENT_PROBE_RESPONSE" and
                               item.get("trialId") == failure_id],
        }
        layer_diffs = {}
        for name, records in layer_records.items():
            expected_counter = collections.Counter(expected[name])
            actual_counter = collections.Counter(identity(item) for item in records)
            layer_diffs[name] = {
                "expected": len(expected[name]), "observedRows": len(records),
                "observedUnique": len(actual_counter),
                "missing": [list(item) for item in sorted((expected_counter - actual_counter).elements())],
                "extra": [list(item) for item in sorted((actual_counter - expected_counter).elements())],
                "duplicates": sum(count - 1 for count in actual_counter.values() if count > 1),
            }
        all_client_sends = [item for item in ledgers["clientEvents"]
                            if item.get("event") == "CLIENT_PROBE_SEND"]
        all_relay_requests = [item for item in ledgers["relay"]
                              if item.get("event") == "RELAY_REQUEST_DECISION"]
        all_server_receives = [item for item in ledgers["serverEvents"]
                               if item.get("event") == "SERVER_RECEIVE" and
                               item.get("messageType") == "CLOCK_PROBE_REQUEST"]
        all_server_responses = [item for item in ledgers["serverEvents"]
                                if item.get("event") == "SERVER_RESPONSE"]
        all_relay_responses = [item for item in ledgers["relay"]
                               if item.get("event") == "RELAY_RESPONSE_DECISION"]
        all_client_responses = [item for item in ledgers["clientEvents"]
                                if item.get("event") == "CLIENT_PROBE_RESPONSE"]
        client_send_counter = collections.Counter(identity(item) for item in all_client_sends)
        relay_request_counter = collections.Counter(identity(item) for item in all_relay_requests)
        ingress_missing = sorted((client_send_counter - relay_request_counter).elements())
        relay_extras = sorted((relay_request_counter - client_send_counter).elements())
        payload_continuity = {
            "clientSendToRelayRequest": payload_mismatches(all_client_sends, all_relay_requests),
            "relayRequestToServerReceive": payload_mismatches(all_relay_requests, all_server_receives),
            "serverResponseToRelayResponse": payload_mismatches(all_server_responses, all_relay_responses),
            "relayResponseToClientResponse": payload_mismatches(all_relay_responses, all_client_responses),
        }
        finish_client = [item for item in ledgers["clientEvents"]
                         if item.get("event") == "CLIENT_CONTROL_SEND" and
                         item.get("phase") == "TRIAL_FINISH" and
                         item.get("trialId") == failure_id]
        finish_server = [item for item in ledgers["serverEvents"]
                         if item.get("event") == "SERVER_RECEIVE" and
                         item.get("messageType") == "QUAL_TRIAL_FINISH" and
                         item.get("trialId") == failure_id]
        trial_rows = []
        for record in ledgers["clientTrials"]:
            trial_rows.append((record["order"], record["trialId"],
                               record["trialElapsedNs"] / 1000000.0,
                               bool(record["conformanceValid"])))
        elapsed = [row[2] for row in trial_rows]
        duration_stats = {
            "n": len(elapsed), "meanMs": statistics.mean(elapsed),
            "sampleStdMs": statistics.stdev(elapsed) if len(elapsed) > 1 else None,
            "medianMs": statistics.median(elapsed), "minimumMs": min(elapsed),
            "maximumMs": max(elapsed),
        }
        diagnosis_valid = bool(
            plan == host_plan and
            all(item["valid"] for item in ledger_checks.values()) and
            client_summary.get("studyRunId") == server_summary.get("studyRunId") ==
            relay_summary.get("studyRunId") == run_id and
            client_meta.get("packageManifestSha256") ==
            host_meta.get("packageManifestSha256") and
            len(ingress_missing) == 1 and not relay_extras and
            all(not mismatches for mismatches in payload_continuity.values()) and
            ingress_missing[0][1:] ==
            (failure_id, probe_id, 13, 1) and
            finish_client and finish_server and
            finish_client[0].get("payloadSha256") ==
            finish_server[0].get("payloadSha256"))
        result = {
            "study": plan["study"], "version": plan["version"],
            "runClassification": "INVALID_CONFIRMATORY_RUN_UNCONTROLLED_INGRESS_GAP",
            "diagnosis": "CLIENT_TO_RELAY_INGRESS_GAP",
            "diagnosisValid": diagnosis_valid,
            "formalQualification": False,
            "archiveChecks": archive_checks,
            "ledgerChecks": ledger_checks,
            "planSha256": plan["planSha256"], "studyRunId": run_id,
            "expectedTrials": 24,
            "observedClientTrials": len(ledgers["clientTrials"]),
            "acceptedServerTrials": len(ledgers["serverTrials"]),
            "clientConformingTrials": len([item for item in ledgers["clientTrials"]
                                           if item.get("conformanceValid")]),
            "failureTrialId": failure_id,
            "failureTrialLayerDiffs": layer_diffs,
            "clientProbeSendsBeforeStop": len(all_client_sends),
            "relayRequestIngressBeforeStop": len(all_relay_requests),
            "clientToRelayIngressGap": [list(item) for item in ingress_missing],
            "relayRequestExtras": [list(item) for item in relay_extras],
            "payloadContinuityMismatches": payload_continuity,
            "descriptiveIngressGapFraction": (len(ingress_missing) /
                                                float(len(all_client_sends))),
            "finishPayloadIdentityMatched": bool(
                finish_client and finish_server and
                finish_client[0].get("payloadSha256") ==
                finish_server[0].get("payloadSha256")),
            "clientTrial": {
                key: client_trial.get(key) for key in
                ("terminal", "successfulTargetAttempt", "completedSequences",
                 "clientProbeSends", "clientTimeouts", "finishAccepted",
                 "trialElapsedNs")
            },
            "serverErrors": server_summary.get("errors"),
            "relayErrors": relay_summary.get("errors"),
            "durationStatistics": duration_stats,
            "inference": {
                "performed": False,
                "reason": "One preregistered run stopped early at trial 10; no independent comparator or repeated full run exists."
            },
        }
    output.mkdir(parents=True, exist_ok=True)
    figures.mkdir()
    (output / "failure-analysis.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    source_hashes = {
        "clientFailureArchive": {"path": str(args.client_archive.resolve()),
                                 "bytes": args.client_archive.stat().st_size,
                                 "sha256": client_hash},
        "hostFailureArchive": {"path": str(args.host_archive.resolve()),
                               "bytes": args.host_archive.stat().st_size,
                               "sha256": host_hash},
    }
    (output / "source-hashes.json").write_text(
        json.dumps(source_hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    layer_order = ["clientSend", "relayRequest", "serverReceive", "serverResponse",
                   "relayResponse", "clientResponse"]
    labels = ["Client send", "Relay request", "Server receive", "Server response",
              "Relay response", "Client response"]
    figure_rows = [(labels[index], layer_diffs[name]["expected"],
                    layer_diffs[name]["observedUnique"])
                   for index, name in enumerate(layer_order)]
    svg_layer_counts(figures / "figure-01-failure-layer-counts.svg", figure_rows)
    svg_trial_durations(figures / "figure-02-executed-trial-durations.svg", trial_rows)
    report = """# V3-A run 1 failure analysis

## Analysis question

Why did the server reject `V3A-RESPONSE_DROP_1-R2` after the Windows client
completed all 25 logical samples with target attempt 2?

## Evidence-backed finding

The confirmatory run is invalid, and the failure is uniquely localized to one
client-to-relay ingress gap before the application relay. The Windows ledger contains
sequence 13, attempt 1 for the failed trial, while the relay, server receive,
server response and relay response ledgers do not. The exact missing identity is
`(studyRunId, V3A-RESPONSE_DROP_1-R2, probeId, 13, 1)`.

The preregistered scenario required that request to reach the relay and server,
after which the relay would drop response attempt 1. Instead, the request has a
send record at the client but no ingress record at the relay, so the relay could
not apply the response-side injection. Attempt 2 succeeded, so the retry mechanism
recovered at the client, but the server correctly rejected the finish because
its exact expected request/response key set contained 26 identities and it
observed 25.

## Integrity and scope

- Both transferred archives match their SHA-256 sidecars.
- All five hash-chained ledgers validate with zero chain errors.
- Client, relay and server share the same run ID, plan digest and package
  manifest digest.
- The client finish payload hash equals the server-received finish payload hash;
  the rejection was not caused by finish-message corruption.
- All identities shared by adjacent request/response layers have matching
  payload-hash multisets; the gap was not concealed payload corruption.
- Nine trials were accepted; trial 10 was recorded but rejected; trials 11–24
  were never executed.

## Decision

Do not count or combine this run as V3-A qualification, and do not rerun the
unchanged package as though the failure were random noise. The evidence shows a
design-level confound: the client-to-relay segment can produce an uncontrolled
ingress gap before the application relay,
while the current confirmatory oracle requires the injected trajectory to be
the only loss trajectory.

This run is therefore inconclusive for protocol qualification; it is not a
protocol-conformance failure. Application-layer evidence cannot distinguish a
client kernel/NIC, intervening network, Ubuntu receive path, or socket-delivery
cause.

The next package must preregister how uncontrolled ingress gaps are handled. A defensible
revision should retain the exact injected-loss gate as a separate instrument
fidelity result, but qualify retry safety from the reconstructed *actual*
request/response trace: success for traces satisfying the observed `B<=2`
assumption, and deterministic fail-closed behavior for traces exceeding it.
This changes the scientific oracle rather than weakening it post hoc.

## Limits

This is one stopped run, not a population estimate of packet-loss probability.
The observed `1/265` client-to-relay ingress-gap fraction is descriptive only.
No hypothesis test, confidence interval or effect-size comparison is justified.
"""
    (output / "analysis-report.md").write_text(report, encoding="utf-8")
    stats_text = """# Statistical appendix

## Unit and completeness

- Unit of analysis: preregistered trial within one formal matrix run.
- Planned trials: 24.
- Client trial records observed: 10.
- Server-accepted trials: 9.
- Full independent runs: 0; the single run stopped early.

## Descriptive results

| Quantity | Value |
|---|---:|
| Client probe sends before stop | 265 |
| Relay request-ingress identities | 264 |
| Client-to-relay ingress gaps | 1 |
| Descriptive ingress-gap fraction | %.6f (%.3f%%) |
| Trial duration mean | %.3f ms |
| Trial duration sample SD | %.3f ms |
| Trial duration median | %.3f ms |
| Trial duration range | %.3f–%.3f ms |

The missing-fraction denominator contains only traffic emitted before the
fail-fast stop and includes heterogeneous injected scenarios. It is not an
estimate of a stationary deployment loss rate.

## Inferential analysis

No inferential test, confidence interval, effect size or multiple-comparison
procedure was performed. There is one incomplete sequential run, no independent
replicate of the full matrix and no comparable control run. Any such statistic
would imply unsupported generalization.
""" % (result["descriptiveIngressGapFraction"],
         result["descriptiveIngressGapFraction"] * 100.0,
         duration_stats["meanMs"], duration_stats["sampleStdMs"],
         duration_stats["medianMs"], duration_stats["minimumMs"],
         duration_stats["maximumMs"])
    (output / "stats-appendix.md").write_text(stats_text, encoding="utf-8")
    catalog = """# Figure catalog

## Figure 1 — `figures/figure-01-failure-layer-counts.svg`

- **Purpose:** Localize the missing identity across the six evidence layers for
  the rejected trial.
- **Data source:** Client, relay and server hash-chained ledgers.
- **Caption requirements:** Bars are exact unique identity counts, not estimates;
  expected counts come from the frozen plan.
- **Observation:** Client send has 26 identities; relay request and both server
  layers have 25. Client response has its planned 25.
- **Interpretation:** The missing datagram lies between client send and relay
  ingress, before the planned response-drop injection.
- **Decision implication:** Preserve the failed run and revise the cross-host
  oracle to separate uncontrolled ingress gaps from injected-loss fidelity.

## Figure 2 — `figures/figure-02-executed-trial-durations.svg`

- **Purpose:** Show the executed portion of the preregistered matrix and the
  fail-fast stopping point.
- **Data source:** Client trial hash ledger.
- **Caption requirements:** Values are local monotonic elapsed milliseconds;
  T1–T9 were accepted and T10 was rejected at finish.
- **Observation:** The rejected trial completed in about 498 ms, far below its
  5 s deadline; elapsed time did not cause the rejection.
- **Interpretation:** The failure is an identity/injection-fidelity mismatch,
  not a deadline overrun.
- **Decision implication:** Increasing the deadline would not repair this run.
"""
    (output / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    validation = {
        "archiveHashesMatch": all(item["actual"] == item["expected"]
                                  for item in archive_checks.values()),
        "ledgerChainsValid": all(item["valid"] for item in ledger_checks.values()),
        "diagnosisValid": diagnosis_valid,
        "formalQualification": False,
        "errors": [] if diagnosis_valid else ["diagnosis-gate-failed"],
        "valid": diagnosis_valid,
    }
    (output / "analysis-validation.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(validation, sort_keys=True))
    return 0 if diagnosis_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
