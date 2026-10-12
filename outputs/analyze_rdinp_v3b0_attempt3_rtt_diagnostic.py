#!/usr/bin/env python3
"""Create a read-only descriptive RTT analysis bundle for V2 Attempt 3.

Only the local client evidence and the preserved host-failure archive are read.
The analysis is diagnostic, not a qualification result. Uses Python stdlib only
and emits Markdown, JSON, and standalone vector SVG figures. Existing output
directories are never overwritten.
"""
from __future__ import print_function

import argparse
import hashlib
import html
import json
import math
import pathlib
import socket
import statistics
import struct
import sys
import tarfile


HERE = pathlib.Path(__file__).resolve().parent
RUN = HERE / "rdinp-v3b0-clock-qualification-v2-attempt3"
DATA = RUN / "data" / "client"
PLAN_PATH = RUN / "qualification-plan.json"
SUMMARY_PATH = DATA / "client-summary.json"
EVENTS_PATH = DATA / "client-events.jsonl"
TRIALS_PATH = DATA / "client-trials.jsonl"
CLIENT_SUCCESS_PATH = RUN / "data" / "CLIENT-SUCCESS"
CLIENT_RUN_META_PATH = RUN / "data" / "client-run.meta"
HOST_FAILURE_ARCHIVE = HERE / "rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz"
DEFAULT_OUTPUT = HERE / "rdinp-v3b0-v2-attempt3-rtt-diagnostic-analysis"
ZERO_HASH = "0" * 64
COLORS = {
    "NO_LOSS": "#0072B2",
    "RESPONSE_DROP_2": "#E69F00",
    "B2_COMPOSED_WORST": "#009E73",
}
SCENARIO_LABELS = {
    "NO_LOSS": "NO_LOSS",
    "RESPONSE_DROP_2": "RESPONSE_DROP_2",
    "B2_COMPOSED_WORST": "B2_COMPOSED_WORST",
}


def reject_constant(value):
    raise ValueError("non-finite JSON number: " + value)


def no_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def parse_json(text):
    return json.loads(text, parse_constant=reject_constant,
                      object_pairs_hook=no_duplicate_pairs)


def read_json(path):
    return parse_json(path.read_text(encoding="utf-8"))


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def file_sha256(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as source:
        while True:
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def read_key_value_file(path):
    values = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line:
            continue
        if "=" not in line:
            raise ValueError("invalid key-value metadata line %d" % line_number)
        key, value = line.split("=", 1)
        if not key or key in values:
            raise ValueError("empty or duplicate metadata key on line %d" % line_number)
        values[key] = value
    return values


def verify_hash_chain(path):
    records = []
    errors = []
    previous = ZERO_HASH
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = parse_json(line)
        except (ValueError, TypeError) as error:
            errors.append("json:%d:%s" % (line_number, error))
            continue
        if not isinstance(record, dict):
            errors.append("record-not-object:%d" % line_number)
            continue
        if line != canonical_bytes(record).decode("utf-8"):
            errors.append("noncanonical:%d" % line_number)
        if record.get("recordIndex") != len(records):
            errors.append("index:%d" % line_number)
        if record.get("previousHash") != previous:
            errors.append("previous-hash:%d" % line_number)
        if record.get("canonicalizationId") != "RDINP-CJSON-1":
            errors.append("canonicalization:%d" % line_number)
        material = dict(record)
        observed = material.pop("recordHash", None)
        expected = hashlib.sha256(canonical_bytes(material)).hexdigest()
        if observed != expected:
            errors.append("record-hash:%d" % line_number)
        previous = observed or ZERO_HASH
        records.append(record)
    return records, errors, previous


def quantile_type7(values, probability):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("quantile of empty data")
    position = (len(ordered) - 1) * probability
    lower = int(math.floor(position))
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def descriptive(values):
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "meanNs": statistics.mean(ordered),
        "sampleStdDevNs": statistics.stdev(ordered) if len(ordered) > 1 else None,
        "medianNs": statistics.median(ordered),
        "q1Ns": quantile_type7(ordered, 0.25),
        "q3Ns": quantile_type7(ordered, 0.75),
        "p95Ns": quantile_type7(ordered, 0.95),
        "minNs": min(ordered),
        "maxNs": max(ordered),
        "over80ms": sum(value > 80_000_000 for value in ordered),
        "over250ms": sum(value > 250_000_000 for value in ordered),
    }


