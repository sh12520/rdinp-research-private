#!/usr/bin/env python3
"""Reproduce the strict descriptive analysis of the frozen V3-A2 result.

This script is intentionally dependency-free. It reads the already-created result
tree, verifies evidence identities and accounting invariants, and writes only into
the analysis bundle that contains this script. It never modifies source evidence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import statistics
import tarfile
from collections import Counter, defaultdict
from pathlib import Path


SCENARIO_ORDER = [
    "NO_LOSS",
    "REQUEST_DROP_1",
    "RESPONSE_DROP_1",
    "REQUEST_DROP_2",
    "RESPONSE_DROP_2",
    "B2_COMPOSED_WORST",
    "REQUEST_EXHAUST_9",
    "RESPONSE_EXHAUST_9",
]

SCENARIO_LABELS = {
    "NO_LOSS": "No loss",
    "REQUEST_DROP_1": "Request drop 1",
    "RESPONSE_DROP_1": "Response drop 1",
    "REQUEST_DROP_2": "Request drop 2",
    "RESPONSE_DROP_2": "Response drop 2",
    "B2_COMPOSED_WORST": "B=2 composed worst",
    "REQUEST_EXHAUST_9": "Request exhaust 9",
    "RESPONSE_EXHAUST_9": "Response exhaust 9",
}

BLUE = "#0072B2"
ORANGE = "#E69F00"
SKY = "#56B4E9"
VERMILLION = "#D55E00"
GREEN = "#009E73"
GREY = "#666666"
LIGHT_GREY = "#E6E6E6"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def svg_text(value) -> str:
    return html.escape(str(value), quote=True)


def write_svg(path: Path, body: str, width: int = 1100, height: int = 620) -> None:
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<rect width="100%" height="100%" fill="white"/>
<style>
text {{ font-family: Arial, "Noto Sans", sans-serif; fill: #111; }}
.axis {{ stroke: #222; stroke-width: 1.5; }}
.grid {{ stroke: #D8D8D8; stroke-width: 1; }}
.label {{ font-size: 18px; }}
.tick {{ font-size: 15px; }}
.note {{ font-size: 16px; fill: #333; }}
.value {{ font-size: 17px; font-weight: bold; }}
</style>
{body}
</svg>
'''
    path.write_text(svg, encoding="utf-8")


def figure_attempt_distribution(path: Path, attempts: Counter, terminals: Counter) -> None:
    categories = ["1", "2", "3", "9", "None"]
    labels = ["Attempt 1", "Attempt 2", "Attempt 3", "Attempt 9", "Fail-closed"]
    values = [attempts.get(key, 0) for key in categories]
    colors = [BLUE, SKY, GREEN, ORANGE, VERMILLION]
    left, top, plot_w, plot_h = 105, 70, 900, 400
    ymax = max(values) + 1
    parts = []
    for tick in range(0, ymax + 1):
        y = top + plot_h - plot_h * tick / ymax
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}"/>')
        parts.append(f'<text class="tick" x="{left - 14}" y="{y + 5:.2f}" text-anchor="end">{tick}</text>')
    parts.append(f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}"/>')
    parts.append(f'<line class="axis" x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}"/>')
    slot = plot_w / len(values)
    for index, (label, value, color) in enumerate(zip(labels, values, colors)):
        x = left + slot * index + slot * 0.18
        width = slot * 0.64
        height = plot_h * value / ymax
        y = top + plot_h - height
        parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" fill="{color}" stroke="#111" stroke-width="1"/>')
        parts.append(f'<text class="value" x="{x + width / 2:.2f}" y="{y - 10:.2f}" text-anchor="middle">{value}</text>')
        parts.append(f'<text class="tick" x="{x + width / 2:.2f}" y="{top + plot_h + 30}" text-anchor="middle">{svg_text(label)}</text>')
    parts.append('<text class="label" x="555" y="550" text-anchor="middle">Successful target attempt / deterministic fail-closed</text>')
    parts.append('<text class="label" x="30" y="270" text-anchor="middle" transform="rotate(-90 30 270)">Trials (n)</text>')
    parts.append(f'<text class="note" x="105" y="595">Terminal totals: satisfied={terminals.get("ROUND_TRIP_BOUND_SATISFIED", 0)}, assumption-bound-exceeded={terminals.get("ASSUMPTION_BOUND_EXCEEDED", 0)}.</text>')
    write_svg(path, "\n".join(parts))


def figure_elapsed(path: Path, scenario_rows: dict, deadline_ms: float) -> None:
    left, top, plot_w, plot_h = 95, 55, 920, 415
    ymax = deadline_ms
    parts = []
    for tick in range(0, int(ymax) + 1, 1000):
        y = top + plot_h - plot_h * tick / ymax
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{left + plot_w}" y2="{y:.2f}"/>')
        parts.append(f'<text class="tick" x="{left - 12}" y="{y + 5:.2f}" text-anchor="end">{tick}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left + plot_w}" y2="{top}" stroke="{VERMILLION}" stroke-width="2" stroke-dasharray="8 6"/>')
    parts.append(f'<text class="note" x="{left + plot_w - 4}" y="{top - 10}" text-anchor="end" fill="{VERMILLION}">5,000 ms trial deadline</text>')
    parts.append(f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}"/>')
    parts.append(f'<line class="axis" x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}"/>')
    slot = plot_w / len(SCENARIO_ORDER)
    offsets = [-0.20, 0.0, 0.20]
    for index, scenario in enumerate(SCENARIO_ORDER):
        values = [row["trialElapsedMs"] for row in scenario_rows[scenario]]
        x_center = left + slot * (index + 0.5)
        for offset, value in zip(offsets, values):
            x = x_center + slot * offset
            y = top + plot_h - plot_h * value / ymax
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="6" fill="{BLUE}" stroke="#111" stroke-width="1"/>')
        mean = statistics.mean(values)
        y_mean = top + plot_h - plot_h * mean / ymax
        parts.append(f'<line x1="{x_center - 24:.2f}" y1="{y_mean:.2f}" x2="{x_center + 24:.2f}" y2="{y_mean:.2f}" stroke="{ORANGE}" stroke-width="5"/>')
        label = SCENARIO_LABELS[scenario]
        parts.append(f'<text class="tick" x="{x_center:.2f}" y="{top + plot_h + 25}" text-anchor="end" transform="rotate(-32 {x_center:.2f} {top + plot_h + 25})">{svg_text(label)}</text>')
    parts.append('<circle cx="710" cy="155" r="6" fill="#0072B2" stroke="#111"/><text class="note" x="725" y="161">individual trial</text>')
    parts.append('<line x1="850" y1="155" x2="890" y2="155" stroke="#E69F00" stroke-width="5"/><text class="note" x="900" y="161">scenario mean</text>')
    parts.append('<text class="label" x="35" y="265" text-anchor="middle" transform="rotate(-90 35 265)">Trial elapsed time (ms)</text>')
    write_svg(path, "\n".join(parts))


def figure_relay_accounting(path: Path, counters: dict) -> None:
    parts = []
    panels = [
        ("Request path", counters["requestIngress"], counters["requestDropped"], counters["requestForwarded"]),
        ("Response path", counters["responseIngress"], counters["responseDropped"], counters["responseForwarded"]),
    ]
    x, total_width = 260, 700
    for idx, (label, ingress, dropped, forwarded) in enumerate(panels):
        y = 120 + idx * 220
        drop_width = total_width * dropped / ingress
        forward_width = total_width * forwarded / ingress
        parts.append(f'<text class="label" x="40" y="{y + 37}" text-anchor="start">{label}</text>')
        parts.append(f'<rect x="{x}" y="{y}" width="{drop_width:.2f}" height="70" fill="{VERMILLION}" stroke="#111"/>')
        parts.append(f'<rect x="{x + drop_width:.2f}" y="{y}" width="{forward_width:.2f}" height="70" fill="{BLUE}" stroke="#111"/>')
        if drop_width > 58:
            parts.append(f'<text class="value" x="{x + drop_width/2:.2f}" y="{y + 42}" text-anchor="middle" style="fill:white">{dropped}</text>')
        else:
            parts.append(f'<text class="value" x="{x + drop_width/2:.2f}" y="{y - 10}" text-anchor="middle">{dropped}</text>')
        parts.append(f'<text class="value" x="{x + drop_width + forward_width/2:.2f}" y="{y + 42}" text-anchor="middle" style="fill:white">{forwarded}</text>')
        drop_pct = 100.0 * dropped / ingress
        parts.append(f'<text class="note" x="{x}" y="{y + 105}">{ingress} ingress = {dropped} dropped ({drop_pct:.2f}%) + {forwarded} forwarded</text>')
    parts.append(f'<rect x="250" y="540" width="24" height="24" fill="{VERMILLION}" stroke="#111"/><text class="note" x="285" y="559">controlled drops</text>')
    parts.append(f'<rect x="520" y="540" width="24" height="24" fill="{BLUE}" stroke="#111"/><text class="note" x="555" y="559">forwarded datagrams</text>')
    parts.append('<text class="note" x="550" y="605" text-anchor="middle">Application-relay ledger accounting; no PCAP/kernel-loss claim.</text>')
    write_svg(path, "\n".join(parts))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    output = Path(__file__).resolve().parent
    data_out = output / "data"
    figure_out = output / "figures"
    data_out.mkdir(parents=True, exist_ok=True)
    figure_out.mkdir(parents=True, exist_ok=True)

    analysis_path = source / "analysis" / "qualification-analysis.json"
    plan_path = source / "qualification-plan.json"
    client_path = source / "data" / "client" / "client-trials.jsonl"
    server_path = source / "analysis" / "host-evidence" / "data" / "server" / "server-trials.jsonl"
    relay_path = source / "analysis" / "host-evidence" / "data" / "relay" / "relay-summary.json"
    result_archive = source / "rdinp-clock-crosshost-retry-qualification-v3a2-result.tar.gz"
    result_sidecar = result_archive.with_suffix(result_archive.suffix + ".sha256")
    manifest_path = source / "study-manifest.json"

    required = [analysis_path, plan_path, client_path, server_path, relay_path, result_archive, result_sidecar, manifest_path]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("missing required inputs: " + ", ".join(missing))

    analysis = read_json(analysis_path)
    plan = read_json(plan_path)
    client_rows = read_jsonl(client_path)
    server_rows = read_jsonl(server_path)
    relay = read_json(relay_path)
    manifest = read_json(manifest_path)

    sidecar_hash = result_sidecar.read_text(encoding="utf-8").split()[0].lower()
    archive_hash = sha256(result_archive)
    client_ids = [row["trialId"] for row in client_rows]
    server_ids = [row["trialId"] for row in server_rows]
    plan_ids = [row["trialId"] for row in plan["trials"]]
    counters = relay["counters"]
    with tarfile.open(result_archive, "r:gz") as archive:
        members = archive.getmembers()
    archive_paths = {
        member.name[2:] if member.name.startswith("./") else member.name
        for member in members
        if member.isfile()
    }
    manifest_paths = {entry["path"] for entry in manifest["files"]}
    missing_manifest_files = sorted(manifest_paths - archive_paths)
    compiled_cache_files = sorted(path for path in archive_paths if path.endswith(".pyc"))

    checks = {
        "resultArchiveHashMatchesSidecar": archive_hash == sidecar_hash,
        "analysisValid": analysis.get("analysisValid") is True,
        "noAnalysisErrors": analysis.get("errors") == [],
        "confirmatoryAttemptOne": analysis.get("attemptOrdinal") == 1 and analysis.get("runClassification") == "ELIGIBLE_CONFIRMATORY_RUN",
        "expectedObservedClientTrials": analysis.get("expectedTrials") == analysis.get("observedClientTrials") == 24,
        "expectedObservedServerTrials": analysis.get("expectedTrials") == analysis.get("observedServerTrials") == 24,
        "clientTrialIdsUnique": len(client_ids) == len(set(client_ids)) == 24,
        "serverTrialIdsUnique": len(server_ids) == len(set(server_ids)) == 24,
        "planTrialIdsUnique": len(plan_ids) == len(set(plan_ids)) == 24,
        "identitySetsEqual": set(client_ids) == set(server_ids) == set(plan_ids),
        "allClientTrialsConform": all(row["conformanceValid"] and row["instrumentFidelityValid"] and row["protocolBehaviorConformance"] for row in client_rows),
        "allClientTrialsWithinDeadline": all(row["elapsedWithinDeadline"] and row["terminalBeforeDeadline"] for row in client_rows),
        "requestRelayAccounting": counters["requestIngress"] == counters["requestDropped"] + counters["requestForwarded"],
        "responseRelayAccounting": counters["responseIngress"] == counters["responseDropped"] + counters["responseForwarded"],
        "relayValid": relay.get("valid") is True and relay.get("errors") == [],
        "formalClaimBoundariesPreserved": analysis.get("formalClockQualification") is False and analysis.get("networkLossQualification") is False and analysis.get("kernelLossQualification") is False and analysis.get("pcapCaptured") is None,
        "firstEligibleRunRulePreserved": analysis.get("runSelectionRule") == "FIRST_FULL_RUN_PASSING_ALL_ELIGIBILITY_AND_INSTRUMENT_FIDELITY_GATES",
    }
    warnings = []
    if missing_manifest_files:
        warnings.append("result archive omits manifest-listed files: " + ", ".join(missing_manifest_files))
    if compiled_cache_files:
        warnings.append("result archive contains untracked compiled caches: " + ", ".join(compiled_cache_files))

    trial_metrics = []
    grouped = defaultdict(list)
    for row in client_rows:
        metric = {
            "order": row["order"],
            "trialId": row["trialId"],
            "scenario": row["scenario"],
            "repetition": row["repetition"],
            "terminal": row["terminal"],
            "successfulTargetAttempt": row["successfulTargetAttempt"],
            "trialElapsedMs": row["trialElapsedNs"] / 1_000_000.0,
            "clientProbeSends": row["clientProbeSends"],
            "clientTimeouts": row["clientTimeouts"],
            "finishAccepted": row["finishAccepted"],
            "conformanceValid": row["conformanceValid"],
        }
        trial_metrics.append(metric)
        grouped[row["scenario"]].append(metric)
    trial_metrics.sort(key=lambda item: item["order"])
    for values in grouped.values():
        values.sort(key=lambda item: item["repetition"])

    per_scenario = []
    for scenario in SCENARIO_ORDER:
        values = [item["trialElapsedMs"] for item in grouped[scenario]]
        per_scenario.append({
            "scenario": scenario,
            "n": len(values),
            "meanElapsedMs": statistics.mean(values),
            "sampleStdElapsedMs": statistics.stdev(values) if len(values) > 1 else 0.0,
            "medianElapsedMs": statistics.median(values),
            "minElapsedMs": min(values),
            "maxElapsedMs": max(values),
            "terminal": grouped[scenario][0]["terminal"],
            "successfulTargetAttempt": grouped[scenario][0]["successfulTargetAttempt"],
        })

    elapsed = [item["trialElapsedMs"] for item in trial_metrics]
    terminal_distribution = Counter(item["terminal"] for item in trial_metrics)
    attempt_distribution = Counter("None" if item["successfulTargetAttempt"] is None else str(item["successfulTargetAttempt"]) for item in trial_metrics)
    observed_attempt_distribution = {key: attempt_distribution.get(key, 0) for key in ["1", "2", "3", "9", "None"]}

    summary = {
        "study": analysis["study"],
        "version": analysis["version"],
        "studyRunId": analysis["studyRunId"],
        "attemptOrdinal": analysis["attemptOrdinal"],
        "runClassification": analysis["runClassification"],
        "runSelectionRule": analysis["runSelectionRule"],
        "analysisValid": analysis["analysisValid"],
        "protocolConformance": analysis["protocolConformance"],
        "applicationRelayRetryQualification": analysis["applicationRelayRetryQualification"],
        "qualificationBoundary": analysis["qualificationBoundary"],
        "expectedTrials": analysis["expectedTrials"],
        "observedClientTrials": analysis["observedClientTrials"],
        "observedServerTrials": analysis["observedServerTrials"],
        "terminalDistribution": dict(sorted(terminal_distribution.items())),
        "targetSuccessfulAttemptDistribution": observed_attempt_distribution,
        "elapsedMs": {
            "n": len(elapsed),
            "mean": statistics.mean(elapsed),
            "sampleStd": statistics.stdev(elapsed),
            "median": statistics.median(elapsed),
            "min": min(elapsed),
            "max": max(elapsed),
            "trialDeadline": float(plan["trialDeadlineMs"]),
            "minimumDeadlineMargin": float(plan["trialDeadlineMs"]) - max(elapsed),
        },
        "perScenario": per_scenario,
        "relayCounters": counters,
        "relayAccounting": {
            "requestDropRate": counters["requestDropped"] / counters["requestIngress"],
            "responseDropRate": counters["responseDropped"] / counters["responseIngress"],
            "requestIdentity": f'{counters["requestIngress"]} = {counters["requestDropped"]} + {counters["requestForwarded"]}',
            "responseIdentity": f'{counters["responseIngress"]} = {counters["responseDropped"]} + {counters["responseForwarded"]}',
        },
        "payloadBytes": {
            "requestFromClient": analysis["probeRequestUdpPayloadBytesFromClient"],
            "responseDeliveredToClient": analysis["probeResponseUdpPayloadBytesDeliveredToClient"],
        },
        "gates": analysis["gates"],
        "claimBoundaries": {
            "formalClockQualification": analysis["formalClockQualification"],
            "networkLossQualification": analysis["networkLossQualification"],
            "kernelLossQualification": analysis["kernelLossQualification"],
            "pcapCaptured": analysis["pcapCaptured"],
        },
        "inferentialStatistics": {
            "performed": False,
            "reason": "The 24 trials form one preregistered deterministic conformance matrix with three repetitions per scenario, not independent random samples from a deployment population. Descriptive statistics and exact gate/accounting checks are appropriate; p-values and population confidence intervals would overstate evidence.",
        },
        "packagingAudit": {
            "archiveEntries": len(members),
            "archiveFiles": len(archive_paths),
            "manifestListedFiles": len(manifest_paths),
            "missingManifestFiles": missing_manifest_files,
            "compiledCacheFiles": compiled_cache_files,
            "selfContainedManifestVerificationPossible": not missing_manifest_files,
            "scientificQualificationAffected": False,
        },
    }

    validation = {
        "checks": checks,
        "errors": [name for name, passed in checks.items() if not passed],
        "warnings": warnings,
        "packagingSelfContained": not missing_manifest_files,
        "scientificResultValid": all(checks.values()),
        "valid": all(checks.values()),
    }

    source_hashes = {
        "resultArchive": {"path": str(result_archive), "bytes": result_archive.stat().st_size, "sha256": archive_hash},
        "resultSidecar": {"path": str(result_sidecar), "sha256Declared": sidecar_hash},
        "qualificationAnalysis": {"path": str(analysis_path), "sha256": sha256(analysis_path)},
        "qualificationPlan": {"path": str(plan_path), "sha256": sha256(plan_path), "declaredPlanSha256": analysis["planSha256"]},
        "studyManifest": {"path": str(manifest_path), "sha256": sha256(manifest_path), "listedFiles": len(manifest_paths)},
        "clientTrials": {"path": str(client_path), "sha256": sha256(client_path), "records": len(client_rows)},
        "serverTrials": {"path": str(server_path), "sha256": sha256(server_path), "records": len(server_rows)},
        "relaySummary": {"path": str(relay_path), "sha256": sha256(relay_path)},
    }

    (data_out / "qualification-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (data_out / "source-hashes.json").write_text(json.dumps(source_hashes, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "analysis-validation.json").write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with (data_out / "trial-metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(trial_metrics[0]))
        writer.writeheader()
        writer.writerows(trial_metrics)

    figure_attempt_distribution(figure_out / "figure-1-attempt-and-terminal-distribution.svg", attempt_distribution, terminal_distribution)
    figure_elapsed(figure_out / "figure-2-elapsed-time-by-scenario.svg", grouped, float(plan["trialDeadlineMs"]))
    figure_relay_accounting(figure_out / "figure-3-relay-accounting.svg", counters)

    print(json.dumps({
        "valid": validation["valid"],
        "errors": validation["errors"],
        "resultArchiveSha256": archive_hash,
        "trials": len(trial_metrics),
        "figures": 3,
    }, sort_keys=True))
    return 0 if validation["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
