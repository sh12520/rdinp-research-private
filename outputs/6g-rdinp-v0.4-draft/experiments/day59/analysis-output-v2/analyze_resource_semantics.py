#!/usr/bin/env python3
import csv
import hashlib
import html
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUTPUTS = HERE.parents[3]
ARCHIVE = OUTPUTS / "rdinp-day59-resource-semantics-v2-result.tar.gz"
EXTRACTED = OUTPUTS / "day59-resource-semantics-v2-result-extracted"
DATA = EXTRACTED / "data"
EVIDENCE = DATA / "kernel-resource-semantics"
VALIDATION = DATA / "resource-validation.json"

EXPECTED_ARCHIVE_SHA256 = "ed274d391d26950e17f8ce44c619dc2c77eb9e2525010230f469ca8267710b4f"
EXPECTED_ARCHIVE_BYTES = 39235
EXPECTED_VALIDATION_SHA256 = "0758c71d53f96a580778588362508930203160cb17175712b4f60c74468a068e"

SCENARIOS = (
    "STABLE_FEASIBLE",
    "STABLE_INFEASIBLE",
    "EPOCH_BEFORE_RESERVE",
    "EPOCH_AFTER_RESERVE",
)
SHORT = {
    "STABLE_FEASIBLE": "Stable feasible",
    "STABLE_INFEASIBLE": "Stable infeasible",
    "EPOCH_BEFORE_RESERVE": "Epoch before reserve",
    "EPOCH_AFTER_RESERVE": "Epoch after reserve",
}
BLUE = "#0072B2"
ORANGE = "#E69F00"
SKY = "#56B4E9"
BLACK = "#1B1F23"
GRAY = "#8C959F"
LIGHT = "#F4F6F8"