def parse_fragment_records(raw):
    if len(raw) < 24:
        raise ValueError("host PCAP global header is truncated")
    formats = {
        b"\xd4\xc3\xb2\xa1": ("<", 1000),
        b"\xa1\xb2\xc3\xd4": (">", 1000),
        b"\x4d\x3c\xb2\xa1": ("<", 1),
        b"\xa1\xb2\x3c\x4d": (">", 1),
    }
    if raw[:4] not in formats:
        raise ValueError("host PCAP magic is unsupported")
    endian, _ = formats[raw[:4]]
    major, minor = struct.unpack(endian + "HH", raw[4:8])
    if (major, minor) != (2, 4):
        raise ValueError("host PCAP version is unsupported")
    link_type = struct.unpack(endian + "I", raw[20:24])[0]
    link_offsets = {1: 14, 113: 16, 276: 20}
    if link_type not in link_offsets:
        raise ValueError("host PCAP link type is unsupported: %d" % link_type)
    records = 0
    fragments = []
    offset = 24
    while offset < len(raw):
        if len(raw) - offset < 16:
            raise ValueError("host PCAP record header is truncated")
        _, _, included, original = struct.unpack(endian + "IIII", raw[offset:offset + 16])
        offset += 16
        if included > original or len(raw) - offset < included:
            raise ValueError("host PCAP record body is truncated")
        packet = raw[offset:offset + included]
        offset += included
        packet_index = records
        records += 1
        ip_offset = link_offsets[link_type]
        if len(packet) < ip_offset + 20:
            continue
        if link_type == 1:
            ether_type = struct.unpack("!H", packet[12:14])[0]
        elif link_type == 113:
            ether_type = struct.unpack("!H", packet[14:16])[0]
        else:
            ether_type = struct.unpack("!H", packet[0:2])[0]
        if ether_type != 0x0800 or packet[ip_offset] >> 4 != 4:
            continue
        ip = packet[ip_offset:]
        ihl = (ip[0] & 0x0F) * 4
        if ihl < 20 or len(ip) < ihl:
            raise ValueError("host PCAP contains malformed IPv4 header")
        total_length = struct.unpack("!H", ip[2:4])[0]
        flags_fragment = struct.unpack("!H", ip[6:8])[0]
        fragment_offset = (flags_fragment & 0x1FFF) * 8
        more_fragments = bool(flags_fragment & 0x2000)
        if not more_fragments and fragment_offset == 0:
            continue
        item = {
            "packetIndex": packet_index,
            "identification": struct.unpack("!H", ip[4:6])[0],
            "sourceIp": socket.inet_ntoa(ip[12:16]),
            "destinationIp": socket.inet_ntoa(ip[16:20]),
            "ipTotalLength": total_length,
            "ipHeaderBytes": ihl,
            "moreFragments": more_fragments,
            "fragmentOffsetBytes": fragment_offset,
            "protocolNumber": ip[9],
            "sourcePort": None,
            "destinationPort": None,
            "udpLengthBytes": None,
            "udpApplicationPayloadBytes": None,
        }
        if ip[9] == 17 and fragment_offset == 0 and len(ip) >= ihl + 8:
            source_port, destination_port, udp_length = struct.unpack("!HHH", ip[ihl:ihl + 6])
            item.update({
                "sourcePort": source_port,
                "destinationPort": destination_port,
                "udpLengthBytes": udp_length,
                "udpApplicationPayloadBytes": udp_length - 8,
            })
        fragments.append(item)
    return {"recordCount": records, "linkType": link_type,
            "fragmentRecords": fragments}


def verify_host_failure_archive(path):
    with tarfile.open(str(path), "r:gz") as archive:
        names = set(archive.getnames())

        def member_json(name):
            raw = archive.extractfile(name).read()
            return parse_json(raw.decode("utf-8"))

        capture = member_json("data/capture/capture-summary.json")
        server = member_json("data/server/server-summary.json")
        relay = member_json("data/relay/relay-summary.json")
        host_meta = archive.extractfile("data/host-run.meta").read().decode("utf-8")
        tcpdump_log = archive.extractfile("data/capture/tcpdump.log").read().decode("utf-8")
        pcap_member = archive.getmember("data/capture/qualification.pcap")
        pcap_diagnostic = parse_fragment_records(archive.extractfile(
            "data/capture/qualification.pcap").read())
        evidence = {
            "archiveSha256": file_sha256(path),
            "archiveBytes": path.stat().st_size,
            "hostSuccessMarkerPresent": "data/HOST-SUCCESS" in names,
            "hostFailureMarkerPresent": "data/HOST-FAILURE" in names,
            "captureSummary": capture,
            "serverSummaryValid": server.get("valid"),
            "relaySummaryValid": relay.get("valid"),
            "relayEvidenceClass": relay.get("evidenceClass"),
            "relayRequestDropped": relay.get("counters", {}).get("requestDropped"),
            "relayResponseDropped": relay.get("counters", {}).get("responseDropped"),
            "pcapBytes": pcap_member.size,
            "pcapRecordCountFromRecordHeaders": pcap_diagnostic["recordCount"],
            "pcapLinkType": pcap_diagnostic["linkType"],
            "fragmentRecords": pcap_diagnostic["fragmentRecords"],
            "hostRunMeta": host_meta,
            "tcpdumpLog": tcpdump_log,
        }
        if capture.get("valid") is not False:
            raise ValueError("preserved host capture evidence is not marked invalid")
        if not any("fragmented-ipv4" in error for error in capture.get("errors", [])):
            raise ValueError("fragmentation failure is not present in capture summary")
        if evidence["hostSuccessMarkerPresent"]:
            raise ValueError("unexpected HOST-SUCCESS marker in failure archive")
        return evidence


def fmt_ms(ns, digits=3):
    return ("%.*f" % (digits, ns / 1000000.0))


def svg_text(x, y, text, size=13, anchor="middle", color="#222222", weight="normal"):
    return '<text x="%.2f" y="%.2f" text-anchor="%s" fill="%s" font-size="%d" font-family="Arial, sans-serif" font-weight="%s">%s</text>' % (
        x, y, anchor, color, size, weight, html.escape(str(text)))


