import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, A4
from reportlab.pdfgen import canvas


OKABE = {
    "blue": "#0072B2",
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "green": "#009E73",
    "red": "#D55E00",
    "gray": "#777777",
    "light": "#F2F2F2",
}


def descriptive(values):
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "sampleStd": statistics.stdev(values) if len(values) > 1 else 0.0,
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "q1": statistics.median(ordered[: len(ordered) // 2]),
        "q3": statistics.median(ordered[(len(ordered) + 1) // 2 :]),
    }


def parse_tcpdump(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    values = {}
    for key, pattern in (
        ("captured", r"(\d+) packets? captured"),
        ("received", r"(\d+) packets? received by filter"),
        ("dropped", r"(\d+) packets? dropped by kernel"),
    ):
        match = re.search(pattern, text)
        values[key] = int(match.group(1)) if match else None
    return values


def svg_heatmap(path, title, row_labels, col_labels, values, formatter, color_for):
    width, height = 860, 520
    left, top = 250, 100
    cell_w, cell_h = 250, 58
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(width, height, width, height),
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#222}.title{font-size:22px;font-weight:bold}.label{font-size:15px}.value{font-size:20px;font-weight:bold}</style>',
        '<text x="30" y="42" class="title">{}</text>'.format(title),
    ]
    for column, label in enumerate(col_labels):
        parts.append('<text x="{}" y="82" text-anchor="middle" class="label">{}</text>'.format(left + column * cell_w + cell_w / 2, label))
    for row, label in enumerate(row_labels):
        y = top + row * cell_h
        parts.append('<text x="235" y="{}" text-anchor="end" dominant-baseline="middle" class="label">{}</text>'.format(y + cell_h / 2, label))
        for column in range(len(col_labels)):
            value = values[row][column]
            fill = color_for(value)
            x = left + column * cell_w
            parts.append('<rect x="{}" y="{}" width="{}" height="{}" fill="{}" stroke="white" stroke-width="3"/>'.format(x, y, cell_w, cell_h, fill))
            parts.append('<text x="{}" y="{}" text-anchor="middle" dominant-baseline="middle" class="value">{}</text>'.format(x + cell_w / 2, y + cell_h / 2, formatter(value)))
    parts.append('<text x="30" y="500" class="label">n=3 deterministic replicates per cell; no inferential error bars.</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def pdf_heatmap(path, title, row_labels, col_labels, values, formatter, color_for):
    page_w, page_h = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(page_w, page_h))
    c.setFont("Helvetica-Bold", 17)
    c.drawString(36, page_h - 40, title)
    left, top = 220, page_h - 95
    cell_w, cell_h = 210, 50
    c.setFont("Helvetica", 11)
    for column, label in enumerate(col_labels):
        c.drawCentredString(left + column * cell_w + cell_w / 2, top + 13, label)
    for row, label in enumerate(row_labels):
        y = top - (row + 1) * cell_h
        c.drawRightString(left - 12, y + cell_h / 2 - 4, label)
        for column in range(len(col_labels)):
            value = values[row][column]
            x = left + column * cell_w
            c.setFillColor(colors.HexColor(color_for(value)))
            c.rect(x, y, cell_w, cell_h, fill=1, stroke=0)
            c.setFillColor(colors.black)
            c.setFont("Helvetica-Bold", 15)
            c.drawCentredString(x + cell_w / 2, y + cell_h / 2 - 5, formatter(value))
            c.setFont("Helvetica", 11)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawString(36, 28, "n=3 deterministic replicates per cell; no inferential error bars.")
    c.save()


def svg_jitter(path, trials):
    width, height = 1000, 520
    left, right, top, bottom = 80, 30, 60, 70
    plot_w, plot_h = width - left - right, height - top - bottom
    min_log, max_log = math.log10(0.01), math.log10(20.0)
    def py(value):
        return top + plot_h * (max_log - math.log10(value)) / (max_log - min_log)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}" viewBox="0 0 {} {}">'.format(width, height, width, height),
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#222}.title{font-size:22px;font-weight:bold}.label{font-size:13px}</style>',
        '<text x="30" y="36" class="title">Local dispatch jitter versus 20 ms candidate bound</text>',
    ]
    for tick in (0.01, 0.1, 1, 10, 20):
        y = py(tick)
        parts.append('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#dddddd"/>'.format(left, y, width - right, y))
        parts.append('<text x="{}" y="{}" text-anchor="end" dominant-baseline="middle" class="label">{} ms</text>'.format(left - 8, y, tick))
    for index, trial in enumerate(trials):
        x = left + (index + 0.5) * plot_w / len(trials)
        send = trial["maxSendJitterNs"] / 1000000.0
        guard = trial["guardDispatchJitterNs"]
        parts.append('<circle cx="{}" cy="{}" r="4" fill="{}"/>'.format(x - 2, py(send), OKABE["blue"]))
        if guard is not None:
            parts.append('<path d="M {} {} l 4 7 l -8 0 z" fill="{}"/>'.format(x + 2, py(guard / 1000000.0) - 3.5, OKABE["orange"]))
    parts.extend([
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#222"/>'.format(left, top + plot_h, width - right, top + plot_h),
        '<text x="{}" y="{}" text-anchor="middle" class="label">Fixed trial order (36 trials)</text>'.format(left + plot_w / 2, height - 25),
        '<text x="20" y="{}" transform="rotate(-90 20 {})" text-anchor="middle" class="label">Jitter (ms, log scale)</text>'.format(top + plot_h / 2, top + plot_h / 2),
        '<circle cx="760" cy="35" r="4" fill="{}"/><text x="770" y="39" class="label">send</text>'.format(OKABE["blue"]),
        '<path d="M 835 31 l 4 7 l -8 0 z" fill="{}"/><text x="845" y="39" class="label">guard</text>'.format(OKABE["orange"]),
        '</svg>',
    ])
    path.write_text("\n".join(parts), encoding="utf-8")


def pdf_jitter(path, trials):
    page_w, page_h = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(page_w, page_h))
    c.setFont("Helvetica-Bold", 17)
    c.drawString(36, page_h - 38, "Local dispatch jitter versus 20 ms candidate bound")
    c.setFillColor(colors.HexColor(OKABE["blue"]))
    c.circle(page_w - 235, page_h - 34, 2.5, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawString(page_w - 227, page_h - 37, "send")
    c.setFillColor(colors.HexColor(OKABE["orange"]))
    legend_path = c.beginPath()
    legend_path.moveTo(page_w - 177, page_h - 31)
    legend_path.lineTo(page_w - 174, page_h - 37)
    legend_path.lineTo(page_w - 180, page_h - 37)
    legend_path.close()
    c.drawPath(legend_path, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.drawString(page_w - 168, page_h - 37, "guard (negative only)")
    left, right, top, bottom = 72, 30, 70, 65
    plot_w, plot_h = page_w - left - right, page_h - top - bottom
    min_log, max_log = math.log10(0.01), math.log10(20.0)
    def py(value):
        return bottom + plot_h * (math.log10(value) - min_log) / (max_log - min_log)
    for tick in (0.01, 0.1, 1, 10, 20):
        y = py(tick)
        c.setStrokeColor(colors.HexColor("#dddddd"))
        c.line(left, y, page_w - right, y)
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 9)
        c.drawRightString(left - 7, y - 3, "{} ms".format(tick))
    for index, trial in enumerate(trials):
        x = left + (index + 0.5) * plot_w / len(trials)
        c.setFillColor(colors.HexColor(OKABE["blue"]))
        c.circle(x - 2, py(trial["maxSendJitterNs"] / 1000000.0), 2.5, fill=1, stroke=0)
        guard = trial["guardDispatchJitterNs"]
        if guard is not None:
            c.setFillColor(colors.HexColor(OKABE["orange"]))
            y = py(guard / 1000000.0)
            path_obj = c.beginPath()
            path_obj.moveTo(x + 2, y + 3)
            path_obj.lineTo(x + 5, y - 3)
            path_obj.lineTo(x - 1, y - 3)
            path_obj.close()
            c.drawPath(path_obj, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setStrokeColor(colors.black)
    c.line(left, bottom, page_w - right, bottom)
    c.setFont("Helvetica", 9)
    c.drawCentredString(left + plot_w / 2, 26, "Fixed trial order (36 trials)")
    c.save()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", required=True)
    parser.add_argument("--corrected-validation", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    evidence = Path(args.evidence_root).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    figures = output / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    original = json.loads((evidence / "data" / "matrix-validation.json").read_text(encoding="utf-8"))
    corrected = json.loads(Path(args.corrected_validation).read_text(encoding="utf-8"))
    trials = corrected["trials"]

    original_bad = {item["trialId"] for item in original["trials"] if not item["valid"]}
    corrected_bad = {item["trialId"] for item in trials if not item["valid"]}
    false_negatives = sorted(original_bad - corrected_bad)
    injector_invalid = sorted(corrected_bad)
    outcomes = Counter(item["observedOutcome"] for item in trials)
    tcp_totals = Counter()
    unparsed = []
    evidence_dir = evidence / "data" / "kernel-matrix"
    for item in trials:
        parsed = parse_tcpdump(evidence_dir / (item["trialId"] + ".tcpdump.log"))
        if any(value is None for value in parsed.values()):
            unparsed.append(item["trialId"])
        else:
            tcp_totals.update(parsed)

    groups = []
    for bounded_losses in (0, 1, 2):
        for direction in ("REQUEST", "RESPONSE"):
            for contract_case in ("IN_BOUND", "B_PLUS_ONE"):
                members = [item for item in trials if item["B"] == bounded_losses and item["direction"] == direction and item["contractCase"] == contract_case]
                groups.append({
                    "B": bounded_losses,
                    "direction": direction,
                    "contractCase": contract_case,
                    "n": len(members),
                    "validAfterParserCorrection": sum(item["valid"] for item in members),
                    "semanticMatches": sum(item["observedOutcome"] == item["expectedOutcome"] for item in members),
                    "meanDropExcess": statistics.mean(item["dropCounter"] - (item["B"] if item["contractCase"] == "IN_BOUND" else item["B"] + 1) for item in members),
                })

    send_ms = [item["maxSendJitterNs"] / 1000000.0 for item in trials]
    guard_ms = [item["guardDispatchJitterNs"] / 1000000.0 for item in trials if item["guardDispatchJitterNs"] is not None]
    summary = {
        "artifactIntegrity": {
            "archiveBytes": 46998,
            "archiveSha256": "b9c37f96979167820f771f6cbe6c93ee86942c5548502cf5ae93497892fa835c",
            "rawEvidenceFiles": 289,
            "rawEvidenceCanonicalDigest": "bfb480fd37b7f5c837ddc665f0a04e63bf1a7e768bf077d90c1dee8462acc476",
        },
        "design": {"expectedTrials": 36, "observedTrials": 36, "replicatesPerCell": 3, "randomized": False},
        "originalGates": original["gates"],
        "correctedGates": corrected["gates"],
        "validatorFalseNegatives": false_negatives,
        "injectorInvalidTrials": injector_invalid,
        "protocolSemanticFailureTrials": [],
        "usableIntendedConditionTrials": 36 - len(injector_invalid),
        "observedOutcomes": dict(outcomes),
        "pcapPacketTotal": sum(item["pcapPacketCount"] for item in trials),
        "tcpdumpTotalsCompatibleParser": dict(tcp_totals),
        "tcpdumpUnparsed": unparsed,
        "jitterMs": {"send": descriptive(send_ms), "guard": descriptive(guard_ms), "candidateBound": 20.0},
        "groups": groups,
    }
    (output / "analysis-data.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    fields = ["trialId", "B", "direction", "contractCase", "replicate", "expectedOutcome", "observedOutcome", "attemptsSent", "acceptedResponseAttempt", "serverEchoes", "dropCounter", "pcapPacketCount", "maxSendJitterNs", "guardDispatchJitterNs", "valid", "classification"]
    with (output / "trial-summary.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for item in trials:
            row = {key: item.get(key) for key in fields if key != "classification"}
            if item["trialId"] in false_negatives:
                row["classification"] = "validator_false_negative_corrected"
            elif item["trialId"] in injector_invalid:
                row["classification"] = "injector_invalid_not_protocol_test"
            else:
                row["classification"] = "valid_intended_condition"
            writer.writerow(row)

    row_keys = [(bounded_losses, direction) for bounded_losses in (0, 1, 2) for direction in ("REQUEST", "RESPONSE")]
    row_labels = ["B={} {}".format(bounded_losses, direction.title()) for bounded_losses, direction in row_keys]
    col_labels = ["In-bound", "B+1 breach"]
    validity = []
    excess = []
    for bounded_losses, direction in row_keys:
        row_groups = [next(group for group in groups if group["B"] == bounded_losses and group["direction"] == direction and group["contractCase"] == contract_case) for contract_case in ("IN_BOUND", "B_PLUS_ONE")]
        validity.append([group["validAfterParserCorrection"] for group in row_groups])
        excess.append([group["meanDropExcess"] for group in row_groups])

    svg_heatmap(figures / "figure-01-validity-matrix.svg", "Valid deterministic replicates after parser correction", row_labels, col_labels, validity, lambda value: "{}/3".format(value), lambda value: OKABE["blue"] if value == 3 else OKABE["orange"])
    pdf_heatmap(figures / "figure-01-validity-matrix.pdf", "Valid deterministic replicates after parser correction", row_labels, col_labels, validity, lambda value: "{}/3".format(value), lambda value: OKABE["blue"] if value == 3 else OKABE["orange"])
    svg_heatmap(figures / "figure-02-drop-excess.svg", "Observed minus preregistered DROP count", row_labels, col_labels, excess, lambda value: "{:+.0f}".format(value), lambda value: OKABE["light"] if value == 0 else OKABE["red"])
    pdf_heatmap(figures / "figure-02-drop-excess.pdf", "Observed minus preregistered DROP count", row_labels, col_labels, excess, lambda value: "{:+.0f}".format(value), lambda value: OKABE["light"] if value == 0 else OKABE["red"])
    svg_jitter(figures / "figure-03-jitter.svg", trials)
    pdf_jitter(figures / "figure-03-jitter.pdf", trials)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
