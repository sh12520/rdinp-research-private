import argparse
import json
import re
import struct
from pathlib import Path


def expected_trials():
    rows = []
    index = 0
    for count in (0, 1, 2, 3):
        for direction in ("REQUEST", "RESPONSE"):
            for replicate in (1, 2, 3):
                rows.append({
                    "trialId": "V3CAL2-N{}-{}-R{}".format(count, direction, replicate),
                    "N": count,
                    "direction": direction,
                    "replicate": replicate,
                    "clientPort": 49200 + index,
                    "serverPort": 49010,
                    "attempts": 4,
                })
                index += 1
    return rows


def jsonl(path, errors):
    rows = []
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return rows
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except Exception as exc:
            errors.append("{}:{}:invalid-json:{}".format(path.name, number, exc))
            continue
        if isinstance(value, dict):
            rows.append(value)
        else:
            errors.append("{}:{}:not-object".format(path.name, number))
    return rows


def one(rows, event, errors):
    matches = [row for row in rows if row.get("event") == event]
    if len(matches) != 1:
        errors.append("{}-count={}".format(event, len(matches)))
        return {}
    return matches[0]


def pcap_packets(path, trial_id, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return 0
    raw = path.read_bytes()
    if len(raw) < 24:
        errors.append("pcap-truncated")
        return 0
    if raw[:4] in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian = "<"
    elif raw[:4] in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian = ">"
    else:
        errors.append("pcap-magic")
        return 0
    offset = 24
    count = 0
    while offset < len(raw):
        if len(raw) - offset < 16:
            errors.append("pcap-packet-header")
            break
        _sec, _fraction, included, original = struct.unpack_from(endian + "IIII", raw, offset)
        offset += 16
        if included > original or offset + included > len(raw):
            errors.append("pcap-packet-length")
            break
        offset += included
        count += 1
    if count < 1:
        errors.append("pcap-empty")
    if trial_id.encode("utf-8") not in raw:
        errors.append("pcap-trial-id-missing")
    return count


def tcpdump_counts(path, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return {"captured": None, "received": None, "dropped": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    result = {}
    for key, pattern in (
        ("captured", r"(\d+) packets? captured"),
        ("received", r"(\d+) packets? received by filter"),
        ("dropped", r"(\d+) packets? dropped by kernel"),
    ):
        match = re.search(pattern, text)
        result[key] = int(match.group(1)) if match else None
        if match is None:
            errors.append("tcpdump-missing-{}".format(key))
    return result


def drop_counter(path, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return None
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split()
        if "DROP" in fields:
            try:
                total += int(fields[0])
            except Exception:
                errors.append("invalid-drop-counter")
    return total


def validate_trial(directory, expected):
    trial_id = expected["trialId"]
    prefix = directory / trial_id
    errors = []
    meta_path = Path(str(prefix) + ".meta.json")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        meta = {}
        errors.append("meta:{}".format(exc))
    for key, value in expected.items():
        if meta.get(key) != value:
            errors.append("meta:{}:expected={}:actual={}".format(key, value, meta.get(key)))

    client = jsonl(Path(str(prefix) + ".client.jsonl"), errors)
    server = jsonl(Path(str(prefix) + ".server.jsonl"), errors)
    one(client, "CLIENT_DONE", errors)
    one(server, "SERVER_READY", errors)
    one(server, "SERVER_STOPPED", errors)
    sends = [row for row in client if row.get("event") == "CLIENT_SEND"]
    responses = [row for row in client if row.get("event") == "CLIENT_RESPONSE"]
    echoes = [row for row in server if row.get("event") == "SERVER_ECHO"]
    send_attempts = [row.get("attempt") for row in sends]
    response_attempts = [row.get("attempt") for row in responses]
    echo_attempts = [row.get("attempt") for row in echoes]
    expected_survivors = list(range(expected["N"] + 1, 5))
    expected_echoes = expected_survivors if expected["direction"] == "REQUEST" else [1, 2, 3, 4]
    if send_attempts != [1, 2, 3, 4]:
        errors.append("send-sequence:{}".format(send_attempts))
    if response_attempts != expected_survivors:
        errors.append("response-sequence:expected={}:actual={}".format(expected_survivors, response_attempts))
    if echo_attempts != expected_echoes:
        errors.append("echo-sequence:expected={}:actual={}".format(expected_echoes, echo_attempts))
    for row in sends + responses + echoes:
        if row.get("trialId") != trial_id:
            errors.append("cross-layer-id-mismatch")

    drops = drop_counter(Path(str(prefix) + ".iptables-stats.txt"), errors)
    if drops is not None and drops != expected["N"]:
        errors.append("drop-counter:expected={}:actual={}".format(expected["N"], drops))
    packets = pcap_packets(Path(str(prefix) + ".pcap"), trial_id, errors)
    capture = tcpdump_counts(Path(str(prefix) + ".tcpdump.log"), errors)
    if capture["captured"] is not None and capture["captured"] != packets:
        errors.append("capture-pcap-mismatch:{}!={}".format(capture["captured"], packets))
    if capture["dropped"] not in (0, None):
        errors.append("capture-kernel-drops:{}".format(capture["dropped"]))
    tc_path = Path(str(prefix) + ".tc-stats.txt")
    if not tc_path.is_file():
        errors.append("missing:{}".format(tc_path.name))
    else:
        tc_text = tc_path.read_text(encoding="utf-8", errors="replace")
        if not all(token in tc_text for token in ("qdisc netem", "dev d32-rc", "dev d32-rs")):
            errors.append("tc-missing-netem")
    conntrack_path = Path(str(prefix) + ".conntrack.txt")
    if not conntrack_path.is_file():
        errors.append("missing:{}".format(conntrack_path.name))
    return {
        "trialId": trial_id,
        "N": expected["N"],
        "direction": expected["direction"],
        "replicate": expected["replicate"],
        "sendAttempts": send_attempts,
        "responseAttempts": response_attempts,
        "serverEchoAttempts": echo_attempts,
        "dropCounter": drops,
        "pcapPacketCount": packets,
        "tcpdump": capture,
        "errors": errors,
        "valid": not errors,
    }


def validate(directory):
    expected = expected_trials()
    expected_plan = ["trialId\tN\tdirection\treplicate\tclientPort"]
    expected_plan.extend("{trialId}\t{N}\t{direction}\t{replicate}\t{clientPort}".format(**row) for row in expected)
    plan = directory / "calibration-plan.tsv"
    plan_valid = plan.is_file() and plan.read_text(encoding="utf-8", errors="replace").splitlines() == expected_plan
    trials = [validate_trial(directory, row) for row in expected]
    gates = {
        "plan": 1 if plan_valid else 0,
        "trialsValid": sum(row["valid"] for row in trials),
        "exactDropCount": sum(row["dropCounter"] == row["N"] for row in trials),
        "exactServerSequence": sum(row["serverEchoAttempts"] == (list(range(row["N"] + 1, 5)) if row["direction"] == "REQUEST" else [1, 2, 3, 4]) for row in trials),
        "exactClientSequence": sum(row["responseAttempts"] == list(range(row["N"] + 1, 5)) for row in trials),
        "capture": sum(row["pcapPacketCount"] > 0 and row["tcpdump"]["dropped"] == 0 for row in trials),
    }
    errors = ([] if plan_valid else [{"trialId": "PLAN", "errors": ["invalid-or-missing-calibration-plan"]}])
    errors.extend({"trialId": row["trialId"], "errors": row["errors"]} for row in trials if row["errors"])
    return {"study": "RDINP v3 initial-burst injector calibration v2", "expectedTrials": 24, "observedTrials": sum((directory / (row["trialId"] + ".meta.json")).is_file() for row in expected), "gates": gates, "errors": errors, "valid": plan_valid and all(row["valid"] for row in trials), "trials": trials}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", default="data/kernel-calibration")
    parser.add_argument("--output", default="data/calibration-validation.json")
    args = parser.parse_args()
    result = validate(Path(args.directory))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"expectedTrials": 24, "observedTrials": result["observedTrials"], "gates": result["gates"], "errors": result["errors"], "valid": result["valid"]}, sort_keys=True))
    if not result["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
