from __future__ import annotations

import csv
import hashlib
import itertools
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from fragment_network import SUPPORTED_PATTERNS, simulate_fragment_transport  # noqa: E402
from proof_timing import calculate_proof_timing  # noqa: E402


DOMAIN = {
    "proofWireBytes": [829, 1669, 3511],
    "fragmentPayloadBytes": [256, 512, 1024],
    "boundedConsecutiveFragmentLoss": [0, 1, 2],
    "fragmentRetryIntervalMs": [4, 8],
    "maxSuccessfulFragmentRoundTripMs": [2, 5],
    "clockErrorMs": [0, 1],
}
PATTERNS = [
    "clean", "data_loss_max", "ack_loss_max", "mixed_loss_max",
    "late_duplicate", "jitter_success", "breach_bplus1",
]


def make_contract(profile_id: str, values: dict) -> dict:
    fragments = -(-values["proofWireBytes"] // values["fragmentPayloadBytes"])
    contract = {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICA_PROOF_TIMING",
        "proofBudgetDigest": hashlib.sha256(profile_id.encode("ascii")).hexdigest(),
        "fragmentTransportMode": "SEQUENTIAL-STOP-AND-WAIT-ARQ",
        **values, "proofFragments": fragments,
        "certifiedEncodeMs": 1, "maxReassemblyMs": 1,
        "certifiedVerifyMs": 1, "certifiedPersistMs": 1,
        "otherRecoveryPhasesBoundMs": 20, "remainingDeadlineMs": 0,
    }
    contract["remainingDeadlineMs"] = calculate_proof_timing(contract)["totalRecoveryBoundMs"]
    return contract


def main() -> None:
    if set(PATTERNS) != SUPPORTED_PATTERNS:
        raise SystemExit("pattern set diverges from reference implementation")
    rows: list[dict] = []
    representative = None
    fields = list(DOMAIN)
    for profile_index, combination in enumerate(itertools.product(*(DOMAIN[field] for field in fields)), 1):
        values = dict(zip(fields, combination))
        profile_id = f"D37-P{profile_index:03d}"
        contract = make_contract(profile_id, values)
        for pattern in PATTERNS:
            trace = simulate_fragment_transport(contract, pattern)
            if representative is None and pattern == "ack_loss_max" and values["boundedConsecutiveFragmentLoss"] == 1:
                representative = {"contract": contract, "trace": trace}
            rows.append({
                "profileId": profile_id, **values, "pattern": pattern,
                **{key: value for key, value in trace.items() if key not in {"protocol", "version", "messageType", "pattern"}},
                "boundUtilization": trace["terminalAtMs"] / trace["totalRecoveryBoundMs"],
            })
    data = HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    with (data / "trajectory-results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader(); writer.writerows(rows)
    (data / "representative-contract.json").write_text(json.dumps(representative["contract"], indent=2) + "\n", encoding="utf-8")
    (data / "representative-trace.json").write_text(json.dumps(representative["trace"], indent=2) + "\n", encoding="utf-8")
    definition = {
        "study": "RDINP Day37 discrete-event fragment network",
        "generatedOn": "2026-09-11", "domain": DOMAIN, "patterns": PATTERNS,
        "baseProfiles": 216, "executions": 1512, "inContractExecutions": 1296,
        "outOfContractExecutions": 216,
        "eventSemantics": "completion wins over deadline guard at equal timestamp",
    }
    (data / "study-definition.json").write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
    inbound = [row for row in rows if row["inContract"]]
    outbound = [row for row in rows if not row["inContract"]]
    gates = {
        "executions": len(rows),
        "inboundLearnedByBound": sum(row["status"] == "LEARNED" and row["terminalAtMs"] <= row["totalRecoveryBoundMs"] for row in inbound),
        "outboundFailClosedByDeadline": sum(row["status"] != "LEARNED" and row["terminalAtMs"] <= row["deadlineMs"] and row["learnWrites"] == 0 for row in outbound),
    }
    print(json.dumps(gates))
    if gates != {"executions": 1512, "inboundLearnedByBound": 1296, "outboundFailClosedByDeadline": 216}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
