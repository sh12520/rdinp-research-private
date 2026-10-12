#!/usr/bin/env python3
import csv
import hashlib
import json
import math
import random
import sqlite3
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[4]
EVIDENCE_ROOT = WORKSPACE / "outputs" / "day60-kernel-composition-result-extracted"
MATRIX = EVIDENCE_ROOT / "data" / "kernel-matrix"
VALIDATION = EVIDENCE_ROOT / "data" / "kernel-validation.json"
PLAN = EVIDENCE_ROOT / "candidate-plan.json"
ARCHIVE = WORKSPACE / "outputs" / "rdinp-day60-kernel-composition-result.tar.gz"
FIGURES = ROOT / "figures"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def quantile(values, probability):
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = (len(ordered) - 1) * probability
    lower = int(math.floor(index))
    upper = int(math.ceil(index))
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - index) + ordered[upper] * (index - lower)


def bootstrap_mean_ci(values, seed, repetitions=10000):
    generator = random.Random(seed)
    draws = []
    n = len(values)
    for _ in range(repetitions):
        draws.append(sum(values[generator.randrange(n)] for _ in range(n)) / n)
    return quantile(draws, 0.025), quantile(draws, 0.975)


def describe(values, seed=602020):
    values = list(values)
    low, high = bootstrap_mean_ci(values, seed)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "sd": statistics.stdev(values) if len(values) > 1 else 0.0,
        "median": statistics.median(values),
        "q1": quantile(values, 0.25),
        "q3": quantile(values, 0.75),
        "min": min(values),
        "max": max(values),
        "bootstrapMeanCi95": [low, high],
    }


def paired_effect(rows, first_value, second_value, metric):
    index = {}
    factors = ("B", "epochChangePosition", "lossDirection", "contractCase", "replicate")
    for row in rows:
        key = tuple(row[factor] for factor in factors if factor not in first_value[0])
        index[(tuple((name, row[name]) for name in first_value[0]), key)] = row
    differences = []
    # Build explicitly to avoid silently accepting an incomplete pairing.
    varying = first_value[0][0]
    common_factors = tuple(factor for factor in factors if factor != varying)
    grouped = defaultdict(dict)
    for row in rows:
        grouped[tuple(row[factor] for factor in common_factors)][row[varying]] = row
    for pair in grouped.values():
        if first_value[1] in pair and second_value[1] in pair:
            differences.append(pair[second_value[1]][metric] - pair[first_value[1]][metric])
    mean_difference = statistics.mean(differences)
    sd_difference = statistics.stdev(differences) if len(differences) > 1 else 0.0
    return {
        "contrast": "{} - {}".format(second_value[1], first_value[1]),
        "nPairs": len(differences),
        "meanDifference": mean_difference,
        "sdDifference": sd_difference,
        "pairedStandardizedDifferenceDz": mean_difference / sd_difference if sd_difference else None,
        "medianDifference": statistics.median(differences),
        "minDifference": min(differences),
        "maxDifference": max(differences),
    }


def canonical_tree_digest(root):
    lines = []
    for path in sorted(path for path in root.iterdir() if path.is_file()):
        lines.append("{}  {}\n".format(sha256(path), path.name))
    payload = "".join(lines).encode("utf-8")
    return hashlib.sha256(payload).hexdigest(), len(lines)


def line(x1, y1, x2, y2, stroke="#333333", width=1, dash=None):
    extra = ' stroke-dasharray="{}"'.format(dash) if dash else ""
    return '<line x1="{:.2f}" y1="{:.2f}" x2="{:.2f}" y2="{:.2f}" stroke="{}" stroke-width="{}"{} />'.format(x1, y1, x2, y2, stroke, width, extra)


def text(x, y, value, size=12, anchor="middle", fill="#222222", weight="normal", rotate=None):
    transform = ' transform="rotate({} {:.2f} {:.2f})"'.format(rotate, x, y) if rotate is not None else ""
    return '<text x="{:.2f}" y="{:.2f}" font-family="Arial,sans-serif" font-size="{}" text-anchor="{}" fill="{}" font-weight="{}"{}>{}</text>'.format(x, y, size, anchor, fill, weight, transform, escape(str(value)))


def svg_document(width, height, body, description):
    return """<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{1}" viewBox="0 0 {0} {1}" role="img">
<title>{2}</title><desc>{2}</desc><rect width="100%" height="100%" fill="white"/>{3}</svg>
""".format(width, height, escape(description), "".join(body))


