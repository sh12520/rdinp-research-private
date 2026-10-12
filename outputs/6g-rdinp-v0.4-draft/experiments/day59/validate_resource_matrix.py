#!/usr/bin/env python3
import argparse
import csv
import json
import re
import struct
import sys
from collections import Counter
from pathlib import Path


REQUESTED = {"cpuMilli": 3000, "bandwidthKbps": 12000}
ZERO = {"cpuMilli": 0, "bandwidthKbps": 0}
SCENARIOS = (
    "STABLE_FEASIBLE",
    "STABLE_INFEASIBLE",
    "EPOCH_BEFORE_RESERVE",
    "EPOCH_AFTER_RESERVE",
)


def expected_trials():
    rows = []
    index = 0
    for scenario in SCENARIOS:
        for replicate in (1, 2, 3):
            committed = scenario in ("STABLE_FEASIBLE", "EPOCH_AFTER_RESERVE")
            if scenario == "STABLE_INFEASIBLE":
                reason = "INSUFFICIENT_RESOURCES"
            elif scenario == "EPOCH_BEFORE_RESERVE":
                reason = "RESOURCE_EPOCH_CHANGED_INFEASIBLE"
            else:
                reason = "COMMIT_APPLIED"
            rows.append({
                "trialId": "D59-RS-{}-R{}".format(scenario, replicate),
                "scenario": scenario,
                "replicate": replicate,
                "clientPort": 49500 + index,
                "serverPort": 49200,
                "expectedPcapPacketCount": 16 if committed else 8,
                "expectedOutcome": "RESOURCE_COMMITTED" if committed else "RESOURCE_REJECTED",
                "expectedReason": reason,
                "evaluatedResourceEpoch": 1 if scenario in ("STABLE_FEASIBLE", "STABLE_INFEASIBLE", "EPOCH_AFTER_RESERVE") else 2,
                "currentResourceEpoch": 2 if scenario in ("EPOCH_BEFORE_RESERVE", "EPOCH_AFTER_RESERVE") else 1,
            })
            index += 1
    return rows


def read_json(path, errors, label):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:
        errors.append("{}:{}".format(label, error))
        return None


def read_jsonl(path, errors, label):
    rows = []
    try:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                rows.append(json.loads(line))
    except Exception as error:
        errors.append("{}:{}".format(label, error))
    return rows


def pcap_records(path, errors):
    try:
        data = path.read_bytes()
        if len(data) < 24:
            raise ValueError("short global header")
        magic = data[:4]
        if magic == b"\xd4\xc3\xb2\xa1":
            endian = "<"
        elif magic == b"\xa1\xb2\xc3\xd4":
            endian = ">"
        else:
            raise ValueError("unsupported magic")
        linktype = struct.unpack(endian + "I", data[20:24])[0]
        offset = 24
        packets = []
        while offset < len(data):
            if offset + 16 > len(data):
                raise ValueError("truncated record header")
            _, _, included, _ = struct.unpack(endian + "IIII", data[offset:offset + 16])
            offset += 16
            if offset + included > len(data):
                raise ValueError("truncated packet")
            packets.append((linktype, data[offset:offset + included]))
            offset += included
        return packets
    except Exception as error:
        errors.append("pcap:{}".format(error))
        return []


def udp_payload(linktype, packet):
    if linktype == 113:
        ip_offset = 16
    elif linktype == 1:
        ip_offset = 14
    else:
        return None
    if len(packet) < ip_offset + 28 or packet[ip_offset] >> 4 != 4:
        return None
    ihl = (packet[ip_offset] & 15) * 4
    if packet[ip_offset + 9] != 17:
        return None
    udp_offset = ip_offset + ihl
    if len(packet) < udp_offset + 8:
        return None
    length = struct.unpack("!H", packet[udp_offset + 4:udp_offset + 6])[0]
    return packet[udp_offset + 8:udp_offset + length]