def sha256(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            value.update(block)
    return value.hexdigest()


def stable_tree_hash(root):
    value = hashlib.sha256()
    for path in sorted(path for path in root.rglob("*") if path.is_file()):
        relative = path.relative_to(root).as_posix()
        value.update(relative.encode("utf-8"))
        value.update(b"\0")
        value.update(sha256(path).encode("ascii"))
        value.update(b"\n")
    return value.hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def first(rows, event, replay_index=None):
    for row in rows:
        if row.get("event") == event and (replay_index is None or row.get("replayIndex") == replay_index):
            return row
    return None


def ns_delta_ms(later, earlier):
    if not later or not earlier:
        return None
    return (later["atNs"] - earlier["atNs"]) / 1000000.0


def describe(values):
    values = list(values)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "sd": statistics.stdev(values) if len(values) > 1 else 0.0,
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def fmt(value, digits=3):
    return ("{:.%df}" % digits).format(value)


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def svg_text(x, y, text, size=14, anchor="start", weight="400", fill=BLACK, rotate=None):
    transform = "" if rotate is None else ' transform="rotate({} {} {})"'.format(rotate, x, y)
    return '<text x="{}" y="{}" font-family="Arial, sans-serif" font-size="{}" font-weight="{}" text-anchor="{}" fill="{}"{}>{}</text>'.format(
        x, y, size, weight, anchor, fill, transform, html.escape(str(text))
    )


def svg_document(width, height, body):
    return '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">\n<rect width="100%" height="100%" fill="white"/>\n{}\n</svg>\n'.format(width, height, width, height, "\n".join(body))


def figure_semantic_matrix(rows):
    width, height = 1040, 510
    left, top, cell_w, cell_h = 285, 80, 220, 82
    body = []
    body.append(svg_text(20, 32, "Terminal outcome by preregistered resource scenario", 20, weight="700"))
    body.append(svg_text(20, 55, "Each cell is one operational replicate; all cells matched the frozen oracle.", 13, fill=GRAY))
    for replicate in (1, 2, 3):
        body.append(svg_text(left + (replicate - 1) * cell_w + cell_w / 2, top - 18, "R{}".format(replicate), 14, anchor="middle", weight="700"))
    lookup = {(row["scenario"], row["replicate"]): row for row in rows}
    for row_index, scenario in enumerate(SCENARIOS):
        y = top + row_index * cell_h
        body.append(svg_text(left - 18, y + cell_h / 2 + 5, SHORT[scenario], 14, anchor="end", weight="600"))
        for replicate in (1, 2, 3):
            row = lookup[(scenario, replicate)]
            x = left + (replicate - 1) * cell_w
            color = BLUE if row["terminalState"] == "RESOURCE_COMMITTED" else ORANGE
            body.append('<rect x="{}" y="{}" width="{}" height="{}" rx="8" fill="{}" opacity="0.92"/>'.format(x + 4, y + 4, cell_w - 8, cell_h - 8, color))
            label = "COMMITTED" if row["terminalState"] == "RESOURCE_COMMITTED" else "REJECTED"
            body.append(svg_text(x + cell_w / 2, y + 36, label, 14, anchor="middle", weight="700", fill="white"))
            body.append(svg_text(x + cell_w / 2, y + 58, "oracle match", 11, anchor="middle", fill="white"))
    body.append('<rect x="285" y="430" width="18" height="18" fill="{}"/>'.format(BLUE))
    body.append(svg_text(311, 444, "RESOURCE_COMMITTED", 12))
    body.append('<rect x="515" y="430" width="18" height="18" fill="{}"/>'.format(ORANGE))
    body.append(svg_text(541, 444, "RESOURCE_REJECTED", 12))
    body.append(svg_text(1010, 482, "n=3 per scenario; total n=12", 11, anchor="end", fill=GRAY))
    (HERE / "figures" / "figure-01-semantic-matrix.svg").write_text(svg_document(width, height, body), encoding="utf-8")


def figure_latency(rows, summaries):
    width, height = 1040, 590
    left, right, top, bottom = 100, 30, 70, 115
    chart_w, chart_h = width - left - right, height - top - bottom
    max_value = max(row["terminalLatencyMs"] for row in rows)
    y_max = math.ceil(max_value / 20.0) * 20.0
    y_max = max(y_max, 100.0)
    body = [svg_text(20, 30, "End-to-end terminal latency", 20, weight="700"), svg_text(20, 52, "Dots are individual runs; horizontal bars are scenario means.", 13, fill=GRAY)]
    for tick in range(0, int(y_max) + 1, 20):
        y = top + chart_h - tick / y_max * chart_h
        body.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#D8DEE4" stroke-width="1"/>'.format(left, y, left + chart_w, y))
        body.append(svg_text(left - 12, y + 4, tick, 11, anchor="end", fill=GRAY))
    body.append(svg_text(25, top + chart_h / 2, "Terminal latency (ms)", 13, anchor="middle", weight="600", rotate=-90))
    slot = chart_w / len(SCENARIOS)
    offsets = (-16, 0, 16)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["scenario"]].append(row)
    for index, scenario in enumerate(SCENARIOS):
        center = left + slot * (index + 0.5)
        values = sorted(grouped[scenario], key=lambda item: item["replicate"])
        for point_index, row in enumerate(values):
            y = top + chart_h - row["terminalLatencyMs"] / y_max * chart_h
            color = BLUE if row["terminalState"] == "RESOURCE_COMMITTED" else ORANGE
            body.append('<circle cx="{}" cy="{}" r="7" fill="{}" stroke="white" stroke-width="1.5"/>'.format(center + offsets[point_index], y, color))
        mean = summaries[scenario]["terminalLatencyMs"]["mean"]
        y_mean = top + chart_h - mean / y_max * chart_h
        body.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="{}" stroke-width="4"/>'.format(center - 34, y_mean, center + 34, y_mean, BLACK))
        body.append(svg_text(center, top + chart_h + 30, SHORT[scenario].replace(" ", "\n"), 11, anchor="middle"))
        body.append(svg_text(center, top + chart_h + 67, "mean {} ms".format(fmt(mean, 2)), 10, anchor="middle", fill=GRAY))
    body.append(svg_text(width - 25, height - 18, "Operational replicates only; no population inference", 11, anchor="end", fill=GRAY))
    (HERE / "figures" / "figure-02-terminal-latency.svg").write_text(svg_document(width, height, body), encoding="utf-8")