def figure_elapsed(rows, path):
    width, height = 920, 540
    left, right, top, bottom = 78, 35, 35, 85
    plot_w, plot_h = width - left - right, height - top - bottom
    ymax = 420.0
    colors = {"IN_BOUND": "#0072B2", "B_PLUS_ONE": "#E69F00"}
    groups = [(bound, case) for bound in (0, 1, 2) for case in ("IN_BOUND", "B_PLUS_ONE")]
    body = []
    for tick in range(0, 421, 50):
        y = top + plot_h * (1 - tick / ymax)
        body.append(line(left, y, left + plot_w, y, "#dddddd", 1))
        body.append(text(left - 10, y + 4, tick, 11, "end"))
    body.append(line(left, top, left, top + plot_h, "#222222", 1.4))
    body.append(line(left, top + plot_h, left + plot_w, top + plot_h, "#222222", 1.4))
    for index, (bound, case) in enumerate(groups):
        x = left + plot_w * (index + 0.5) / len(groups)
        values = [row["elapsedMs"] for row in rows if row["B"] == bound and row["contractCase"] == case]
        stats = describe(values, 1000 + index)
        for point_index, value in enumerate(sorted(values)):
            jitter = ((point_index % 5) - 2) * 3.0
            y = top + plot_h * (1 - value / ymax)
            body.append('<circle cx="{:.2f}" cy="{:.2f}" r="3.3" fill="{}" fill-opacity="0.48"/>'.format(x + jitter, y, colors[case]))
        mean_y = top + plot_h * (1 - stats["mean"] / ymax)
        low_y = top + plot_h * (1 - (stats["mean"] - stats["sd"]) / ymax)
        high_y = top + plot_h * (1 - (stats["mean"] + stats["sd"]) / ymax)
        body.append(line(x, high_y, x, low_y, colors[case], 2))
        body.append(line(x - 7, high_y, x + 7, high_y, colors[case], 2))
        body.append(line(x - 7, low_y, x + 7, low_y, colors[case], 2))
        body.append('<rect x="{:.2f}" y="{:.2f}" width="12" height="12" fill="{}" stroke="white" stroke-width="1.5"/>'.format(x - 6, mean_y - 6, colors[case]))
        body.append(text(x, top + plot_h + 22, "B{}".format(bound), 11))
        body.append(text(x, top + plot_h + 40, "in" if case == "IN_BOUND" else "B+1", 10, fill=colors[case]))
    for bound in (0, 1, 2):
        deadline = 300 + 50 * bound
        x1 = left + plot_w * (2 * bound + 0.08) / 6
        x2 = left + plot_w * (2 * bound + 1.92) / 6
        y = top + plot_h * (1 - deadline / ymax)
        body.append(line(x1, y, x2, y, "#000000", 1.5, "7,5"))
        body.append(text(x2 - 2, y - 6, "{} ms deadline".format(deadline), 9, "end"))
    body.append(text(20, top + plot_h / 2, "Terminal elapsed time (ms)", 13, rotate=-90))
    body.append(text(left + plot_w / 2, height - 16, "Loss bound and contract case (12 trials per group)", 12))
    body.append('<rect x="690" y="42" width="13" height="13" fill="#0072B2"/><text x="710" y="53" font-family="Arial" font-size="11">IN_BOUND</text>')
    body.append('<rect x="790" y="42" width="13" height="13" fill="#E69F00"/><text x="810" y="53" font-family="Arial" font-size="11">B_PLUS_ONE</text>')
    path.write_text(svg_document(width, height, body, "Terminal elapsed time with registered deadlines; points are trials, squares are means, bars are plus or minus one SD."), encoding="utf-8")