def parse_wire(path, errors):
    messages = []
    for linktype, packet in pcap_records(path, errors):
        payload = udp_payload(linktype, packet)
        if payload is None:
            continue
        try:
            messages.append(json.loads(payload.decode("utf-8")))
        except Exception:
            errors.append("pcap-non-json-udp-payload")
    return messages


def parse_tcpdump(path, errors):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as error:
        errors.append("tcpdump:{}".format(error))
        return {"captured": None, "received": None, "dropped": None, "receivedMinusCaptured": None}
    patterns = {
        "captured": r"(\d+) packets? captured",
        "received": r"(\d+) packets? received by filter",
        "dropped": r"(\d+) packets? dropped by kernel",
    }
    result = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if not match:
            errors.append("tcpdump-missing-{}".format(key))
            result[key] = None
        else:
            result[key] = int(match.group(1))
    if result["captured"] is not None and result["received"] is not None:
        result["receivedMinusCaptured"] = result["received"] - result["captured"]
    else:
        result["receivedMinusCaptured"] = None
    return result


def event_rows(rows, event):
    return [row for row in rows if row.get("event") == event]


def resource_leq(left, right):
    return all(left[key] <= right[key] for key in REQUESTED)


def validate_trial(directory, expected):
    trial_id = expected["trialId"]
    errors = []
    suffixes = (
        ".meta.json", ".client.jsonl", ".server.jsonl", ".ledger.jsonl",
        ".resource-events.jsonl", ".sqlite", ".sqlite-snapshot.json", ".pcap",
        ".tcpdump.log", ".tc-stats.txt", ".iptables-stats.txt", ".conntrack.txt",
    )
    paths = {suffix: directory / (trial_id + suffix) for suffix in suffixes}
    for suffix, path in paths.items():
        if not path.is_file():
            errors.append("missing:{}{}".format(trial_id, suffix))
    if errors:
        return {"trialId": trial_id, "valid": False, "errors": errors, "gates": {}}

    meta = read_json(paths[".meta.json"], errors, "meta")
    client = read_jsonl(paths[".client.jsonl"], errors, "client")
    server = read_jsonl(paths[".server.jsonl"], errors, "server")
    ledger = read_jsonl(paths[".ledger.jsonl"], errors, "ledger")
    resource_events = read_jsonl(paths[".resource-events.jsonl"], errors, "resource-events")
    snapshot = read_json(paths[".sqlite-snapshot.json"], errors, "snapshot")
    wire = parse_wire(paths[".pcap"], errors)
    capture = parse_tcpdump(paths[".tcpdump.log"], errors)
    gates = {}

    meta_fields = ("trialId", "scenario", "replicate", "clientPort", "serverPort", "expectedPcapPacketCount", "expectedOutcome", "expectedReason")
    gates["plan"] = bool(meta) and all(meta.get(field) == expected[field] for field in meta_fields)
    if not gates["plan"]:
        errors.append("plan-mismatch")

    terminals = event_rows(client, "CLIENT_TERMINAL")
    server_terminals = event_rows(server, "SERVER_TERMINAL_DECISION")
    exact_messages = len(event_rows(client, "CLIENT_INTENT_SENT")) == 2
    if expected["expectedOutcome"] == "RESOURCE_COMMITTED":
        exact_messages = exact_messages and len(event_rows(client, "CLIENT_COMMIT_SENT")) == 2
    else:
        exact_messages = exact_messages and len(event_rows(client, "CLIENT_COMMIT_SENT")) == 0
    gates["exactEventSequence"] = exact_messages and len(terminals) == 1 and len(server_terminals) == 1 and not event_rows(client, "CLIENT_ERROR") and not event_rows(server, "SERVER_ERROR")
    if not gates["exactEventSequence"]:
        errors.append("event-sequence")

    terminal = terminals[0] if len(terminals) == 1 else {}
    server_terminal = server_terminals[0] if len(server_terminals) == 1 else {}
    gates["semanticOracle"] = (
        terminal.get("terminalState") == expected["expectedOutcome"]
        and terminal.get("reason") == expected["expectedReason"]
        and terminal.get("evaluatedResourceEpoch") == expected["evaluatedResourceEpoch"]
        and terminal.get("currentResourceEpoch") == expected["currentResourceEpoch"]
    )
    if not gates["semanticOracle"]:
        errors.append("semantic-oracle")

    gates["terminalAgreement"] = (
        terminal.get("terminalState") == server_terminal.get("terminalState")
        and terminal.get("reason") == server_terminal.get("reason")
        and terminal.get("decisionDigest") == server_terminal.get("decisionDigest")
        and isinstance(terminal.get("decisionDigest"), str)
        and len(terminal.get("decisionDigest", "")) == 64
    )
    if not gates["terminalAgreement"]:
        errors.append("terminal-agreement")

    gates["deadlineTermination"] = (
        isinstance(terminal.get("terminalAtNs"), int)
        and isinstance(terminal.get("decisionDeadlineNs"), int)
        and terminal["terminalAtNs"] <= terminal["decisionDeadlineNs"]
    )
    if not gates["deadlineTermination"]:
        errors.append("deadline-termination")

    intent_replay = event_rows(client, "CLIENT_INTENT_REPLAY_CHECK")
    commit_replay = event_rows(client, "CLIENT_COMMIT_REPLAY_CHECK")
    snapshot_ok = isinstance(snapshot, dict)
    committed = expected["expectedOutcome"] == "RESOURCE_COMMITTED"
    gates["idempotentSideEffects"] = (
        len(intent_replay) == 1 and intent_replay[0].get("equal") is True
        and (not committed or (len(commit_replay) == 1 and commit_replay[0].get("equal") is True))
        and snapshot_ok and snapshot.get("intentEffectCount") == 1
        and snapshot.get("commitEffectCount") == (1 if committed else 0)
    )
    if not gates["idempotentSideEffects"]:
        errors.append("idempotent-side-effects")

    if snapshot_ok:
        total = {
            key: snapshot.get("committed", {}).get(key, 10 ** 18) + snapshot.get("tentative", {}).get(key, 10 ** 18)
            for key in REQUESTED
        }
        gates["noOversell"] = resource_leq(total, snapshot.get("protectedCapacity", {}))
        gates["noOrphanReservation"] = snapshot.get("tentative") == ZERO
        if committed:
            gates["resourceFeasibility"] = snapshot.get("committed") == REQUESTED and snapshot.get("state") == "CONFIRMED"
        else:
            gates["resourceFeasibility"] = snapshot.get("committed") == ZERO and snapshot.get("state") == "REJECTED" and snapshot.get("reservationId") is None
        gates["decisionDigestAgreement"] = snapshot.get("decisionDigest") == terminal.get("decisionDigest")
    else:
        gates["noOversell"] = gates["noOrphanReservation"] = gates["resourceFeasibility"] = gates["decisionDigestAgreement"] = False
    for gate in ("noOversell", "noOrphanReservation", "resourceFeasibility", "decisionDigestAgreement"):
        if not gates[gate]:
            errors.append(gate.replace("Oversell", "-oversell").replace("OrphanReservation", "-orphan-reservation").replace("Feasibility", "-feasibility").replace("DigestAgreement", "-digest-agreement").lower())

    epoch_events = event_rows(resource_events, "RESOURCE_EPOCH_UPDATED")
    gates["resourceEpochTransition"] = len(epoch_events) == (1 if expected["scenario"].startswith("EPOCH_") else 0)
    if not gates["resourceEpochTransition"]:
        errors.append("resource-epoch-transition")

    message_counts = Counter(row.get("messageType") for row in wire if row.get("trialId") == trial_id)
    if committed:
        expected_shape = Counter({"INTENT_REQUEST": 4, "RESOURCE_OFFER": 4, "COMMIT_REQUEST": 4, "TERMINAL_RECEIPT": 4})
    else:
        expected_shape = Counter({"INTENT_REQUEST": 4, "RESOURCE_REJECT": 4})
    gates["capture"] = (
        len(wire) == expected["expectedPcapPacketCount"]
        and message_counts == expected_shape
        and capture.get("captured") == expected["expectedPcapPacketCount"]
        and capture.get("received") is not None and capture["received"] >= capture["captured"]
        and capture.get("dropped") == 0
    )
    if not gates["capture"]:
        errors.append("capture-or-wire-shape")

    return {
        "trialId": trial_id,
        "scenario": expected["scenario"],
        "valid": not errors and all(gates.values()),
        "errors": errors,
        "gates": gates,
        "terminalState": terminal.get("terminalState"),
        "decisionDigest": terminal.get("decisionDigest"),
        "terminalLatencyNs": terminal.get("terminalAtNs", 0) - (event_rows(client, "CLIENT_START")[0].get("startNs", 0) if event_rows(client, "CLIENT_START") else 0),
        "pcapRecords": len(wire),
        "tcpdump": capture,
        "ledgerEvents": [row.get("event") for row in ledger],
    }