def write_scatter_svg(path, by_scenario):
    width, height = 1320, 660
    left, right, top, bottom = 76, 30, 94, 78
    panel_gap = 42
    panel_width = (width - left - right - 2 * panel_gap) / 3.0
    plot_height = height - top - bottom
    max_y = 12.0
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1320" height="660" viewBox="0 0 1320 660">',
        '<title>Client-observed V2 Attempt 3 probe RTTs by scenario</title>',
        '<desc>Seventy-five matched successful client send-response pairs from one run, shown by sample sequence within each scenario. The y-axis is milliseconds.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        svg_text(width / 2, 30, "V2 Attempt 3: observed per-probe client RTT", 20, weight="bold"),
        svg_text(width / 2, 54, "Raw successful samples only; one run per scenario (n=25 each). Candidate 80 ms and V2-configured 250 ms RTOs are above this 0–12 ms panel scale.", 12),
    ]
    for panel_index, scenario in enumerate(["NO_LOSS", "RESPONSE_DROP_2", "B2_COMPOSED_WORST"]):
        x0 = left + panel_index * (panel_width + panel_gap)
        x1 = x0 + panel_width
        y0 = top
        y1 = top + plot_height
        parts.append(svg_text((x0 + x1) / 2, 82, SCENARIO_LABELS[scenario] + " (n=25)", 14, weight="bold"))
        for tick in range(0, 13, 2):
            y = y1 - tick / max_y * plot_height
            parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#d9d9d9" stroke-width="1"/>' % (x0, y, x1, y))
            if panel_index == 0:
                parts.append(svg_text(left - 12, y + 4, str(tick), 11, anchor="end", color="#444444"))
        for tick in [1, 5, 10, 15, 20, 25]:
            x = x0 + (tick - 0.5) / 25.0 * panel_width
            parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#eeeeee" stroke-width="1"/>' % (x, y0, x, y1))
            parts.append(svg_text(x, y1 + 20, str(tick), 10, color="#444444"))
        parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#222222" stroke-width="1.4"/>' % (x0, y1, x1, y1))
        parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#222222" stroke-width="1.4"/>' % (x0, y0, x0, y1))
        for row in sorted(by_scenario[scenario], key=lambda value: value["sequence"]):
            x = x0 + (row["sequence"] - 0.5) / 25.0 * panel_width
            ms = row["rttNs"] / 1000000.0
            y = y1 - ms / max_y * plot_height
            marker = "circle"
            if row["attempt"] == 3:
                marker = "triangle"
            elif row["attempt"] == 9:
                marker = "diamond"
            color = COLORS[scenario]
            if marker == "circle":
                parts.append('<circle cx="%.2f" cy="%.2f" r="4.3" fill="%s" stroke="#222222" stroke-width="0.5"/>' % (x, y, color))
            elif marker == "triangle":
                points = "%.2f,%.2f %.2f,%.2f %.2f,%.2f" % (x, y - 5, x - 4.7, y + 3.6, x + 4.7, y + 3.6)
                parts.append('<polygon points="%s" fill="%s" stroke="#222222" stroke-width="0.5"/>' % (points, color))
            else:
                points = "%.2f,%.2f %.2f,%.2f %.2f,%.2f %.2f,%.2f" % (x, y - 5, x + 5, y, x, y + 5, x - 5, y)
                parts.append('<polygon points="%s" fill="%s" stroke="#222222" stroke-width="0.5"/>' % (points, color))
    parts.append(svg_text(width / 2, height - 23, "Successful sample sequence (1–25)", 13))
    parts.append('<text x="22" y="%.2f" transform="rotate(-90 22 %.2f)" text-anchor="middle" fill="#222222" font-size="13" font-family="Arial, sans-serif">Client-observed RTT (ms)</text>' % (top + plot_height / 2, top + plot_height / 2))
    parts.append(svg_text(width - right - 2, height - 47, "Marker: ○ attempt 1   △ attempt 3   ◇ attempt 9", 11, anchor="end", color="#333333"))
    parts.append("</svg>\n")
    path.write_text("\n".join(parts), encoding="utf-8")


