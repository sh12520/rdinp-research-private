import argparse
import json
import re
import struct
from pathlib import Path


def expected_trials():
    rows = []
    index = 0
    for bounded_losses in (0, 1, 2):
        for direction in ("REQUEST", "RESPONSE"):
            for contract_case in ("IN_BOUND", "B_PLUS_ONE"):
                for replicate in (1, 2, 3):
                    trial_id = "D58-B{}-{}-{}-R{}".format(bounded_losses, direction, contract_case, replicate)
                    rows.append({
                        "trialId": trial_id,
                        "B": bounded_losses,
                        "direction": direction,
                        "contractCase": contract_case,
                        "replicate": replicate,
                        "clientPort": 47100 + index,
                        "dropCount": bounded_losses if contract_case == "IN_BOUND" else bounded_losses + 1,
                        "expectedOutcome": "RESPONSE_ACCEPTED" if contract_case == "IN_BOUND" else "ASSUMPTION_BOUND_EXCEEDED",
                    })
                    index += 1
    return rows


def parse_jsonl(path, errors):
    values = []
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return values
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except Exception as exc:
            errors.append("{}:{}:invalid-json:{}".format(path.name, number, exc))
            continue
        if not isinstance(value, dict):
            errors.append("{}:{}:not-object".format(path.name, number))
            continue
        values.append(value)
    if not values:
        errors.append("{}:no-records".format(path.name))
    return values