def validate_plan(directory, expected_rows, errors):
    path = directory / "matrix-plan.tsv"
    if not path.is_file():
        errors.append("missing:matrix-plan.tsv")
        return False
    with path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    if len(rows) != len(expected_rows):
        errors.append("matrix-plan-count")
        return False
    fields = ("trialId", "scenario", "replicate", "clientPort", "expectedPcapPacketCount", "expectedOutcome", "expectedReason")
    for actual, expected in zip(rows, expected_rows):
        for field in fields:
            if str(actual.get(field)) != str(expected[field]):
                errors.append("matrix-plan:{}:{}".format(expected["trialId"], field))
    return not errors


def validate_matrix(directory):
    expected_rows = expected_trials()
    errors = []
    plan_valid = validate_plan(directory, expected_rows, errors)
    observed_meta = sorted(directory.glob("*.meta.json"))
    records = [validate_trial(directory, expected) for expected in expected_rows]
    for record in records:
        if not record["valid"]:
            errors.append("trial:{}:{}".format(record["trialId"], ",".join(record["errors"])))
    gate_names = (
        "exactEventSequence", "semanticOracle", "resourceFeasibility", "noOversell",
        "terminalAgreement", "decisionDigestAgreement", "idempotentSideEffects",
        "noOrphanReservation", "deadlineTermination", "resourceEpochTransition", "capture",
    )
    gates = {"preregisteredPlan": 1 if plan_valid else 0}
    for name in gate_names:
        gates[name] = sum(1 for record in records if record.get("gates", {}).get(name))
    gates["trialsValid"] = sum(1 for record in records if record["valid"])
    observed_pcap = sum(record.get("pcapRecords", 0) for record in records)
    expected_pcap = sum(row["expectedPcapPacketCount"] for row in expected_rows)
    gates["aggregatePcapRecords"] = 1 if observed_pcap == expected_pcap else 0
    if len(observed_meta) != len(expected_rows):
        errors.append("observed-trials:expected={}:actual={}".format(len(expected_rows), len(observed_meta)))
    if observed_pcap != expected_pcap:
        errors.append("aggregate-pcap:expected={}:actual={}".format(expected_pcap, observed_pcap))
    return {
        "study": "RDINP Day59 resource-aware semantics baseline",
        "expectedTrials": len(expected_rows),
        "observedTrials": len(observed_meta),
        "expectedAggregatePcapRecords": expected_pcap,
        "observedAggregatePcapRecords": observed_pcap,
        "gates": gates,
        "trialRecords": records,
        "errors": errors,
        "valid": not errors and gates["trialsValid"] == len(expected_rows) and gates["aggregatePcapRecords"] == 1,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = validate_matrix(args.directory.resolve())
    if args.output:
        if args.output.exists():
            print("refusing to overwrite validation", file=sys.stderr)
            return 6
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {key: result[key] for key in ("expectedTrials", "observedTrials", "expectedAggregatePcapRecords", "observedAggregatePcapRecords", "gates", "errors", "valid")}
    print(json.dumps(summary, sort_keys=True))
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