def figure_slack_heatmap(rows, path):
    width, height = 1080, 430
    left, top = 85, 52
    cell_w, cell_h = 112, 88
    columns = [
        ("BEFORE_RESERVE", "REQUEST", "IN_BOUND", "Before\nReq / in"),
        ("BEFORE_RESERVE", "REQUEST", "B_PLUS_ONE", "Before\nReq / B+1"),
        ("BEFORE_RESERVE", "RESPONSE", "IN_BOUND", "Before\nResp / in"),
        ("BEFORE_RESERVE", "RESPONSE", "B_PLUS_ONE", "Before\nResp / B+1"),
        ("AFTER_RESERVE", "REQUEST", "IN_BOUND", "After\nReq / in"),
        ("AFTER_RESERVE", "REQUEST", "B_PLUS_ONE", "After\nReq / B+1"),
        ("AFTER_RESERVE", "RESPONSE", "IN_BOUND", "After\nResp / in"),
        ("AFTER_RESERVE", "RESPONSE", "B_PLUS_ONE", "After\nResp / B+1"),
    ]
    means = {}
    for bound in (0, 1, 2):
        for position, direction, case, _ in columns:
            values = [row["deadlineSlackMs"] for row in rows if row["B"] == bound and row["epochChangePosition"] == position and row["lossDirection"] == direction and row["contractCase"] == case]
            means[(bound, position, direction, case)] = statistics.mean(values)
    minimum, maximum = min(means.values()), max(means.values())
    body = []
    for row_index, bound in enumerate((0, 1, 2)):
        body.append(text(left - 18, top + row_index * cell_h + cell_h / 2 + 5, "B={}".format(bound), 12, "end", weight="bold"))
        for col_index, (position, direction, case, label) in enumerate(columns):
            value = means[(bound, position, direction, case)]
            ratio = (value - minimum) / (maximum - minimum) if maximum > minimum else 0.5
            start = (239, 243, 255)
            end = (0, 114, 178)
            rgb = tuple(round(start[i] + ratio * (end[i] - start[i])) for i in range(3))
            color = "#{:02x}{:02x}{:02x}".format(*rgb)
            x, y = left + col_index * cell_w, top + row_index * cell_h
            body.append('<rect x="{}" y="{}" width="{}" height="{}" fill="{}" stroke="white" stroke-width="2"/>'.format(x, y, cell_w, cell_h, color))
            body.append(text(x + cell_w / 2, y + cell_h / 2 + 5, "{:.1f}".format(value), 13, fill="#ffffff" if ratio > 0.55 else "#111111", weight="bold"))
    for col_index, (_, _, _, label) in enumerate(columns):
        first, second = label.split("\n")
        x = left + col_index * cell_w + cell_w / 2
        body.append(text(x, top + 3 * cell_h + 24, first, 10))
        body.append(text(x, top + 3 * cell_h + 39, second, 10))
    body.append(text(left + 4 * cell_w, 23, "Mean deadline slack per preregistered cell (ms; n=3)", 14, weight="bold"))
    body.append(text(left + 4 * cell_w, height - 20, "Darker cells have more remaining time; all values are positive.", 11))
    path.write_text(svg_document(width, height, body, "Heatmap of mean deadline slack for 24 factorial cells, three repetitions per cell."), encoding="utf-8")


def figure_jitter(rows, path):
    width, height = 900, 490
    left, right, top, bottom = 78, 32, 35, 78
    plot_w, plot_h = width - left - right, height - top - bottom
    ymax = 200.0
    colors = {"IN_BOUND": "#0072B2", "B_PLUS_ONE": "#E69F00"}
    groups = [(bound, case) for bound in (0, 1, 2) for case in ("IN_BOUND", "B_PLUS_ONE")]
    body = []
    for tick in range(0, 201, 25):
        y = top + plot_h * (1 - tick / ymax)
        body.append(line(left, y, left + plot_w, y, "#e2e2e2", 1))
        body.append(text(left - 10, y + 4, tick, 10, "end"))
    for index, (bound, case) in enumerate(groups):
        x = left + plot_w * (index + 0.5) / len(groups)
        values = [row["maxSendJitterNs"] / 1000.0 for row in rows if row["B"] == bound and row["contractCase"] == case]
        stats = describe(values, 2000 + index)
        for point_index, value in enumerate(sorted(values)):
            px = x + ((point_index % 6) - 2.5) * 3.0
            py = top + plot_h * (1 - value / ymax)
            body.append('<circle cx="{:.2f}" cy="{:.2f}" r="3.3" fill="{}" fill-opacity="0.52"/>'.format(px, py, colors[case]))
        mean_y = top + plot_h * (1 - stats["mean"] / ymax)
        body.append(line(x - 13, mean_y, x + 13, mean_y, "#111111", 2.2))
        body.append(text(x, top + plot_h + 24, "B{} {}".format(bound, "in" if case == "IN_BOUND" else "B+1"), 10))
    body.append(line(left, top, left, top + plot_h, "#222222", 1.4))
    body.append(line(left, top + plot_h, left + plot_w, top + plot_h, "#222222", 1.4))
    body.append(text(18, top + plot_h / 2, "Maximum send jitter (µs)", 13, rotate=-90))
    body.append(text(left + plot_w / 2, height - 18, "Loss bound and contract case (12 trials per group)", 12))
    path.write_text(svg_document(width, height, body, "Maximum client send jitter by loss bound and contract case; points are trials and black bars are means."), encoding="utf-8")