def inspect_pcap(path, trial_id, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return 0
    raw = path.read_bytes()
    if len(raw) < 24:
        errors.append("{}:truncated-global-header".format(path.name))
        return 0
    magic = raw[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian = ">"
    else:
        errors.append("{}:unsupported-pcap-magic".format(path.name))
        return 0
    offset = 24
    packets = 0
    while offset < len(raw):
        if len(raw) - offset < 16:
            errors.append("{}:truncated-packet-header".format(path.name))
            return packets
        _sec, _fraction, included_length, original_length = struct.unpack_from(endian + "IIII", raw, offset)
        offset += 16
        if included_length > original_length or offset + included_length > len(raw):
            errors.append("{}:invalid-packet-length".format(path.name))
            return packets
        offset += included_length
        packets += 1
    if packets < 1:
        errors.append("{}:no-packet-records".format(path.name))
    if trial_id.encode("utf-8") not in raw:
        errors.append("{}:trial-id-not-found".format(path.name))
    return packets


def parse_drop_counter(path, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return None
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split()
        if "DROP" not in fields:
            continue
        try:
            total += int(fields[0])
        except Exception:
            errors.append("{}:invalid-drop-counter:{}".format(path.name, line))
    return total


def parse_tcpdump(path, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return {"captured": None, "received": None, "dropped": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    result = {}
    for key, pattern in (
        ("captured", r"(\d+) packets captured"),
        ("received", r"(\d+) packets received by filter"),
        ("dropped", r"(\d+) packets dropped by kernel"),
    ):
        match = re.search(pattern, text)
        result[key] = int(match.group(1)) if match else None
        if match is None:
            errors.append("{}:missing-{}-counter".format(path.name, key))
    return result


def one(items, event, errors, label):
    matches = [item for item in items if item.get("event") == event]
    if len(matches) != 1:
        errors.append("{}:{}-count={}".format(label, event, len(matches)))
        return {}
    return matches[0]


def validate_trial(directory, expected):
    trial_id = expected["trialId"]
    errors = []
    prefix = directory / trial_id
    meta_path = Path(str(prefix) + ".meta.json")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        meta = {}
        errors.append("{}:invalid-or-missing:{}".format(meta_path.name, exc))
    for key in ("trialId", "B", "direction", "contractCase", "replicate", "clientPort", "dropCount", "expectedOutcome"):
        if meta.get(key) != expected.get(key):
            errors.append("meta:{}:expected={}:actual={}".format(key, expected.get(key), meta.get(key)))

    client = parse_jsonl(Path(str(prefix) + ".client.jsonl"), errors)
    server = parse_jsonl(Path(str(prefix) + ".server.jsonl"), errors)
    schedule = one(client, "CLIENT_SCHEDULE", errors, trial_id)
    terminal = one(client, "CLIENT_TERMINAL", errors, trial_id)
    sends = [item for item in client if item.get("event") == "CLIENT_SEND"]
    responses = [item for item in client if item.get("event") == "CLIENT_MATCHING_RESPONSE"]
    echoes = [item for item in server if item.get("event") == "SERVER_ECHO"]
    one(server, "SERVER_READY", errors, trial_id)
    one(server, "SERVER_STOPPED", errors, trial_id)

    expected_attempts = expected["B"] + 1
    timing_expected = {
        "boundedLosses": expected["B"],
        "maxAttempts": expected_attempts,
        "retryMs": 50,
        "successMs": 30,
        "jSendMs": 20,
        "jRecvMs": 20,
        "jGuardMs": 20,
    }
    for key, value in timing_expected.items():
        if schedule.get(key) != value:
            errors.append("schedule:{}:expected={}:actual={}".format(key, value, schedule.get(key)))
    start_ns = schedule.get("startNs")
    planned_send_ns = schedule.get("plannedSendNs")
    response_guard = schedule.get("responseGuardNs")
    terminal_deadline = schedule.get("terminalDeadlineNs")
    if isinstance(start_ns, int):
        expected_planned = [start_ns + index * 50000000 for index in range(expected_attempts)]
        if planned_send_ns != expected_planned:
            errors.append("schedule:plannedSendNs:expected={}:actual={}".format(expected_planned, planned_send_ns))
        expected_guard = start_ns + expected["B"] * 50000000 + 20000000 + 30000000 + 20000000
        if response_guard != expected_guard:
            errors.append("schedule:responseGuardNs:expected={}:actual={}".format(expected_guard, response_guard))
        if terminal_deadline != expected_guard + 20000000:
            errors.append("schedule:terminalDeadlineNs:expected={}:actual={}".format(expected_guard + 20000000, terminal_deadline))
    else:
        errors.append("schedule:startNs:not-integer")
    if len(sends) != expected_attempts or terminal.get("attemptsSent") != expected_attempts:
        errors.append("attempt-count:expected={}:sends={}:terminal={}".format(expected_attempts, len(sends), terminal.get("attemptsSent")))
    if [item.get("attempt") for item in sends] != list(range(1, expected_attempts + 1)):
        errors.append("attempt-sequence:{}".format([item.get("attempt") for item in sends]))
    if terminal.get("outcome") != expected["expectedOutcome"]:
        errors.append("outcome:expected={}:actual={}".format(expected["expectedOutcome"], terminal.get("outcome")))
    if expected["contractCase"] == "IN_BOUND":
        if terminal.get("acceptedResponseAttempt") != expected_attempts or len(responses) != 1:
            errors.append("in-bound-response:attempt={}:count={}".format(terminal.get("acceptedResponseAttempt"), len(responses)))
    else:
        if terminal.get("acceptedResponseAttempt") is not None or responses:
            errors.append("breach-unexpected-response")

    expected_echoes = expected_attempts if expected["direction"] == "RESPONSE" else (1 if expected["contractCase"] == "IN_BOUND" else 0)
    if len(echoes) != expected_echoes:
        errors.append("server-echo-count:expected={}:actual={}".format(expected_echoes, len(echoes)))

    for item in sends + responses + echoes:
        if item.get("transmissionId") != trial_id:
            errors.append("cross-layer-id-mismatch:{}".format(item.get("event")))
    terminal_at = terminal.get("atNs")
    if isinstance(terminal_at, int):
        for index, item in enumerate(sends):
            if item.get("atNs", terminal_at + 1) > terminal_at:
                errors.append("send-after-terminal")
            if isinstance(response_guard, int) and item.get("atNs", response_guard + 1) > response_guard:
                errors.append("send-after-response-guard")
            if isinstance(planned_send_ns, list) and index < len(planned_send_ns):
                if item.get("plannedAtNs") != planned_send_ns[index]:
                    errors.append("send-planned-time-mismatch:attempt={}".format(index + 1))
                if isinstance(item.get("atNs"), int) and item.get("sendJitterNs") != max(0, item["atNs"] - planned_send_ns[index]):
                    errors.append("send-jitter-mismatch:attempt={}".format(index + 1))
        if isinstance(terminal_deadline, int) and terminal_at > terminal_deadline:
            errors.append("terminal-after-deadline")
    else:
        errors.append("terminal:atNs:not-integer")
    for item in responses:
        if isinstance(response_guard, int) and item.get("atNs", response_guard + 1) > response_guard:
            errors.append("accepted-response-after-guard")
    if terminal.get("responseGuardNs") != response_guard or terminal.get("terminalDeadlineNs") != terminal_deadline:
        errors.append("terminal-schedule-mismatch")
    if terminal.get("maxSendJitterNs", 20000001) > 20000000:
        errors.append("JSend-exceeded:{}".format(terminal.get("maxSendJitterNs")))
    guard_jitter = terminal.get("guardDispatchJitterNs")
    if guard_jitter is not None and guard_jitter > 20000000:
        errors.append("JGuard-exceeded:{}".format(guard_jitter))

    pcap_packets = inspect_pcap(Path(str(prefix) + ".pcap"), trial_id, errors)
    tcpdump = parse_tcpdump(Path(str(prefix) + ".tcpdump.log"), errors)
    if tcpdump["captured"] is not None and tcpdump["captured"] != pcap_packets:
        errors.append("pcap-counter-mismatch:{}!={}".format(pcap_packets, tcpdump["captured"]))
    if tcpdump["received"] is not None and tcpdump["captured"] is not None and tcpdump["received"] < tcpdump["captured"]:
        errors.append("tcpdump-received-less-than-captured")
    if tcpdump["dropped"] not in (0, None):
        errors.append("tcpdump-kernel-drops:{}".format(tcpdump["dropped"]))

    drop_counter = parse_drop_counter(Path(str(prefix) + ".iptables-stats.txt"), errors)
    if drop_counter is not None and drop_counter != expected["dropCount"]:
        errors.append("fault-counter:expected={}:actual={}".format(expected["dropCount"], drop_counter))
    tc_path = Path(str(prefix) + ".tc-stats.txt")
    if not tc_path.is_file():
        errors.append("missing:{}".format(tc_path.name))
        tc_ok = False
    else:
        tc_text = tc_path.read_text(encoding="utf-8", errors="replace")
        tc_ok = all(token in tc_text for token in ("qdisc netem", "dev d58-rc", "dev d58-rs"))
        if not tc_ok:
            errors.append("tc-missing-both-netem-egresses")
    conntrack_path = Path(str(prefix) + ".conntrack.txt")
    if not conntrack_path.is_file():
        errors.append("missing:{}".format(conntrack_path.name))

    return {
        "trialId": trial_id,
        "B": expected["B"],
        "direction": expected["direction"],
        "contractCase": expected["contractCase"],
        "replicate": expected["replicate"],
        "expectedOutcome": expected["expectedOutcome"],
        "observedOutcome": terminal.get("outcome"),
        "attemptsSent": terminal.get("attemptsSent"),
        "acceptedResponseAttempt": terminal.get("acceptedResponseAttempt"),
        "serverEchoes": len(echoes),
        "dropCounter": drop_counter,
        "pcapPacketCount": pcap_packets,
        "tcpdump": tcpdump,
        "tcHasBothNetemEgresses": tc_ok,
        "maxSendJitterNs": terminal.get("maxSendJitterNs"),
        "guardDispatchJitterNs": terminal.get("guardDispatchJitterNs"),
        "errors": errors,
        "valid": not errors,
    }


def validate_matrix(directory):
    expected = expected_trials()
    results = [validate_trial(directory, item) for item in expected]
    expected_plan = ["trialId\tB\tdirection\tcontractCase\treplicate\tclientPort"]
    expected_plan.extend("{trialId}\t{B}\t{direction}\t{contractCase}\t{replicate}\t{clientPort}".format(**item) for item in expected)
    plan_path = directory / "matrix-plan.tsv"
    if plan_path.is_file():
        observed_plan = plan_path.read_text(encoding="utf-8", errors="replace").splitlines()
        plan_valid = observed_plan == expected_plan
        plan_errors = [] if plan_valid else ["matrix-plan.tsv does not exactly match preregistered order"]
    else:
        plan_valid = False
        plan_errors = ["missing:matrix-plan.tsv"]
    gates = {
        "trialsValid": sum(item["valid"] for item in results),
        "semanticOracle": sum(item["observedOutcome"] == item["expectedOutcome"] for item in results),
        "exactAttemptCount": sum(item["attemptsSent"] == item["B"] + 1 for item in results),
        "exactFaultActivation": sum(item["dropCounter"] == (item["B"] if item["contractCase"] == "IN_BOUND" else item["B"] + 1) for item in results),
        "crossLayerAndCapture": sum(item["pcapPacketCount"] > 0 and item["tcpdump"]["dropped"] == 0 for item in results),
        "localTimingDiagnostics": sum(not any(error.startswith(("JSend", "JGuard")) for error in item["errors"]) for item in results),
        "preregisteredMatrixPlan": 1 if plan_valid else 0,
    }
    return {
        "study": "RDINP Day58 kernel B/B+1 matrix",
        "expectedTrials": len(expected),
        "observedTrials": sum((directory / (item["trialId"] + ".meta.json")).is_file() for item in expected),
        "gates": gates,
        "valid": plan_valid and all(item["valid"] for item in results),
        "errors": ([{"trialId": "MATRIX_PLAN", "errors": plan_errors}] if plan_errors else []) + [{"trialId": item["trialId"], "errors": item["errors"]} for item in results if item["errors"]],
        "trials": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", default="data/kernel-matrix")
    parser.add_argument("--output", default="data/matrix-validation.json")
    args = parser.parse_args()
    result = validate_matrix(Path(args.directory))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"expectedTrials": result["expectedTrials"], "gates": result["gates"], "errors": result["errors"], "valid": result["valid"]}, sort_keys=True))
    if not result["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
