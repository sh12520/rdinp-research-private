#!/usr/bin/env python3
"""Independent read-only analysis of the downloaded 72-trial Day60 evidence."""

import argparse
import csv
import hashlib
import json
import math
import sqlite3
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ZERO = {"cpuMilli": 0, "bandwidthKbps": 0}
REQUESTED = {"cpuMilli": 3000, "bandwidthKbps": 12000}


def describe(values):
    ordered = sorted(values)
    return {
        "n": len(values),
        "min": min(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "max": max(values),
        "sampleStd": statistics.stdev(values) if len(values) > 1 else 0.0,
    }


def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def svg_header(width, height, title, desc):
    return [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}" role="img">'.format(width, height, width, height),
        "<title>{}</title>".format(title),
        "<desc>{}</desc>".format(desc),
        '<rect width="100%" height="100%" fill="#fff"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#202124}.axis{stroke:#333;stroke-width:1.5}.grid{stroke:#ddd;stroke-width:1}.tick{font-size:12px}.label{font-size:14px}.note{font-size:12px}</style>',
    ]


def slack_figure(rows, path):
    width, height = 800, 470
    lines = svg_header(width, height, "Per-trial deadline slack", "All 72 individual server diagnostic trials, grouped by B. Colors encode terminal state. Every point is above zero.")
    x0, y0, chart_w, chart_h = 80, 35, 650, 340
    ymax = math.ceil(max(row["deadlineSlackMs"] for row in rows) / 50.0) * 50
    for value in range(0, int(ymax) + 1, 50):
        y = y0 + chart_h - value / ymax * chart_h
        lines.append('<line class="grid" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y, x0 + chart_w))
        lines.append('<text class="tick" x="70" y="{}" text-anchor="end">{}</text>'.format(y + 4, value))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{0}" y2="{2}"/>'.format(x0, y0, y0 + chart_h))
    lines.append('<line class="axis" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y0 + chart_h, x0 + chart_w))
    colors = {"ASSUMPTION_BOUND_EXCEEDED": "#0072B2", "RESOURCE_COMMITTED": "#009E73", "RESOURCE_REJECTED": "#E69F00"}
    centers = {0: 190, 1: 405, 2: 620}
    per_b = defaultdict(list)
    for row in rows:
        per_b[row["B"]].append(row)
    for bound in (0, 1, 2):
        ordered = sorted(per_b[bound], key=lambda row: row["trialId"])
        for index, row in enumerate(ordered):
            x = centers[bound] - 75 + index * 6.5
            y = y0 + chart_h - row["deadlineSlackMs"] / ymax * chart_h
            lines.append('<circle cx="{:.2f}" cy="{:.2f}" r="4" fill="{}" stroke="#222" stroke-width="0.5"/>'.format(x, y, colors[row["status"]]))
        lines.append('<text class="label" x="{}" y="402" text-anchor="middle">B={}</text>'.format(centers[bound], bound))
    lines.append('<text class="label" transform="translate(20 210) rotate(-90)" text-anchor="middle">Deadline slack (ms)</text>')
    labels = [("Bound exceeded", "#0072B2"), ("Committed", "#009E73"), ("Rejected", "#E69F00")]
    for index, (label, color) in enumerate(labels):
        x = 125 + index * 190
        lines.append('<circle cx="{}" cy="442" r="5" fill="{}"/><text class="note" x="{}" y="446">{}</text>'.format(x, color, x + 12, label))
    lines.append('</svg>')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def jitter_figure(rows, path):
    width, height = 800, 450
    lines = svg_header(width, height, "Initial send jitter by B", "All 72 individual maximum send-jitter observations. The declared bound is 20 ms.")
    x0, y0, chart_w, chart_h = 80, 35, 650, 320
    for value in range(0, 21, 5):
        y = y0 + chart_h - value / 20.0 * chart_h
        lines.append('<line class="grid" x1="{0}" y1="{1}" x2="{2}" y2="{1}"/>'.format(x0, y, x0 + chart_w))
        lines.append('<text class="tick" x="70" y="{}" text-anchor="end">{}</text>'.format(y + 4, value))
    lines.append('<line x1="{0}" y1="{1}" x2="{2}" y2="{1}" stroke="#D55E00" stroke-width="2" stroke-dasharray="8 5"/>'.format(x0, y0, x0 + chart_w))
    lines.append('<text class="note" x="{}" y="{}" text-anchor="end">declared 20 ms bound</text>'.format(x0 + chart_w, y0 - 7))
    centers = {0: 190, 1: 405, 2: 620}
    per_b = defaultdict(list)
    for row in rows:
        per_b[row["B"]].append(row)
    for bound in (0, 1, 2):
        ordered = sorted(per_b[bound], key=lambda row: row["trialId"])
        for index, row in enumerate(ordered):
            x = centers[bound] - 75 + index * 6.5
            y = y0 + chart_h - row["maxSendJitterMs"] / 20.0 * chart_h
            lines.append('<circle cx="{:.2f}" cy="{:.2f}" r="4" fill="#56B4E9" stroke="#222" stroke-width="0.5"/>'.format(x, y))
        lines.append('<text class="label" x="{}" y="385" text-anchor="middle">B={}</text>'.format(centers[bound], bound))
    lines.append('<text class="label" transform="translate(20 200) rotate(-90)" text-anchor="middle">Maximum send jitter (ms)</text>')
    lines.append('</svg>')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("refusing to overwrite analysis output")
    args.output.mkdir(parents=True)
    figures = args.output / "figures"
    figures.mkdir()

    evidence = args.evidence_root.resolve()
    extraction = evidence.parent
    plan_doc = json.loads((extraction / "runtime-v2" / "candidate-plan.json").read_text(encoding="utf-8"))
    plans = {row["trialId"]: row for row in plan_doc["rows"]}
    errors = []
    rows = []
    required = {"client.json", "server.json", "relay.json", "validation.json", "ledger.sqlite"}
    trial_dirs = sorted(path for path in evidence.iterdir() if path.is_dir() and path.name.startswith("D60-"))
    if len(trial_dirs) != 72:
        errors.append("trial-directory-count:{}".format(len(trial_dirs)))

    context = json.loads((evidence / "run-context.json").read_text(encoding="utf-8"))
    for name, expected in context["sourceSha256"].items():
        target = args.source_root / name
        actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
        if actual != expected:
            errors.append("source-hash:{}".format(name))
    if hashlib.sha256((extraction / "runtime-v2" / "candidate-plan.json").read_bytes()).hexdigest() != context["candidatePlanSha256"]:
        errors.append("candidate-plan-hash")
    if hashlib.sha256((extraction / "matrix-plan.json").read_bytes()).hexdigest() != context["originalMatrixSha256"]:
        errors.append("original-plan-hash")

    for directory in trial_dirs:
        trial_id = directory.name
        plan = plans.get(trial_id)
        if plan is None:
            errors.append("unplanned-trial:" + trial_id)
            continue
        present = {path.name for path in directory.iterdir() if path.is_file()}
        if present != required:
            errors.append("file-set:{}:{}".format(trial_id, sorted(present)))
            continue
        validation = json.loads((directory / "validation.json").read_text(encoding="utf-8"))
        client = json.loads((directory / "client.json").read_text(encoding="utf-8"))
        server = json.loads((directory / "server.json").read_text(encoding="utf-8"))
        relay = json.loads((directory / "relay.json").read_text(encoding="utf-8"))
        snapshot = server["snapshot"]
        connection = sqlite3.connect(str(directory / "ledger.sqlite"))
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        connection.close()
        if integrity != "ok":
            errors.append("sqlite-integrity:" + trial_id)
        expected_reason = plan["expectedReason"]
        for label, ok in (
            ("validator", validation["valid"] and not validation["errors"]),
            ("identity", validation["trialId"] == trial_id == client["trialId"] == snapshot["trialId"]),
            ("status", client["status"] == validation["status"] == plan["expectedOutcome"]),
            ("reason", client["reason"] == validation["clientReason"] == expected_reason),
            ("deadline", client["deadlineMet"] and validation["clientElapsedMs"] <= plan["terminalDeadlineMs"]),
            ("jitter", client["maxSendJitterNs"] == validation["maxSendJitterNs"] and client["maxSendJitterNs"] <= 20000000),
            ("drops", sum(int(event["dropped"]) for event in relay) == plan["dropCount"] == validation["observedDrops"]),
            ("wire-weight", sum(1 if event["dropped"] else 2 for event in relay) == plan["expectedPcapPacketCount"] == validation["relayWireWeight"]),
            ("wire-identity", all(event["payload"]["trialId"] == trial_id for event in relay)),
            ("tentative-zero", snapshot["tentative"] == ZERO),
            ("epoch", snapshot["epochTransitions"] == int(plan["expectedEpochTransition"] == "true")),
        ):
            if not ok:
                errors.append("{}:{}".format(label, trial_id))
        effect = plan["expectedResourceEffect"]
        expected_counts = {"NONE": (0, 0, 0), "REJECT_ONCE": (1, 0, 0), "RESERVE_COMMIT_ONCE": (1, 1, 0), "RESERVE_EXPIRE_ONCE": (1, 0, 1)}[effect]
        if tuple(snapshot[key] for key in ("intentEffects", "commitEffects", "releaseEffects")) != expected_counts:
            errors.append("resource-effects:" + trial_id)
        expected_committed = REQUESTED if effect == "RESERVE_COMMIT_ONCE" else ZERO
        if snapshot["committed"] != expected_committed:
            errors.append("committed-vector:" + trial_id)
        if plan["agreementRequired"] == "true" and client["decisionDigest"] != snapshot["decisionDigest"]:
            errors.append("decision-agreement:" + trial_id)
        elapsed = validation["clientElapsedMs"]
        rows.append({
            "trialId": trial_id,
            "B": plan["B"],
            "epochChangePosition": plan["epochChangePosition"],
            "lossDirection": plan["lossDirection"],
            "contractCase": plan["contractCase"],
            "replicate": plan["replicate"],
            "status": validation["status"],
            "clientElapsedMs": elapsed,
            "deadlineMs": validation["deadlineMs"],
            "deadlineSlackMs": validation["deadlineMs"] - elapsed,
            "maxSendJitterNs": validation["maxSendJitterNs"],
            "maxSendJitterMs": validation["maxSendJitterNs"] / 1000000.0,
            "observedDrops": validation["observedDrops"],
            "relayWireWeight": validation["relayWireWeight"],
            "resourceState": snapshot["state"],
            "intentEffects": snapshot["intentEffects"],
            "commitEffects": snapshot["commitEffects"],
            "releaseEffects": snapshot["releaseEffects"],
            "valid": validation["valid"],
        })

    if set(plans) != {row["trialId"] for row in rows}:
        errors.append("plan-observation-set")
    groups = defaultdict(list)
    for row in rows:
        key = (row["B"], row["epochChangePosition"], row["lossDirection"], row["contractCase"])
        groups[key].append(row)
    cell_rows = []
    for key, values in sorted(groups.items()):
        elapsed = [row["clientElapsedMs"] for row in values]
        slack = [row["deadlineSlackMs"] for row in values]
        jitter = [row["maxSendJitterMs"] for row in values]
        cell_rows.append({
            "B": key[0], "epochChangePosition": key[1], "lossDirection": key[2], "contractCase": key[3],
            "n": len(values), "elapsedMeanMs": statistics.mean(elapsed), "elapsedSampleStdMs": statistics.stdev(elapsed),
            "elapsedMinMs": min(elapsed), "elapsedMaxMs": max(elapsed), "slackMinMs": min(slack),
            "jitterMaxMs": max(jitter), "validTrials": sum(int(row["valid"]) for row in values),
        })
    analysis = {
        "study": "Day60 B2 full downloaded server diagnostic evidence",
        "evidenceRoot": str(evidence),
        "trials": len(rows),
        "cells": len(cell_rows),
        "validTrials": sum(int(row["valid"]) for row in rows),
        "terminalDistribution": dict(Counter(row["status"] for row in rows)),
        "resourceStateDistribution": dict(Counter(row["resourceState"] for row in rows)),
        "elapsedMs": describe([row["clientElapsedMs"] for row in rows]),
        "deadlineSlackMs": describe([row["deadlineSlackMs"] for row in rows]),
        "sendJitterMs": describe([row["maxSendJitterMs"] for row in rows]),
        "relayWireWeightTotal": sum(row["relayWireWeight"] for row in rows),
        "observedDropTotal": sum(row["observedDrops"] for row in rows),
        "sqliteIntegrityPass": sum(1 for directory in trial_dirs if sqlite3.connect(str(directory / "ledger.sqlite")).execute("PRAGMA integrity_check").fetchone()[0] == "ok"),
        "sourceIdentityPass": not any(error.startswith(("source-hash", "candidate-plan-hash", "original-plan-hash")) for error in errors),
        "errors": errors,
    }
    analysis["valid"] = not errors and analysis["trials"] == 72 and analysis["validTrials"] == 72 and analysis["relayWireWeightTotal"] == 648
    write_csv(args.output / "trial-summary.csv", rows, list(rows[0]))
    write_csv(args.output / "cell-summary.csv", cell_rows, list(cell_rows[0]))
    (args.output / "analysis-data.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    slack_figure(rows, figures / "figure-03-deadline-slack.svg")
    jitter_figure(rows, figures / "figure-04-send-jitter.svg")
    print(json.dumps(analysis, sort_keys=True))
    return 0 if analysis["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
