from __future__ import annotations

import json
import struct
from pathlib import Path


EXPECTED_SUFFIXES = (
    ".pcap",
    ".tc-stats.txt",
    ".iptables-stats.txt",
    ".client.jsonl",
    ".server.jsonl",
)


def _parse_jsonl(path: Path, errors: list[str]) -> list[dict]:
    records: list[dict] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}:{number}: invalid JSON: {exc.msg}")
            continue
        if not isinstance(value, dict):
            errors.append(f"{path.name}:{number}: JSON value is not an object")
            continue
        records.append(value)
    if not records:
        errors.append(f"{path.name}: no JSON records")
    return records


def _inspect_pcap(path: Path, trial_id: str, errors: list[str]) -> int:
    raw = path.read_bytes()
    if len(raw) < 24:
        errors.append(f"{path.name}: truncated global header")
        return 0
    magic = raw[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian = ">"
    else:
        errors.append(f"{path.name}: unsupported pcap magic {magic.hex()}")
        return 0

    offset = 24
    packets = 0
    while offset < len(raw):
        if len(raw) - offset < 16:
            errors.append(f"{path.name}: truncated packet header at offset {offset}")
            return packets
        _, _, included_length, original_length = struct.unpack_from(f"{endian}IIII", raw, offset)
        offset += 16
        if included_length > original_length or offset + included_length > len(raw):
            errors.append(f"{path.name}: invalid packet length at packet {packets + 1}")
            return packets
        offset += included_length
        packets += 1
    if packets < 2:
        errors.append(f"{path.name}: expected at least request and response packets; found {packets}")
    if trial_id.encode("utf-8") not in raw:
        errors.append(f"{path.name}: trial identifier not found in captured payload")
    return packets


def validate_kernel_evidence(kernel_dir: Path, trial_id: str = "DAY57-EMPTY-BASELINE") -> dict:
    expected = [f"{trial_id}{suffix}" for suffix in EXPECTED_SUFFIXES]
    present = [name for name in expected if (kernel_dir / name).is_file()]
    errors: list[str] = []
    for name in expected:
        if name not in present:
            errors.append(f"missing:{name}")

    checks: dict[str, object] = {
        "pcapPacketCount": 0,
        "tcHasBothNetemEgresses": False,
        "iptablesHasFaultChain": False,
        "clientEvents": [],
        "serverEvents": [],
        "crossLayerIdentityMatched": False,
    }
    if len(present) == len(expected):
        pcap = kernel_dir / f"{trial_id}.pcap"
        tc_text = (kernel_dir / f"{trial_id}.tc-stats.txt").read_text(encoding="utf-8", errors="replace")
        iptables_text = (kernel_dir / f"{trial_id}.iptables-stats.txt").read_text(encoding="utf-8", errors="replace")
        client = _parse_jsonl(kernel_dir / f"{trial_id}.client.jsonl", errors)
        server = _parse_jsonl(kernel_dir / f"{trial_id}.server.jsonl", errors)

        checks["pcapPacketCount"] = _inspect_pcap(pcap, trial_id, errors)
        checks["tcHasBothNetemEgresses"] = all(token in tc_text for token in ("qdisc netem", "dev d57-rc", "dev d57-rs"))
        checks["iptablesHasFaultChain"] = "Chain RDINP_FAULT" in iptables_text
        if not checks["tcHasBothNetemEgresses"]:
            errors.append("tc-stats: missing netem on d57-rc or d57-rs")
        if not checks["iptablesHasFaultChain"]:
            errors.append("iptables-stats: missing RDINP_FAULT chain")

        client_events = [item.get("event") for item in client]
        server_events = [item.get("event") for item in server]
        checks["clientEvents"] = client_events
        checks["serverEvents"] = server_events
        if client_events != ["CLIENT_SEND", "CLIENT_RESPONSE"]:
            errors.append(f"client-events: expected CLIENT_SEND,CLIENT_RESPONSE; found {client_events}")
        if server_events != ["SERVER_READY", "SERVER_ECHO"]:
            errors.append(f"server-events: expected SERVER_READY,SERVER_ECHO; found {server_events}")

        identity_records = [item for item in client + server if item.get("event") != "SERVER_READY"]
        identity_ok = bool(identity_records) and all(
            item.get("transmissionId") == trial_id and item.get("attempt") == 1
            for item in identity_records
        )
        checks["crossLayerIdentityMatched"] = identity_ok
        if not identity_ok:
            errors.append("identity: transmissionId/attempt mismatch across client and server")

    return {
        "trialId": trial_id,
        "expected": expected,
        "present": present,
        "checks": checks,
        "errors": errors,
        "valid": not errors,
    }


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    result = validate_kernel_evidence(base / "data" / "kernel-baseline")
    output = base / "data" / "evidence-validation.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