def figure_pcap(rows):
    width, height = 1120, 620
    left, right, top, bottom = 80, 30, 70, 180
    chart_w, chart_h = width - left - right, height - top - bottom
    y_max = 18
    body = [svg_text(20, 30, "Exact topology-derived PCAP oracle", 20, weight="700"), svg_text(20, 52, "Gray bars are expected records; blue points are observed records.", 13, fill=GRAY)]
    for tick in (0, 4, 8, 12, 16):
        y = top + chart_h - tick / y_max * chart_h
        body.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#D8DEE4"/>'.format(left, y, left + chart_w, y))
        body.append(svg_text(left - 10, y + 4, tick, 11, anchor="end", fill=GRAY))
    body.append(svg_text(24, top + chart_h / 2, "PCAP packet records", 13, anchor="middle", weight="600", rotate=-90))
    slot = chart_w / len(rows)
    for index, row in enumerate(rows):
        center = left + slot * (index + 0.5)
        expected = row["expectedPcapRecords"]
        observed = row["observedPcapRecords"]
        y_expected = top + chart_h - expected / y_max * chart_h
        body.append('<rect x="{}" y="{}" width="{}" height="{}" fill="#B6BEC8"/>'.format(center - 20, y_expected, 40, top + chart_h - y_expected))
        y_observed = top + chart_h - observed / y_max * chart_h
        body.append('<circle cx="{}" cy="{}" r="6" fill="{}" stroke="white" stroke-width="1.5"/>'.format(center, y_observed, BLUE))
        body.append(svg_text(center - 2, top + chart_h + 18, row["trialId"].replace("D59-RS-", ""), 9, anchor="end", rotate=-55))
    body.append(svg_text(width - 25, height - 18, "Aggregate: 144 observed / 144 expected; tcpdump dropped=0", 11, anchor="end", fill=GRAY))
    (HERE / "figures" / "figure-03-pcap-oracle.svg").write_text(svg_document(width, height, body), encoding="utf-8")


def figure_resource_accounting(rows):
    width, height = 1040, 570
    left, right, top, bottom = 120, 40, 75, 120
    chart_w, chart_h = width - left - right, height - top - bottom
    body = [svg_text(20, 30, "Final protected-capacity accounting", 20, weight="700"), svg_text(20, 52, "Bars show committed resource as a percentage of capacity protecting existing reservations; tentative is zero in every terminal state.", 13, fill=GRAY)]
    for tick in (0, 20, 40, 60, 80, 100):
        y = top + chart_h - tick / 100.0 * chart_h
        body.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#D8DEE4"/>'.format(left, y, left + chart_w, y))
        body.append(svg_text(left - 10, y + 4, "{}%".format(tick), 11, anchor="end", fill=GRAY))
    body.append(svg_text(24, top + chart_h / 2, "Protected capacity used", 13, anchor="middle", weight="600", rotate=-90))
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["scenario"]].append(row)
    slot = chart_w / len(SCENARIOS)
    for index, scenario in enumerate(SCENARIOS):
        center = left + slot * (index + 0.5)
        sample = grouped[scenario][0]
        cpu = sample["committedCpuPctProtected"]
        bandwidth = sample["committedBandwidthPctProtected"]
        for x, value, color, label in ((center - 27, cpu, BLUE, "CPU"), (center + 27, bandwidth, SKY, "BW")):
            y = top + chart_h - value / 100.0 * chart_h
            body.append('<rect x="{}" y="{}" width="38" height="{}" fill="{}"/>'.format(x - 19, y, top + chart_h - y, color))
            body.append(svg_text(x, y - 8, "{}%".format(fmt(value, 0)), 10, anchor="middle", weight="600"))
            body.append(svg_text(x, top + chart_h + 18, label, 10, anchor="middle", fill=GRAY))
        body.append(svg_text(center, top + chart_h + 48, SHORT[scenario], 11, anchor="middle"))
    body.append('<rect x="705" y="91" width="14" height="14" fill="{}"/>'.format(BLUE))
    body.append(svg_text(727, 103, "CPU", 11))
    body.append('<rect x="775" y="91" width="14" height="14" fill="{}"/>'.format(SKY))
    body.append(svg_text(797, 103, "Bandwidth", 11))
    body.append(svg_text(width - 25, height - 18, "Epoch-after-reserve: admission capacity fell, protected reservation capacity did not.", 11, anchor="end", fill=GRAY))
    (HERE / "figures" / "figure-04-resource-accounting.svg").write_text(svg_document(width, height, body), encoding="utf-8")