def write_ecdf_svg(path, by_scenario):
    width, height = 1180, 690
    left, right, top, bottom = 100, 70, 78, 90
    x0, x1 = left, width - right
    y0, y1 = top, height - bottom
    log_min, log_max = math.log10(1.0), math.log10(300.0)

    def xcoord(ms):
        return x0 + (math.log10(ms) - log_min) / (log_max - log_min) * (x1 - x0)

    def ycoord(probability):
        return y1 - probability * (y1 - y0)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="690" viewBox="0 0 1180 690">',
        '<title>Empirical CDF of observed V2 Attempt 3 probe RTTs</title>',
        '<desc>Three descriptive ECDF curves with logarithmic millisecond x-axis, candidate 80 ms threshold and actual V2 250 ms timeout.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        svg_text(width / 2, 34, "Observed probe RTT distribution and candidate deadlines", 20, weight="bold"),
        svg_text(width / 2, 58, "Each curve is one scenario from the same client run; not independent replicate runs", 12),
    ]
    for percent in [0, 25, 50, 75, 100]:
        p = percent / 100.0
        y = ycoord(p)
        parts.append('<line x1="%d" y1="%.2f" x2="%d" y2="%.2f" stroke="#dedede" stroke-width="1"/>' % (x0, y, x1, y))
        parts.append(svg_text(x0 - 12, y + 4, str(percent) + "%", 11, anchor="end", color="#444444"))
    ticks = [1, 2, 5, 10, 20, 50, 80, 100, 250]
    for tick in ticks:
        x = xcoord(tick)
        parts.append('<line x1="%.2f" y1="%d" x2="%.2f" y2="%.2f" stroke="#eeeeee" stroke-width="1"/>' % (x, y0, x, y1))
        parts.append(svg_text(x, y1 + 22, str(tick), 10, color="#444444"))
    for threshold, label, color in [(80, "candidate 80 ms", "#D55E00"), (250, "V2 timeout 250 ms", "#666666")]:
        x = xcoord(threshold)
        parts.append('<line x1="%.2f" y1="%d" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="1.8" stroke-dasharray="7,5"/>' % (x, y0, x, y1, color))
        parts.append(svg_text(x, y0 - 12, label, 11, color=color, weight="bold"))
    for scenario in ["NO_LOSS", "RESPONSE_DROP_2", "B2_COMPOSED_WORST"]:
        values = sorted(row["rttNs"] / 1000000.0 for row in by_scenario[scenario])
        commands = ["M %.2f %.2f" % (xcoord(1.0), ycoord(0.0))]
        level = 0.0
        for index, value in enumerate(values):
            next_level = (index + 1) / float(len(values))
            commands.append("L %.2f %.2f" % (xcoord(value), ycoord(level)))
            commands.append("L %.2f %.2f" % (xcoord(value), ycoord(next_level)))
            level = next_level
        commands.append("L %.2f %.2f" % (xcoord(300.0), ycoord(1.0)))
        dash = {"NO_LOSS": "", "RESPONSE_DROP_2": " stroke-dasharray=\"8,4\"", "B2_COMPOSED_WORST": " stroke-dasharray=\"2,4\""}[scenario]
        parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="2.6"%s/>' % (" ".join(commands), COLORS[scenario], dash))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#222222" stroke-width="1.4"/>' % (x0, y1, x1, y1))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#222222" stroke-width="1.4"/>' % (x0, y0, x0, y1))
    parts.append(svg_text(width / 2, height - 24, "Client-observed RTT (ms, logarithmic axis)", 13))
    parts.append('<text x="22" y="%.2f" transform="rotate(-90 22 %.2f)" text-anchor="middle" fill="#222222" font-size="13" font-family="Arial, sans-serif">Empirical cumulative proportion</text>' % ((y0 + y1) / 2, (y0 + y1) / 2))
    legend_y = height - 51
    x = left
    for scenario in ["NO_LOSS", "RESPONSE_DROP_2", "B2_COMPOSED_WORST"]:
        parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="3"/>' % (x, legend_y, x + 35, legend_y, COLORS[scenario]))
        parts.append(svg_text(x + 44, legend_y + 4, scenario, 11, anchor="start"))
        x += 280
    parts.append("</svg>\n")
    path.write_text("\n".join(parts), encoding="utf-8")