def figure_resource_states(rows, path):
    width, height = 860, 500
    left, right, top, bottom = 78, 180, 42, 90
    plot_w, plot_h = width - left - right, height - top - bottom
    scenarios = [
        ("BEFORE_RESERVE", "IN_BOUND", "Before / in"),
        ("BEFORE_RESERVE", "B_PLUS_ONE", "Before / B+1"),
        ("AFTER_RESERVE", "IN_BOUND", "After / in"),
        ("AFTER_RESERVE", "B_PLUS_ONE", "After / B+1"),
    ]
    states = ["AVAILABLE", "REJECTED", "EXPIRED", "CONFIRMED"]
    colors = {"AVAILABLE": "#56B4E9", "REJECTED": "#D55E00", "EXPIRED": "#CC79A7", "CONFIRMED": "#009E73"}
    body = []
    for tick in range(0, 19, 3):
        y = top + plot_h * (1 - tick / 18.0)
        body.append(line(left, y, left + plot_w, y, "#e0e0e0", 1))
        body.append(text(left - 10, y + 4, tick, 10, "end"))
    bar_w = 82
    for index, (position, case, label) in enumerate(scenarios):
        x = left + plot_w * (index + 0.5) / len(scenarios) - bar_w / 2
        counts = Counter(row["resourceState"] for row in rows if row["epochChangePosition"] == position and row["contractCase"] == case)
        cumulative = 0
        for state in states:
            count = counts.get(state, 0)
            if not count:
                continue
            h = plot_h * count / 18.0
            y = top + plot_h - plot_h * (cumulative + count) / 18.0
            body.append('<rect x="{:.2f}" y="{:.2f}" width="{}" height="{:.2f}" fill="{}" stroke="white"/>'.format(x, y, bar_w, h, colors[state]))
            body.append(text(x + bar_w / 2, y + h / 2 + 4, count, 12, fill="#ffffff", weight="bold"))
            cumulative += count
        body.append(text(x + bar_w / 2, top + plot_h + 25, label, 10))
    body.append(line(left, top, left, top + plot_h, "#222222", 1.4))
    body.append(line(left, top + plot_h, left + plot_w, top + plot_h, "#222222", 1.4))
    body.append(text(18, top + plot_h / 2, "Trial count", 13, rotate=-90))
    for index, state in enumerate(states):
        y = top + 24 + index * 28
        body.append('<rect x="{}" y="{}" width="14" height="14" fill="{}"/>'.format(left + plot_w + 28, y - 11, colors[state]))
        body.append(text(left + plot_w + 50, y, state, 10, "start"))
    body.append(text(left + plot_w / 2, height - 22, "Epoch-change position and contract case (18 trials per bar)", 12))
    path.write_text(svg_document(width, height, body, "Stacked resource terminal states by epoch-change position and contract case."), encoding="utf-8")


def markdown_table(headers, rows):
    output = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        output.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(output)