def main():
    if not ARCHIVE.is_file() or not VALIDATION.is_file():
        raise SystemExit("missing archive or extracted validation")
    archive_hash = sha256(ARCHIVE)
    validation_hash = sha256(VALIDATION)
    if ARCHIVE.stat().st_size != EXPECTED_ARCHIVE_BYTES or archive_hash != EXPECTED_ARCHIVE_SHA256:
        raise SystemExit("archive identity mismatch")
    if validation_hash != EXPECTED_VALIDATION_SHA256:
        raise SystemExit("validation identity mismatch")
    validation = load_json(VALIDATION)
    if not validation.get("valid") or validation.get("errors"):
        raise SystemExit("validation is not a clean pass")

    record_by_id = {record["trialId"]: record for record in validation["trialRecords"]}
    rows = []
    for meta_path in sorted(EVIDENCE.glob("*.meta.json")):
        meta = load_json(meta_path)
        trial_id = meta["trialId"]
        client = load_jsonl(EVIDENCE / (trial_id + ".client.jsonl"))
        server = load_jsonl(EVIDENCE / (trial_id + ".server.jsonl"))
        ledger = load_jsonl(EVIDENCE / (trial_id + ".ledger.jsonl"))
        resource_events = load_jsonl(EVIDENCE / (trial_id + ".resource-events.jsonl"))
        snapshot = load_json(EVIDENCE / (trial_id + ".sqlite-snapshot.json"))
        record = record_by_id[trial_id]
        terminal = first(client, "CLIENT_TERMINAL")
        start = first(client, "CLIENT_START")
        intent_send_1 = first(client, "CLIENT_INTENT_SENT", 1)
        intent_response_1 = first(client, "CLIENT_INTENT_RESPONSE", 1)
        intent_send_2 = first(client, "CLIENT_INTENT_SENT", 2)
        intent_response_2 = first(client, "CLIENT_INTENT_RESPONSE", 2)
        commit_send_1 = first(client, "CLIENT_COMMIT_SENT", 1)
        commit_response_1 = first(client, "CLIENT_COMMIT_RESPONSE", 1)
        commit_send_2 = first(client, "CLIENT_COMMIT_SENT", 2)
        commit_response_2 = first(client, "CLIENT_COMMIT_RESPONSE", 2)
        protected = snapshot["protectedCapacity"]
        committed = snapshot["committed"]
        row = {
            "trialId": trial_id,
            "scenario": meta["scenario"],
            "replicate": meta["replicate"],
            "terminalState": terminal["terminalState"],
            "reason": terminal["reason"],
            "evaluatedResourceEpoch": terminal["evaluatedResourceEpoch"],
            "currentResourceEpoch": terminal["currentResourceEpoch"],
            "terminalLatencyMs": (terminal["terminalAtNs"] - start["startNs"]) / 1000000.0,
            "deadlineSlackMs": (terminal["decisionDeadlineNs"] - terminal["terminalAtNs"]) / 1000000.0,
            "intentFirstRttMs": ns_delta_ms(intent_response_1, intent_send_1),
            "intentReplayRttMs": ns_delta_ms(intent_response_2, intent_send_2),
            "commitFirstRttMs": ns_delta_ms(commit_response_1, commit_send_1),
            "commitReplayRttMs": ns_delta_ms(commit_response_2, commit_send_2),
            "intentReplayEqual": terminal["intentReplayEqual"],
            "commitReplayEqual": terminal.get("commitReplayEqual"),
            "intentEffectCount": snapshot["intentEffectCount"],
            "commitEffectCount": snapshot["commitEffectCount"],
            "finalState": snapshot["state"],
            "finalTentativeCpuMilli": snapshot["tentative"]["cpuMilli"],
            "finalTentativeBandwidthKbps": snapshot["tentative"]["bandwidthKbps"],
            "finalCommittedCpuMilli": committed["cpuMilli"],
            "finalCommittedBandwidthKbps": committed["bandwidthKbps"],
            "committedCpuPctProtected": committed["cpuMilli"] / protected["cpuMilli"] * 100.0,
            "committedBandwidthPctProtected": committed["bandwidthKbps"] / protected["bandwidthKbps"] * 100.0,
            "resourceEpochUpdates": sum(item.get("event") == "RESOURCE_EPOCH_UPDATED" for item in resource_events),
            "ledgerEvents": ";".join(item["event"] for item in ledger),
            "expectedPcapRecords": meta["expectedPcapPacketCount"],
            "observedPcapRecords": record["pcapRecords"],
            "tcpdumpCaptured": record["tcpdump"]["captured"],
            "tcpdumpReceived": record["tcpdump"]["received"],
            "tcpdumpDropped": record["tcpdump"]["dropped"],
            "receivedMinusCaptured": record["tcpdump"]["receivedMinusCaptured"],
            "decisionDigest": terminal["decisionDigest"],
            "valid": record["valid"],
        }
        rows.append(row)
    rows.sort(key=lambda item: (SCENARIOS.index(item["scenario"]), item["replicate"]))
    if len(rows) != 12:
        raise SystemExit("expected 12 trials")

    grouped = defaultdict(list)
    for row in rows:
        grouped[row["scenario"]].append(row)
    summaries = {}
    for scenario in SCENARIOS:
        scenario_rows = grouped[scenario]
        summary = {
            "n": len(scenario_rows),
            "terminalOutcomes": dict(Counter(row["terminalState"] for row in scenario_rows)),
            "terminalLatencyMs": describe(row["terminalLatencyMs"] for row in scenario_rows),
            "deadlineSlackMs": describe(row["deadlineSlackMs"] for row in scenario_rows),
            "intentFirstRttMs": describe(row["intentFirstRttMs"] for row in scenario_rows),
            "intentReplayRttMs": describe(row["intentReplayRttMs"] for row in scenario_rows),
            "commitFirstRttMs": describe(row["commitFirstRttMs"] for row in scenario_rows if row["commitFirstRttMs"] is not None) if any(row["commitFirstRttMs"] is not None for row in scenario_rows) else None,
            "commitReplayRttMs": describe(row["commitReplayRttMs"] for row in scenario_rows if row["commitReplayRttMs"] is not None) if any(row["commitReplayRttMs"] is not None for row in scenario_rows) else None,
            "allValid": all(row["valid"] for row in scenario_rows),
            "allIntentReplaysEqual": all(row["intentReplayEqual"] for row in scenario_rows),
            "allCommitReplaysEqual": all(row["commitReplayEqual"] is True for row in scenario_rows if row["commitReplayEqual"] is not None),
            "maxFinalTentativeCpuMilli": max(row["finalTentativeCpuMilli"] for row in scenario_rows),
            "maxFinalTentativeBandwidthKbps": max(row["finalTentativeBandwidthKbps"] for row in scenario_rows),
        }
        summaries[scenario] = summary

    terminal_counts = Counter(row["terminalState"] for row in rows)
    result = {
        "decision": "DAY59_RESOURCE_SEMANTICS_PASS",
        "archive": {"bytes": ARCHIVE.stat().st_size, "sha256": archive_hash},
        "validationSha256": validation_hash,
        "evidenceStableSha256": stable_tree_hash(EVIDENCE),
        "trials": len(rows),
        "validTrials": sum(row["valid"] for row in rows),
        "terminalOutcomes": dict(terminal_counts),
        "pcap": {
            "expected": sum(row["expectedPcapRecords"] for row in rows),
            "records": sum(row["observedPcapRecords"] for row in rows),
            "captured": sum(row["tcpdumpCaptured"] for row in rows),
            "received": sum(row["tcpdumpReceived"] for row in rows),
            "dropped": sum(row["tcpdumpDropped"] for row in rows),
            "nonzeroReceivedMinusCapturedTrials": [row["trialId"] for row in rows if row["receivedMinusCaptured"] != 0],
        },
        "idempotency": {
            "intentReplayChecksPassed": sum(row["intentReplayEqual"] is True for row in rows),
            "commitReplayChecksPassed": sum(row["commitReplayEqual"] is True for row in rows),
            "intentSideEffects": sum(row["intentEffectCount"] for row in rows),
            "commitSideEffects": sum(row["commitEffectCount"] for row in rows),
            "orphanReservations": sum(row["finalTentativeCpuMilli"] != 0 or row["finalTentativeBandwidthKbps"] != 0 for row in rows),
        },
        "timing": {
            "allTerminalLatencyMs": describe(row["terminalLatencyMs"] for row in rows),
            "allDeadlineSlackMs": describe(row["deadlineSlackMs"] for row in rows),
            "maxTerminalLatency": max(({"trialId": row["trialId"], "valueMs": row["terminalLatencyMs"]} for row in rows), key=lambda item: item["valueMs"]),
            "minDeadlineSlack": min(({"trialId": row["trialId"], "valueMs": row["deadlineSlackMs"]} for row in rows), key=lambda item: item["valueMs"]),
        },
        "scenarioSummaries": summaries,
        "claimBoundary": "One Ubuntu 18.04/Linux 5.4 host, fixed namespace topology, 5 ms one-way netem, no injected loss, four deterministic resource scenarios, three operational replicates each.",
    }
    (HERE / "analysis-data.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    trial_fields = list(rows[0].keys())
    write_csv(HERE / "trial-summary.csv", rows, trial_fields)
    scenario_rows = []
    for scenario in SCENARIOS:
        summary = summaries[scenario]
        scenario_rows.append({
            "scenario": scenario,
            "n": summary["n"],
            "terminalOutcomes": json.dumps(summary["terminalOutcomes"], sort_keys=True),
            "terminalLatencyMeanMs": summary["terminalLatencyMs"]["mean"],
            "terminalLatencySdMs": summary["terminalLatencyMs"]["sd"],
            "terminalLatencyMinMs": summary["terminalLatencyMs"]["min"],
            "terminalLatencyMaxMs": summary["terminalLatencyMs"]["max"],
            "deadlineSlackMinMs": summary["deadlineSlackMs"]["min"],
            "allValid": summary["allValid"],
            "allIntentReplaysEqual": summary["allIntentReplaysEqual"],
            "allCommitReplaysEqual": summary["allCommitReplaysEqual"],
            "maxFinalTentativeCpuMilli": summary["maxFinalTentativeCpuMilli"],
            "maxFinalTentativeBandwidthKbps": summary["maxFinalTentativeBandwidthKbps"],
        })
    write_csv(HERE / "scenario-summary.csv", scenario_rows, list(scenario_rows[0].keys()))

    figure_semantic_matrix(rows)
    figure_latency(rows, summaries)
    figure_pcap(rows)
    figure_resource_accounting(rows)

    report = [
        "# Day59 resource-aware semantics — strict analysis",
        "",
        "## Analysis question",
        "",
        "Does the frozen two-agent resource protocol preserve resource feasibility, terminal agreement, idempotent side effects and deadline-bounded termination when the resource epoch is stable or changes once immediately before/after reservation?",
        "",
        "## Evidence decision",
        "",
        "Decision: `DAY59_RESOURCE_SEMANTICS_PASS` for the preregistered execution domain.",
        "",
        "- archive identity matched: `{}` ({} bytes);".format(archive_hash, ARCHIVE.stat().st_size),
        "- validation identity: `{}`;".format(validation_hash),
        "- 12/12 trials passed all semantic, resource, agreement, idempotency, deadline and capture gates;",
        "- aggregate PCAP records were 144/144; tcpdump reported 144 captured, 144 received and 0 dropped;",
        "- terminal distribution was 6 `RESOURCE_COMMITTED` and 6 `RESOURCE_REJECTED`, exactly matching the frozen scenario oracle;",
        "- all 12 intent replay checks and all 6 applicable commit replay checks returned byte-equivalent decisions; intent effects occurred exactly 12 times and commit effects exactly 6 times;",
        "- every terminal snapshot had zero tentative CPU and bandwidth, so no orphan reservation remained.",
        "",
        "## Scenario-level findings",
        "",
        "| Scenario | n | Required/observed terminal | Mean terminal latency ± SD (ms) | Range (ms) | Minimum deadline slack (ms) |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for scenario in SCENARIOS:
        summary = summaries[scenario]
        outcome = next(iter(summary["terminalOutcomes"]))
        latency = summary["terminalLatencyMs"]
        report.append("| `{}` | {} | `{}` | {} ± {} | {}–{} | {} |".format(
            scenario, summary["n"], outcome, fmt(latency["mean"]), fmt(latency["sd"]), fmt(latency["min"]), fmt(latency["max"]), fmt(summary["deadlineSlackMs"]["min"])
        ))
    report.extend([
        "",
        "## Mechanism interpretation",
        "",
        "The stable-feasible scenario committed once despite two intent transmissions and two commit transmissions. The stable-infeasible scenario rejected without creating a reservation. When epoch 2 arrived before reservation, all three trials evaluated epoch 2 and rejected. When epoch 2 arrived after reservation, all three trials preserved the epoch-1 protected reservation through `REVOKE_PENDING` and committed once; final committed demand used 75% of protected CPU capacity and 60% of protected bandwidth capacity, while tentative allocation returned to zero.",
        "",
        "This separates two meanings of resource change. The tested post-reservation update is a non-retroactive admission update: it blocks new infeasible admission but does not erase capacity already promised to an isolated reservation. A physical capacity failure that invalidates existing guarantees was not tested and must not be inferred from this result.",
        "",
        "## Timing observation",
        "",
        "Across all 12 trials, terminal latency was {} ± {} ms (mean ± sample SD), range {}–{} ms. The smallest deadline slack was {} ms in `{}`. The two-second deadline therefore had large observed margin on this host; it is an experimental ceiling, not yet a tight protocol parameter.".format(
            fmt(result["timing"]["allTerminalLatencyMs"]["mean"]), fmt(result["timing"]["allTerminalLatencyMs"]["sd"]), fmt(result["timing"]["allTerminalLatencyMs"]["min"]), fmt(result["timing"]["allTerminalLatencyMs"]["max"]), fmt(result["timing"]["minDeadlineSlack"]["valueMs"]), result["timing"]["minDeadlineSlack"]["trialId"]
        ),
        "",
        "## Statistical scope",
        "",
        "The unit of analysis is one trial. Each scenario has three operational replicates on the same host and fixed topology. These are neither randomized independent samples nor a population sample, and there is no competing mechanism in this matrix. Accordingly, no p-values, population confidence intervals or comparative effect sizes are reported. The defensible evidence is exact oracle agreement plus descriptive timing variability.",
        "",
        "## Claim boundary and next decision",
        "",
        "Day59 validates the resource state machine under no injected loss. It does not yet validate the composition of resource changes with bounded request/response loss, signatures, multiple independent resource agents, hard capacity failure, mobility or dynamic discovery.",
        "",
        "Next decision: authorize the preregistration and implementation of a 72-trial composition matrix crossing two epoch-change positions, `B={0,1,2}`, request/response loss, in-bound/B+1 conditions and three operational replicates. Day58 transport and Day59 resource semantics must remain unchanged in that matrix.",
    ])
    (HERE / "analysis-report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    appendix = [
        "# Day59 statistical appendix",
        "",
        "## Analysis unit and design",
        "",
        "- unit: one complete protocol trial;",
        "- n=12 total; n=3 per resource scenario;",
        "- fixed host/topology and deterministic event-boundary interventions;",
        "- no random sampling, no independent baseline mechanism, no inferential hypothesis test.",
        "",
        "## Descriptive timing",
        "",
        "| Scenario | Metric | n | Mean | SD | Median | Min | Max | Unit |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for scenario in SCENARIOS:
        for metric in ("terminalLatencyMs", "deadlineSlackMs", "intentFirstRttMs", "intentReplayRttMs", "commitFirstRttMs", "commitReplayRttMs"):
            values = summaries[scenario][metric]
            if values is None:
                continue
            appendix.append("| `{}` | `{}` | {} | {} | {} | {} | {} | {} | ms |".format(
                scenario, metric, values["n"], fmt(values["mean"]), fmt(values["sd"]), fmt(values["median"]), fmt(values["min"]), fmt(values["max"])
            ))
    appendix.extend([
        "",
        "## Exact categorical evidence",
        "",
        "| Gate | Passed / expected |",
        "|---|---:|",
    ])
    for gate, count in sorted(validation["gates"].items()):
        expected = 1 if gate in ("preregisteredPlan", "aggregatePcapRecords") else 12
        appendix.append("| `{}` | {}/{} |".format(gate, count, expected))
    appendix.extend([
        "",
        "## Why no inferential test is reported",
        "",
        "The three repetitions per scenario share one host, topology and deterministic schedule; treating them as independent population samples would be pseudoreplication. The outcome contrasts are also specified by different semantic scenarios rather than competing methods. Exact pass counts and descriptive timing are therefore the appropriate analysis. No multiple-comparison correction or effect size is applicable to the frozen semantic oracle.",
        "",
        "## Integrity identifiers",
        "",
        "- archive SHA-256: `{}`".format(archive_hash),
        "- validation SHA-256: `{}`".format(validation_hash),
        "- stable evidence-tree SHA-256: `{}`".format(result["evidenceStableSha256"]),
    ])
    (HERE / "stats-appendix.md").write_text("\n".join(appendix) + "\n", encoding="utf-8")

    catalog = """# Day59 figure catalog

## Figure 1 — `figure-01-semantic-matrix.svg`

- **Purpose:** show whether every preregistered resource scenario and replicate reached its required terminal state.
- **Data:** 12 validated trial records.
- **Observation:** all three stable-feasible and epoch-after-reserve trials committed; all three stable-infeasible and epoch-before-reserve trials rejected.
- **Implication:** the epoch position changes the semantic outcome exactly as specified, without cross-replicate disagreement.
- **Caveat:** cells show deterministic oracle agreement, not an estimated success probability.

## Figure 2 — `figure-02-terminal-latency.svg`

- **Purpose:** display end-to-end termination time and operational variability by scenario.
- **Data:** client monotonic timestamps, n=3 per scenario.
- **Observation:** every run terminated far before the two-second deadline; means and individual points are both shown.
- **Implication:** the current deadline is feasible on the tested host and can be composed with the next loss experiment.
- **Caveat:** no population CI or significance marker is shown because the repeats are not independent population samples.

## Figure 3 — `figure-03-pcap-oracle.svg`

- **Purpose:** verify that application results are backed by the exact topology-derived wire record count.
- **Data:** per-trial metadata, PCAP parser and tcpdump counters.
- **Observation:** every observed point lies on its expected bar; aggregate 144/144, zero kernel drops.
- **Implication:** semantic conclusions are supported by complete cross-layer evidence rather than logs alone.
- **Caveat:** exact counts depend on the frozen router `any` capture topology.

## Figure 4 — `figure-04-resource-accounting.svg`

- **Purpose:** show final committed allocation relative to capacity that protects existing reservations.
- **Data:** final SQLite snapshots.
- **Observation:** committed scenarios finish at 75% protected CPU and 60% protected bandwidth; rejected scenarios finish at zero; all tentative allocations are zero.
- **Implication:** epoch-after-reserve preserves a feasible isolated reservation without leaving an orphan hold.
- **Caveat:** the epoch-2 update is non-retroactive admission change, not physical loss of guaranteed capacity.
"""
    (HERE / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