def build_bundle(output_dir):
    if output_dir.exists():
        raise ValueError("refusing to overwrite existing output directory: " + str(output_dir))
    if not RUN.is_dir() or not HOST_FAILURE_ARCHIVE.is_file():
        raise ValueError("required local V2 run or preserved host-failure archive is missing")

    plan = read_json(PLAN_PATH)
    summary = read_json(SUMMARY_PATH)
    event_records, event_errors, event_head = verify_hash_chain(EVENTS_PATH)
    trial_records, trial_errors, trial_head = verify_hash_chain(TRIALS_PATH)
    if event_errors or trial_errors:
        raise ValueError("client evidence hash chain failed: " + repr(event_errors + trial_errors))
    if event_head != summary.get("eventChainHead"):
        raise ValueError("client event chain head does not match summary")
    if trial_head != summary.get("trialChainHead"):
        raise ValueError("client trial chain head does not match summary")
    if summary.get("valid") is not True or summary.get("errors"):
        raise ValueError("client-side summary is not marked valid")
    if summary.get("planSha256") != plan.get("planSha256"):
        raise ValueError("client summary and plan identities differ")

    plan_by_id = dict((trial["trialId"], trial) for trial in plan["trials"])
    sends = {}
    responses = {}
    sends_by_trial = {}
    responses_by_trial = {}
    timeouts_by_trial = {}
    for record in event_records:
        event = record.get("event")
        if event == "CLIENT_PROBE_SEND":
            key = (record.get("trialId"), record.get("sequence"), record.get("attempt"))
            if key in sends:
                raise ValueError("duplicate client probe send key: " + repr(key))
            sends[key] = record
            sends_by_trial[key[0]] = sends_by_trial.get(key[0], 0) + 1
        elif event == "CLIENT_PROBE_RESPONSE":
            key = (record.get("trialId"), record.get("sequence"), record.get("attempt"))
            if key in responses:
                raise ValueError("duplicate client probe response key: " + repr(key))
            responses[key] = record
            responses_by_trial[key[0]] = responses_by_trial.get(key[0], 0) + 1
        elif event == "CLIENT_PROBE_TIMEOUT":
            trial_id = record.get("trialId")
            timeouts_by_trial[trial_id] = timeouts_by_trial.get(trial_id, 0) + 1

    rows = []
    for key, response in responses.items():
        if key not in sends:
            raise ValueError("response without matching send: " + repr(key))
        sent = sends[key]
        delta = int(response["clientReceiveMonotonicNs"]) - int(sent["clientSendMonotonicNs"])
        if delta < 0:
            raise ValueError("negative client-monotonic RTT: " + repr(key))
        trial = plan_by_id[key[0]]
        rows.append({
            "trialId": key[0], "scenario": trial["scenario"],
            "sequence": int(key[1]), "attempt": int(key[2]),
            "rttNs": delta,
        })

    if len(rows) != int(summary.get("observedSamples", -1)):
        raise ValueError("matched sample count differs from client summary")
    if set(responses) - set(sends):
        raise ValueError("unmatched response identity exists")
    by_scenario = {}
    for scenario in [trial["scenario"] for trial in plan["trials"]]:
        by_scenario[scenario] = [row for row in rows if row["scenario"] == scenario]
    for trial in plan["trials"]:
        trial_id = trial["trialId"]
        if sends_by_trial.get(trial_id, 0) != trial["expectedClientProbeSends"]:
            raise ValueError("send count differs from plan for " + trial_id)
        if responses_by_trial.get(trial_id, 0) != trial["expectedClientProbeResponses"]:
            raise ValueError("response count differs from plan for " + trial_id)
        if len(by_scenario[trial["scenario"]]) != 25:
            raise ValueError("expected 25 matched samples for " + trial_id)

    all_rtt = [row["rttNs"] for row in rows]
    overall_stats = descriptive(all_rtt)
    scenario_stats = dict((scenario, descriptive([row["rttNs"] for row in data]))
                          for scenario, data in by_scenario.items())
    attempts_by_scenario = dict((scenario, dict(sorted(
        (str(attempt), sum(1 for row in data if row["attempt"] == attempt))
        for attempt in set(row["attempt"] for row in data)
    ))) for scenario, data in by_scenario.items())

    host = verify_host_failure_archive(HOST_FAILURE_ARCHIVE)
    marker = CLIENT_SUCCESS_PATH.read_text(encoding="utf-8").strip()
    run_meta = read_key_value_file(CLIENT_RUN_META_PATH)
    expected_client_marker = "RDINP V3-B0 CLOCK QUALIFICATION CLIENT: COMPLETE"
    if marker != expected_client_marker:
        raise ValueError("client completion marker differs from the expected success marker")
    planned_trial_ids = set(plan_by_id)
    if set(summary.get("completedTrialIds", [])) != planned_trial_ids:
        raise ValueError("client summary completed trial IDs differ from the frozen plan")
    if summary.get("matrixAcknowledged") is not True:
        raise ValueError("client summary does not acknowledge matrix completion")
    if int(summary.get("observedTrials", -1)) != len(planned_trial_ids):
        raise ValueError("client summary observed trial count differs from the frozen plan")
    if run_meta.get("clientExitCode") != "0":
        raise ValueError("client-run metadata does not record exit code 0")
    if run_meta.get("attemptOrdinal") != str(summary.get("attemptOrdinal")):
        raise ValueError("client-run metadata and summary attempt ordinals differ")
    if run_meta.get("clientId") != summary.get("clientId"):
        raise ValueError("client-run metadata and summary client IDs differ")
    if run_meta.get("clientBootId") != summary.get("clientBootId"):
        raise ValueError("client-run metadata and summary boot IDs differ")
    if run_meta.get("packageManifestSha256") != file_sha256(RUN / "study-manifest.json"):
        raise ValueError("client-run metadata package manifest hash does not match the bundle")
    if any(record.get("studyRunId") != summary.get("studyRunId")
           for record in event_records + trial_records):
        raise ValueError("client event or trial record has a different study run ID")

    finalize_requests = [record for record in event_records
                         if record.get("event") == "CLIENT_CONTROL_SEND" and
                         record.get("messageType") == "B0_FINALIZE_REQUEST"]
    finalize_acks = [record for record in event_records
                     if record.get("event") == "CLIENT_CONTROL_RESPONSE" and
                     record.get("messageType") == "B0_FINALIZE_ACK"]
    fragment_records = host["fragmentRecords"]
    client_to_server_fragments = [item for item in fragment_records
                                  if item["destinationPort"] == 46071]
    server_to_client_fragments = [item for item in fragment_records
                                  if item["sourcePort"] == 46071]
    if len(finalize_requests) != 3 or len(finalize_acks) != 3:
        raise ValueError("expected one finalization request and ACK per planned trial")
    if len(client_to_server_fragments) != 3 or len(server_to_client_fragments) != 3:
        raise ValueError("expected three captured first fragments in each direction")
    if [item["udpApplicationPayloadBytes"] for item in client_to_server_fragments] != [
            int(record["payloadBytes"]) for record in finalize_requests]:
        raise ValueError("client finalization request sizes do not match captured UDP datagrams")
    if [item["udpApplicationPayloadBytes"] for item in server_to_client_fragments] != [
            int(record["payloadBytes"]) for record in finalize_acks]:
        raise ValueError("client finalization ACK sizes do not match captured UDP datagrams")
    host["clientFinalizeDatagramSizeMatches"] = True
    host["pcapContainsNonInitialFragmentRecords"] = any(
        item["fragmentOffsetBytes"] != 0 for item in fragment_records)
    host["clientFinalizeDatagrams"] = []
    for request, ack in zip(finalize_requests, finalize_acks):
        if request.get("trialId") != ack.get("trialId"):
            raise ValueError("finalization request and ACK trial order differs")
        request_bytes = int(request["payloadBytes"])
        ack_bytes = int(ack["payloadBytes"])
        host["clientFinalizeDatagrams"].append({
            "trialId": request["trialId"],
            "requestPayloadBytes": request_bytes,
            "requestUdpLengthBytes": request_bytes + 8,
            "requestIpFragmentCountAtMtu1500": int(math.ceil((request_bytes + 8) / 1480.0)),
            "ackPayloadBytes": ack_bytes,
            "ackUdpLengthBytes": ack_bytes + 8,
            "ackIpFragmentCountAtMtu1500": int(math.ceil((ack_bytes + 8) / 1480.0)),
        })
    minimum_fragment_count = sum(
        item["requestIpFragmentCountAtMtu1500"] +
        item["ackIpFragmentCountAtMtu1500"]
        for item in host["clientFinalizeDatagrams"])
    host["minimumIpFragmentCountAtMtu1500"] = minimum_fragment_count
    host["minimumUncapturedNonInitialFragmentsAtMtu1500"] = (
        minimum_fragment_count - len(fragment_records))

    input_files = [PLAN_PATH, SUMMARY_PATH, EVENTS_PATH, TRIALS_PATH,
                   RUN / "study-manifest.json", CLIENT_SUCCESS_PATH, CLIENT_RUN_META_PATH,
                   HOST_FAILURE_ARCHIVE]
    input_hashes = dict((path.name if path != HOST_FAILURE_ARCHIVE else path.name,
                         file_sha256(path)) for path in input_files)
    diagnostic = {
        "status": "DESCRIPTIVE_CLIENT_DIAGNOSTIC_ONLY",
        "analysisQuestion": "What client-observed probe send-to-valid-response times occurred in the preserved V2 Attempt 3 run, and how do they compare descriptively with candidate/previous RTO values?",
        "unitOfAnalysis": "one matched CLIENT_PROBE_SEND / CLIENT_PROBE_RESPONSE pair, keyed by trialId + sequence + attempt",
        "runId": summary.get("studyRunId"),
        "attemptOrdinal": summary.get("attemptOrdinal"),
        "clientSideRunValid": summary.get("valid"),
        "clientCompletionMarker": marker,
        "clientProcessExitCodeRecordedInBundle": int(run_meta["clientExitCode"]),
        "overallQualificationValid": False,
        "eventRecordCount": len(event_records),
        "eventHashChainValid": True,
        "trialRecordCount": len(trial_records),
        "trialHashChainValid": True,
        "matchedProbeResponses": len(rows),
        "clientProbeSendsByTrial": sends_by_trial,
        "clientProbeResponsesByTrial": responses_by_trial,
        "clientProbeTimeoutsByTrial": timeouts_by_trial,
        "attemptsByScenario": attempts_by_scenario,
        "configuredV2AttemptTimeoutMs": plan["attemptTimeoutMs"],
        "candidateFreshnessRtoMsComparedDescriptively": 80,
        "overall": overall_stats,
        "byScenario": scenario_stats,
        "hostFailureEvidence": host,
        "inputSha256": input_hashes,
        "limitations": [
            "Only one client run exists; individual samples within a run are correlated and are not independent replicate runs.",
            "The client used the V2 configured 250-ms attempt timeout; 80 ms is a prospective candidate, not the tested timeout.",
            "This run is not an accepted end-to-end qualification because the preserved PCAP parser rejected fragmented IPv4 and HOST-SUCCESS is absent.",
            "The run is classified as cross-host application-gateway behavior, not kernel/network-loss or 6G radio-link qualification.",
            "Observed RTTs are client-monotonic send-to-valid-response elapsed times and include client-side processing/scheduling; they are not a one-way delay bound.",
        ],
    }

    output_dir.mkdir(parents=True)
    figures = output_dir / "figures"
    figures.mkdir()
    write_scatter_svg(figures / "figure-01-probe-rtt-by-scenario.svg", by_scenario)
    write_ecdf_svg(figures / "figure-02-probe-rtt-ecdf.svg", by_scenario)
    (output_dir / "analysis-result.json").write_text(
        json.dumps(diagnostic, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    table_rows = []
    for scenario in ["NO_LOSS", "RESPONSE_DROP_2", "B2_COMPOSED_WORST"]:
        stats = scenario_stats[scenario]
        table_rows.append(
            "| %s | %d | %s ± %s | %s [%s, %s] | %s | %s | %d | %d |" % (
                scenario, stats["n"], fmt_ms(stats["meanNs"]),
                fmt_ms(stats["sampleStdDevNs"]), fmt_ms(stats["medianNs"]),
                fmt_ms(stats["q1Ns"]), fmt_ms(stats["q3Ns"]),
                fmt_ms(stats["p95Ns"]), fmt_ms(stats["maxNs"]),
                stats["over80ms"], stats["over250ms"]))
    overall = overall_stats
    analysis_md = """# V2 Attempt 3 RTT diagnostic analysis

Status: descriptive diagnosis only. This is not an accepted qualification result and does not validate the prospective 80-ms RTO.

## Question and evidence unit

Question: what client-observed probe request-send to valid-response elapsed times appear in the preserved V2 Attempt 3, and what do they say descriptively about the candidate 80-ms freshness-critical RTO?

The unit is one matched `CLIENT_PROBE_SEND` / `CLIENT_PROBE_RESPONSE`, joined by `(trialId, sequence, attempt)` and timed using client-local monotonic timestamps. This is an application round-trip sample, not one-way delay.

## Evidence integrity and boundary

- Client summary: valid, no client-side errors; the `CLIENT: COMPLETE` marker is present; `client-run.meta` records exit code 0 and matches the bundle manifest hash; 3 trials, 75 matched responses, 85 sends. Event hash chain: 227 records, valid. Trial hash chain: 3 records, valid; all records match the summary run ID.
- Overall qualification: **invalid**. The preserved host archive reports `captureSummary.valid=false`, `pcap-packet-52:fragmented-ipv4`, no `HOST-SUCCESS`, and only client/server/relay component validity. `tcpdump` counted 204 packets, but the PCAP parser rejected the capture; the zero-drop counter does not repair that evidence gap.
- Root-cause evidence: client finalization request/ACK payload sizes are 14,405/2,940 bytes, 14,421/2,964 bytes, and 14,425/2,970 bytes by trial; the six captured first-fragment UDP payload lengths match those event-ledger byte counts exactly. Each captured first fragment has IPv4 total length 1,500, a 20-byte IPv4 header, MF=1 and offset=0. At 1,500-byte MTU, those six datagrams require at least 38 IP fragments total (requests: 10 each; ACKs: 2, 3 and 3); only the six first fragments appear in this PCAP, so at least 32 non-initial fragments are absent. The strict V2 parser rejects fragments; the capture filter is `udp port 46071`, consistent with non-initial fragments—which lack a UDP port header—not being available for reassembly. This is an instrumentation/oversized-control-datagram failure, not evidence that probe RTTs exceeded their candidate threshold.
- Evidence class: cross-host application gateway. It is not kernel-loss, arbitrary wireless-path, or 6G radio qualification.
- V2's configured per-attempt timeout was 250 ms. The 80-ms value is a prospective V3 candidate and was not exercised by this run.

## Observation

Across 75 matched client samples, median RTT was **%s ms** (IQR **%s–%s ms**), mean **%s ms** (within-run sample SD **%s ms**), p95 **%s ms**, and maximum **%s ms**. No recorded successful sample exceeded 80 ms or 250 ms. The maximum observed value leaves %.3f ms below the proposed 80-ms threshold in this single run.

The no-loss, two-response-drop, and composed-B2 trials each provide 25 completed samples. In the composed-B2 trial the successful response for the preselected target sequence arrived on attempt 9; this demonstrates that the client run completed that planned attempt pattern, not that its host capture qualified.

## Interpretation and decision

The observed client RTTs are compatible with an 80-ms candidate on this one execution. They do **not** establish an 80-ms upper bound: there is one run, samples share a host/run and are correlated, the tested timeout was 250 ms, and the overall capture failed. No confidence interval, p-value, or between-run effect size is justified. Keep 80 ms as an unqualified design candidate; qualify it only after a valid, instrumented implementation run with repetitions and measured scheduling/queueing margins.

## Figures

- Figure 1 shows every successful sample by scenario and sequence; no error bars are used because these are raw observations from one run.
- Figure 2 shows descriptive empirical CDFs against the 80-ms candidate and 250-ms tested timeout. It is not an estimate of a population distribution.

See `stats-appendix.md` and `figure-catalog.md` for exact statistics, input hashes, captions, interpretation limits, and reproducibility details.
""" % (
        fmt_ms(overall["medianNs"]), fmt_ms(overall["q1Ns"]), fmt_ms(overall["q3Ns"]),
        fmt_ms(overall["meanNs"]), fmt_ms(overall["sampleStdDevNs"]),
        fmt_ms(overall["p95Ns"]), fmt_ms(overall["maxNs"]),
        80.0 - overall["maxNs"] / 1000000.0)
    (output_dir / "analysis-report.md").write_text(analysis_md, encoding="utf-8")

    stats_md = """# Statistics appendix — V2 Attempt 3 RTT diagnostic

## Metric and comparison question

- Metric: `clientReceiveMonotonicNs - clientSendMonotonicNs`, in milliseconds.
- Lower is faster; this metric is client-observed application round-trip elapsed time, not one-way network delay.
- Unit: each successful matched probe attempt. Grouping is by the three planned scenario/trials.
- Observations: n=75 matched sends/responses (25 per scenario), all from one Attempt Ordinal 3 client run. Independent run count: **1**.
- Comparison question: descriptive threshold check against prospective 80-ms RTO and the actually configured V2 250-ms attempt timeout; no treatment-effect comparison.
- Quantiles use Hyndman–Fan Type 7 linear interpolation. SD is sample SD among within-run observations and is descriptive only.

## Descriptive table

| Scenario | n | Mean ± sample SD (ms) | Median [Q1, Q3] (ms) | p95 (ms) | Max (ms) | >80 ms | >250 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
%s
| **All scenarios** | %d | %s ± %s | %s [%s, %s] | %s | %s | %d | %d |

Attempt distribution among the 75 successful responses: attempt 1 = 73; attempt 3 = 1; attempt 9 = 1. The planned client sends totaled 85; 10 attempts timed out before a valid response, corresponding to injected application-relay losses in the two loss trials. Scenario-specific sends/responses/timeouts and exact nanosecond summaries are in `analysis-result.json`.

## Assumptions and inference gate

No normality, equal-variance, or significance tests were run. Such tests would not answer the threshold-qualification question and the 75 observations are clustered within a single execution. There are no independent repeated runs for a confidence interval over run-level performance, no paired baseline, and no valid whole-run capture. Therefore no CI, p-value, effect size, or generalization claim is reported.

## Evidence integrity and failure boundary

Client event and trial hash chains match their summary heads and every event/trial run ID matches the client summary. The bundle contains a `CLIENT: COMPLETE` marker and `client-run.meta` records exit code 0 with the matching manifest hash. The end-to-end host archive has `captureSummary.valid=false`: the capture validator reports an IPv4-fragment error, and no `HOST-SUCCESS` marker exists. The six captured first fragments exactly match the three client finalization request/ACK payload sizes, but the full datagrams are absent from this PCAP. Raw tcpdump's 204 captured / 204 received / 0 dropped counters do not establish that the PCAP contains complete, parseable datagrams. The host archive SHA-256 and all input hashes are in `analysis-result.json`.

The three `B0_FINALIZE_REQUEST` datagrams are 14,405–14,425 application bytes, and the three `B0_FINALIZE_ACK` datagrams are 2,940–2,970 bytes. With the observed 1,500-byte IPv4 fragment size and 20-byte headers, the datagrams require at least 38 IP fragments total: 10 per request, and 2/3/3 per ACK. The filtered PCAP contains six first fragments only, leaving at least 32 non-initial fragments absent. This is consistent with the `udp port 46071` capture filter omitting non-initial fragments, which carry no UDP ports. The V3 draft's bounded SAMPLE/CHUNK transfers are the protocol-level remedy to validate: every `sendto` must stay within the frozen 1,000-byte application payload limit; this report does not assert that a V3 implementation or host run has passed.

## Decision relevance

Observed max %s ms is below 80 ms in this one client run, while V2 used a 250-ms timeout. This is a compatibility observation, not a qualified bound. Before freezing the candidate RTO, obtain valid host capture, several independent runs, timing instrumentation for scheduler/queueing, and production endpoint deadline behavior.
""" % (
        "\n".join(table_rows), overall["n"], fmt_ms(overall["meanNs"]),
        fmt_ms(overall["sampleStdDevNs"]), fmt_ms(overall["medianNs"]),
        fmt_ms(overall["q1Ns"]), fmt_ms(overall["q3Ns"]), fmt_ms(overall["p95Ns"]),
        fmt_ms(overall["maxNs"]), overall["over80ms"], overall["over250ms"],
        fmt_ms(overall["maxNs"]))
    (output_dir / "stats-appendix.md").write_text(stats_md, encoding="utf-8")

    catalog = """# Figure catalog — V2 Attempt 3 RTT diagnostic

## Figure 1 — raw per-probe client RTT by scenario

- File: `figures/figure-01-probe-rtt-by-scenario.svg`
- Purpose: show sample-to-sample spread and whether the target-sequence retransmission visibly differs from the other completed probes.
- Data: 75 successful matched send/response pairs; 25 from each single-run scenario; keyed and checked against the client event ledger.
- Axes: x = planned sample sequence 1–25; y = client-monotonic elapsed time in milliseconds, linear 0–12 ms scale. Panels are NO_LOSS, RESPONSE_DROP_2, B2_COMPOSED_WORST.
- Caption: “Client-observed per-probe send-to-valid-response elapsed time for V2 Attempt 3. Each panel shows 25 samples from one scenario in one client run; markers indicate the successful transport attempt number. No error bars are shown because points are raw observations and there is one run per scenario. Overall qualification is invalid due to fragmented-PCAP evidence.”
- Observation: every point lies below 10.15 ms; the only successful attempts above 1 are the planned target sequence responses at attempts 3 and 9.
- Interpretation checklist: do not infer an 80-ms worst-case bound; do not treat 25 within-run points as 25 independent runs; the y-axis intentionally focuses on observed data and does not display the RTO threshold.

## Figure 2 — empirical CDF with deadline references

- File: `figures/figure-02-probe-rtt-ecdf.svg`
- Purpose: display the observed tail relative to the prospective 80-ms RTO and the 250-ms timeout actually used.
- Data: the same 75 matched pairs, shown as three scenario ECDFs; no smoothing or confidence bands.
- Axes: x = RTT in milliseconds on a logarithmic 1–300 ms axis; y = empirical cumulative proportion.
- Caption: “Descriptive empirical CDF of client-observed V2 Attempt 3 probe RTT samples (n=25 per scenario, one run per scenario). Vertical lines mark the 80-ms prospective candidate and 250-ms V2 timeout. Curves are not population estimates; no confidence bands are implied.”
- Observation: all three ECDFs reach 100% by the maximum observed sample (10.1497 ms), well before either reference line.
- Interpretation checklist: this supports only compatibility of observed samples; 80 ms was not the configured timeout; no tail guarantee, network-wide bound, or qualification follows.
"""
    (output_dir / "figure-catalog.md").write_text(catalog, encoding="utf-8")
    return diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT),
                        help="new output directory; refuses to overwrite")
    args = parser.parse_args()
    try:
        result = build_bundle(pathlib.Path(args.output_dir))
    except (IOError, OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        sys.stderr.write("RTT diagnostic analysis stopped: %s\n" % error)
        return 1
    print(json.dumps({
        "status": result["status"],
        "clientSideRunValid": result["clientSideRunValid"],
        "overallQualificationValid": result["overallQualificationValid"],
        "matchedProbeResponses": result["matchedProbeResponses"],
        "overallMedianMs": result["overall"]["medianNs"] / 1000000.0,
        "overallMaxMs": result["overall"]["maxNs"] / 1000000.0,
        "over80ms": result["overall"]["over80ms"],
        "outputDir": args.output_dir,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