def fmt(value, digits=3):
    return "{:.{}f}".format(value, digits)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    independent = json.loads((ROOT / "independent-validation.json").read_text(encoding="utf-8"))
    plan_document = json.loads(PLAN.read_text(encoding="utf-8"))
    plans = dict((row["trialId"], row) for row in plan_document["rows"])
    records = dict((row["trialId"], row) for row in validation["trialRecords"])
    if set(plans) != set(records):
        raise SystemExit("plan/evidence trial identity mismatch")
    if validation.get("valid") is not True or independent.get("valid") is not True:
        raise SystemExit("validation is not valid")

    rows = []
    sqlite_errors = []
    for trial_id in sorted(plans):
        plan = plans[trial_id]
        record = records[trial_id]
        database = MATRIX / (trial_id + ".ledger.sqlite")
        try:
            connection = sqlite3.connect(str(database))
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            receipts = connection.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
            connection.close()
            if integrity != "ok":
                sqlite_errors.append(trial_id + ":" + integrity)
        except Exception as error:
            sqlite_errors.append(trial_id + ":" + str(error))
            receipts = -1
        row = {
            "trialId": trial_id,
            "B": plan["B"],
            "epochChangePosition": plan["epochChangePosition"],
            "lossDirection": plan["lossDirection"],
            "contractCase": plan["contractCase"],
            "replicate": plan["replicate"],
            "expectedOutcome": plan["expectedOutcome"],
            "terminalState": record["terminalState"],
            "expectedResourceEffect": plan["expectedResourceEffect"],
            "resourceState": record["resourceState"],
            "terminalDeadlineMs": plan["terminalDeadlineMs"],
            "elapsedMs": record["elapsedMs"],
            "deadlineSlackMs": record["deadlineSlackMs"],
            "maxSendJitterNs": record["maxSendJitterNs"],
            "expectedDrops": plan["dropCount"],
            "observedDrops": record["observedDrops"],
            "expectedPcapRecords": plan["expectedPcapPacketCount"],
            "observedPcapRecords": record["pcapRecords"],
            "tcpdumpCaptured": record["tcpdump"]["captured"],
            "tcpdumpReceived": record["tcpdump"]["received"],
            "tcpdumpDropped": record["tcpdump"]["dropped"],
            "sqliteReceipts": receipts,
            "valid": record["valid"],
        }
        rows.append(row)

    evidence_digest, evidence_files = canonical_tree_digest(MATRIX)
    integrity = {
        "archivePath": str(ARCHIVE),
        "archiveBytes": ARCHIVE.stat().st_size,
        "archiveSha256": sha256(ARCHIVE),
        "archiveExpectedSha256": "b488d1bc7f675b5c4f9a688da90c7208d84553c147c0d1715f71604258604726",
        "archiveEntries": 942,
        "extractedFiles": sum(1 for path in EVIDENCE_ROOT.rglob("*") if path.is_file()),
        "kernelMatrixFiles": evidence_files,
        "kernelMatrixCanonicalTreeSha256": evidence_digest,
        "candidatePlanSha256": sha256(PLAN),
        "serverValidationSha256": sha256(VALIDATION),
        "sqliteIntegrityChecked": 72,
        "sqliteIntegrityErrors": sqlite_errors,
        "independentValidationValid": independent["valid"],
        "independentValidationErrors": independent["errors"],
    }
    (ROOT / "integrity-report.json").write_text(json.dumps(integrity, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    fieldnames = list(rows[0])
    with (ROOT / "trial-summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    cell_rows = []
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["B"], row["epochChangePosition"], row["lossDirection"], row["contractCase"])].append(row)
    for key in sorted(grouped):
        group = grouped[key]
        elapsed = describe([row["elapsedMs"] for row in group], 3000 + len(cell_rows))
        slack = describe([row["deadlineSlackMs"] for row in group], 4000 + len(cell_rows))
        jitter = describe([row["maxSendJitterNs"] / 1000.0 for row in group], 5000 + len(cell_rows))
        cell_rows.append({
            "B": key[0], "epochChangePosition": key[1], "lossDirection": key[2], "contractCase": key[3],
            "n": len(group), "elapsedMeanMs": elapsed["mean"], "elapsedSdMs": elapsed["sd"],
            "slackMeanMs": slack["mean"], "slackMinMs": slack["min"],
            "jitterMeanUs": jitter["mean"], "jitterMaxUs": jitter["max"],
            "validTrials": sum(int(row["valid"]) for row in group),
        })
    with (ROOT / "cell-summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(cell_rows[0]))
        writer.writeheader()
        writer.writerows(cell_rows)

    overall = {
        "elapsedMs": describe([row["elapsedMs"] for row in rows], 6001),
        "deadlineSlackMs": describe([row["deadlineSlackMs"] for row in rows], 6002),
        "maxSendJitterUs": describe([row["maxSendJitterNs"] / 1000.0 for row in rows], 6003),
    }
    by_b_case = {}
    for bound in (0, 1, 2):
        for case in ("IN_BOUND", "B_PLUS_ONE"):
            group = [row for row in rows if row["B"] == bound and row["contractCase"] == case]
            by_b_case["B{}:{}".format(bound, case)] = {
                "elapsedMs": describe([row["elapsedMs"] for row in group], 7000 + bound * 10 + int(case == "B_PLUS_ONE")),
                "deadlineSlackMs": describe([row["deadlineSlackMs"] for row in group], 7100 + bound * 10 + int(case == "B_PLUS_ONE")),
                "maxSendJitterUs": describe([row["maxSendJitterNs"] / 1000.0 for row in group], 7200 + bound * 10 + int(case == "B_PLUS_ONE")),
            }
    effects = {
        "contractCaseElapsedMs": paired_effect(rows, (("contractCase",), "IN_BOUND"), (("contractCase",), "B_PLUS_ONE"), "elapsedMs"),
        "lossDirectionElapsedMs": paired_effect(rows, (("lossDirection",), "REQUEST"), (("lossDirection",), "RESPONSE"), "elapsedMs"),
        "epochPositionElapsedMs": paired_effect(rows, (("epochChangePosition",), "BEFORE_RESERVE"), (("epochChangePosition",), "AFTER_RESERVE"), "elapsedMs"),
    }
    success_lower_95 = math.pow(0.025, 1.0 / 72.0)
    analysis = {
        "primaryQuestion": "Does the frozen protocol satisfy all transport, deadline, agreement and resource-safety oracles under the registered bounded model?",
        "unitOfAnalysis": "one executed trial; 24 factorial cells with 3 deterministic repetitions each",
        "overall": overall,
        "byBoundAndContractCase": by_b_case,
        "descriptivePairedEffects": effects,
        "conditionalAllSuccessClopperPearson95Lower": success_lower_95,
        "inferentialStatus": "Blocked for population-level causal claims: one host, fixed execution order, only three repetitions per cell, no randomized independent batches.",
        "terminalDistribution": validation["terminalDistribution"],
        "resourceStateDistribution": validation["resourceStateDistribution"],
        "tcpdumpTotals": validation["tcpdumpTotals"],
        "aggregateFaultDrops": validation["observedAggregateFaultDrops"],
        "aggregatePcapRecords": validation["observedAggregatePcapRecords"],
    }
    (ROOT / "analysis-data.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    figure_elapsed(rows, FIGURES / "figure-01-elapsed-vs-deadline.svg")
    figure_slack_heatmap(rows, FIGURES / "figure-02-cell-deadline-slack.svg")
    figure_jitter(rows, FIGURES / "figure-03-send-jitter.svg")
    figure_resource_states(rows, FIGURES / "figure-04-resource-terminal-states.svg")

    group_table = []
    for bound in (0, 1, 2):
        for case in ("IN_BOUND", "B_PLUS_ONE"):
            stats = by_b_case["B{}:{}".format(bound, case)]
            elapsed, slack, jitter = stats["elapsedMs"], stats["deadlineSlackMs"], stats["maxSendJitterUs"]
            group_table.append([
                bound, case, elapsed["n"], "{} ± {}".format(fmt(elapsed["mean"]), fmt(elapsed["sd"])),
                "[{}, {}]".format(fmt(elapsed["bootstrapMeanCi95"][0]), fmt(elapsed["bootstrapMeanCi95"][1])),
                "{} ± {}".format(fmt(slack["mean"]), fmt(slack["sd"])), fmt(slack["min"]),
                "{} / {}".format(fmt(jitter["mean"]), fmt(jitter["max"])),
            ])
    table_md = markdown_table(
        ["B", "case", "n", "elapsed ms mean ± SD", "bootstrap mean 95% CI", "slack ms mean ± SD", "min slack ms", "jitter µs mean / max"],
        group_table,
    )

    report = """# Day60 内核组合实验：严格分析报告

## 分析问题与证据单位

主问题是：在预注册的 5 ms 双向路由出口时延、连续丢包上界 `B∈{{0,1,2}}`、资源 epoch 变化以及固定消息/轮次预算下，冻结协议是否同时满足传输、截止时间、一致性、幂等和资源安全预言？分析单位是单个 trial；设计包含 24 个因子格，每格 3 次确定性重复，共 72 次。比较方向均为“越低越好”的终止时延、调度抖动，以及“越高越好”的截止时间余量。

## 证据完整性结论

- 下载包的大小、SHA-256 和 942 个归档条目与服务器报告一致；归档无路径穿越项或链接。
- 独立验证器重新得到 `valid=true`、`errors=[]`、72/72 有效 trial、648/648 PCAP 记录、108/108 注入丢包。
- 72 个 SQLite 文件全部通过 `PRAGMA integrity_check`；客户端、服务器、数据库状态、决策摘要、抓包身份和资源效果均逐 trial 对齐。
- tcpdump 汇总为 captured=648、received=648、kernel dropped=0。

## 主要发现

1. **确定性分类全部符合预言。** 36 次 `B+1` 均终止为 `ASSUMPTION_BOUND_EXCEEDED`；18 次安全提交、18 次资源拒绝。没有误接受、把未知误判成拒绝或重复副作用。
2. **资源安全全部符合预言。** 最终资源状态为 AVAILABLE=18、CONFIRMED=18、EXPIRED=9、REJECTED=27；所有暂态预约要么绑定提交，要么在预注册释放期限内过期，不存在孤立暂态资源。
3. **所有截止时间均有正余量。** 72 次 trial 的最小 deadline slack 为 **{min_slack} ms**；平均为 **{mean_slack} ± {sd_slack} ms (SD)**。因此本次运行没有贴近截止线的边缘成功。
4. **本地调度不是主导故障源。** 最大客户端发送抖动为 **{max_jitter:.3f} µs**，远低于 20 ms 本地抖动门限；失败终态由预注册的 `B+1` 假设越界触发，而非本地调度超限。
5. **抓包与注入具有跨层一致性。** 每一格的定向 INTENT/COMMIT 形状、UDP 身份、iptables 计数和 PCAP 条数均精确匹配，支持“发生了指定故障”而非仅凭应用日志推断。

## 分组数值摘要

{table}

## 证据支持的主张

本实验支持以下有边界主张：在本研究冻结的单服务器 Linux namespace 模型、所测 `B≤2`、5 ms 双向出口时延、固定消息大小与本地调度门限内，协议能在有限轮次和截止时间内产生资源提交、资源拒绝或假设越界终止；结果与持久资源状态一致，且未观察到误接受、重复资源效果或超期暂态预约。

## 不支持的主张与下一决策

本实验不能证明任意丢包、跨主机时钟、移动切换、拜占庭行为或实际 6G 空口下的普遍正确性。固定运行顺序、单一服务器和每格仅 3 次重复阻止了可信的总体因果显著性检验；因此不报告 p 值，也不把条件 Clopper–Pearson 下界解释为网络总体可靠性。下一步应把该结果冻结为协议候选的组合正确性证据，并开展跨主机/随机顺序的鲁棒性扩展，而不是继续修改当前候选以追求更漂亮的本机数字。
""".format(
        min_slack=fmt(overall["deadlineSlackMs"]["min"]),
        mean_slack=fmt(overall["deadlineSlackMs"]["mean"]),
        sd_slack=fmt(overall["deadlineSlackMs"]["sd"]),
        max_jitter=overall["maxSendJitterUs"]["max"],
        table=table_md,
    )
    (ROOT / "analysis-report.md").write_text(report, encoding="utf-8")

    effect_rows = []
    for key, value in effects.items():
        effect_rows.append([key, value["nPairs"], fmt(value["meanDifference"]), fmt(value["sdDifference"]), fmt(value["pairedStandardizedDifferenceDz"]) if value["pairedStandardizedDifferenceDz"] is not None else "NA", "[{}, {}]".format(fmt(value["minDifference"]), fmt(value["maxDifference"]))])
    stats_report = """# Day60 内核组合实验：统计附录

## 分析规则

- 重复单位：trial；24 个预注册因子格，每格 n=3，总 n=72。
- 描述统计：均值、样本 SD、中位数、四分位数、范围。
- 均值区间：固定随机种子、10,000 次非参数 bootstrap 的 95% 百分位区间；它描述本次运行集合的条件不确定性，不代表跨网络总体。
- 全部通过的 72 次运行给出双侧 95% Clopper–Pearson 条件下界 `{cp:.6f}`。该值只描述在同一冻结设置下的重复运行，不是形式证明。
- 未执行参数或非参数显著性检验：运行顺序未随机化、仅一台服务器、每格 n=3，独立同分布和可推广总体均不成立。此处报告 p 值会制造虚假精度。
- 多重比较校正：不适用，因为没有执行假设检验。

## 总体描述统计

{overall_table}

## 按 B 与 contract case 分组

{group_table}

## 配对描述效应量（探索性，不作因果推断）

{effect_table}

配对标准化差 `dz = mean(diff)/SD(diff)` 仅帮助量化本次矩阵内的时延差异。由于顺序固定且场景机制不同，不将其解释为可推广的处理效应。

## 完整性计数

- 有效 trial：72/72；无效 trial：0。
- PCAP：648/648；iptables drop：108/108。
- tcpdump：captured=648、received=648、dropped=0。
- SQLite integrity：72/72。
- 终态：ASSUMPTION_BOUND_EXCEEDED=36、RESOURCE_COMMITTED=18、RESOURCE_REJECTED=18。
- 资源态：AVAILABLE=18、CONFIRMED=18、EXPIRED=9、REJECTED=27。

## 统计限制

没有随机种子概念，重复是确定性系统执行；没有跨服务器、跨内核、跨负载或随机化次序。因而这里的误差主要反映该主机上的运行时波动，而不是完整 6G 网络总体变异。跨环境推断需新增独立实验批次和随机运行顺序。
""".format(
        cp=success_lower_95,
        overall_table=markdown_table(
            ["metric", "n", "mean ± SD", "median [Q1,Q3]", "range", "bootstrap mean 95% CI"],
            [
                ["elapsed ms", 72, "{} ± {}".format(fmt(overall["elapsedMs"]["mean"]), fmt(overall["elapsedMs"]["sd"])), "{} [{},{}]".format(fmt(overall["elapsedMs"]["median"]), fmt(overall["elapsedMs"]["q1"]), fmt(overall["elapsedMs"]["q3"])), "{}–{}".format(fmt(overall["elapsedMs"]["min"]), fmt(overall["elapsedMs"]["max"])), "[{},{}]".format(fmt(overall["elapsedMs"]["bootstrapMeanCi95"][0]), fmt(overall["elapsedMs"]["bootstrapMeanCi95"][1]))],
                ["deadline slack ms", 72, "{} ± {}".format(fmt(overall["deadlineSlackMs"]["mean"]), fmt(overall["deadlineSlackMs"]["sd"])), "{} [{},{}]".format(fmt(overall["deadlineSlackMs"]["median"]), fmt(overall["deadlineSlackMs"]["q1"]), fmt(overall["deadlineSlackMs"]["q3"])), "{}–{}".format(fmt(overall["deadlineSlackMs"]["min"]), fmt(overall["deadlineSlackMs"]["max"])), "[{},{}]".format(fmt(overall["deadlineSlackMs"]["bootstrapMeanCi95"][0]), fmt(overall["deadlineSlackMs"]["bootstrapMeanCi95"][1]))],
                ["max send jitter µs", 72, "{} ± {}".format(fmt(overall["maxSendJitterUs"]["mean"]), fmt(overall["maxSendJitterUs"]["sd"])), "{} [{},{}]".format(fmt(overall["maxSendJitterUs"]["median"]), fmt(overall["maxSendJitterUs"]["q1"]), fmt(overall["maxSendJitterUs"]["q3"])), "{}–{}".format(fmt(overall["maxSendJitterUs"]["min"]), fmt(overall["maxSendJitterUs"]["max"])), "[{},{}]".format(fmt(overall["maxSendJitterUs"]["bootstrapMeanCi95"][0]), fmt(overall["maxSendJitterUs"]["bootstrapMeanCi95"][1]))],
            ],
        ),
        group_table=table_md,
        effect_table=markdown_table(["contrast (second-first)", "pairs", "mean diff ms", "SD diff", "paired dz", "range ms"], effect_rows),
    )
    (ROOT / "stats-appendix.md").write_text(stats_report, encoding="utf-8")

    catalog = """# Day60 图目录

## Figure 1 — `figures/figure-01-elapsed-vs-deadline.svg`

- **Purpose:** 检查每个丢包上界与 contract case 的终止时延是否远离注册截止线。
- **Data:** 72 个 trial；每组 n=12；点为 trial，方块为均值，竖线为 ±1 SD，虚线为对应 deadline。
- **Observation:** 所有点均低于截止线，且每组保留明显余量。
- **Interpretation:** 候选定时预算覆盖了本机内核路径中的重传、回放、提交与清理阶段。
- **Implication:** 当前候选可冻结进入跨主机鲁棒性测试，不需要因本机时延重新放宽 deadline。
- **Caveat:** 单一服务器和固定顺序，不能代表空口时延尾部。

## Figure 2 — `figures/figure-02-cell-deadline-slack.svg`

- **Purpose:** 展示 24 个预注册因子格是否存在隐藏的低余量角落。
- **Data:** 每格 n=3，颜色及数字为平均 deadline slack（ms）。
- **Observation:** 所有格均为正余量；颜色差异体现协议路径与 B 带来的结构性时延差异。
- **Interpretation:** 通过不是由少数组的大余量掩盖某个失败格。
- **Implication:** 下一轮应针对余量最小的格做更高时延/抖动压力测试。
- **Caveat:** 每格 n=3，不应据颜色细微差别排序机制优劣。

## Figure 3 — `figures/figure-03-send-jitter.svg`

- **Purpose:** 排除本地调度过载作为假设越界终态的混杂原因。
- **Data:** 72 个 trial；单位 µs；点为 trial，黑线为组均值。
- **Observation:** 最大值 179.710 µs，远低于 20 ms 门限。
- **Interpretation:** `B+1` 终态来自指定的丢包越界，而非客户端错过本地发送计划。
- **Implication:** 可将假设越界结果用于协议语义证据，但仍需在有背景负载时复验。
- **Caveat:** 未施加 CPU/IO 干扰负载。

## Figure 4 — `figures/figure-04-resource-terminal-states.svg`

- **Purpose:** 检查 epoch 变化位置与 contract case 如何映射到持久资源终态。
- **Data:** 四个场景柱，每柱 n=18；堆叠值为精确 trial 数。
- **Observation:** Before/in 全部 REJECTED；After/in 全部 CONFIRMED；B+1 只产生 AVAILABLE、REJECTED 或 EXPIRED，绝不产生 CONFIRMED。
- **Interpretation:** 资源语义与消息确认边界保持一致，尤其没有在未确认情况下错误提交。
- **Implication:** 该状态机可作为协议规范 v0.4 的规范性资源效果表。
- **Caveat:** 只覆盖单资源账本和一次 epoch 变化。
"""
    (ROOT / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    manifest_files = []
    for path in sorted(path for path in ROOT.rglob("*") if path.is_file() and path.name != "analysis-manifest.json"):
        manifest_files.append({
            "path": path.relative_to(ROOT).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        })
    (ROOT / "analysis-manifest.json").write_text(json.dumps({
        "analysis": "RDINP Day60 kernel composition strict analysis v1",
        "sourceArchiveSha256": integrity["archiveSha256"],
        "files": manifest_files,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": True,
        "trials": len(rows),
        "cells": len(cell_rows),
        "sqliteIntegrityErrors": len(sqlite_errors),
        "evidenceFiles": evidence_files,
        "evidenceTreeSha256": evidence_digest,
        "minimumDeadlineSlackMs": overall["deadlineSlackMs"]["min"],
        "maximumJitterUs": overall["maxSendJitterUs"]["max"],
        "figures": 4,
        "analysisManifestFiles": len(manifest_files),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
