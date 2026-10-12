from __future__ import annotations

import csv
import itertools
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent; ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from multi_mechanism_network import calculate_execution_bound, simulate_mechanism_execution  # noqa: E402
from transport_mechanisms import MODES  # noqa: E402


DOMAIN = {
    "proofWireBytes": [829, 1669, 3511], "fragmentPayloadBytes": [256, 512, 1024],
    "maxProofBlockErasures": [1, 2], "retryIntervalMs": [16, 32],
    "successfulBaseRoundTripMs": [2, 5], "clockErrorMs": [0, 1],
    "linkRateBytesPerMs": [128, 256], "controlAckLossBound": [0, 1, 2],
}
COMMON = ["clean", "erasures_front", "erasures_spread", "feedback_loss_max", "e_plus_one"]


def make_profile(values: dict, mode: str) -> dict:
    profile = {"protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "PROOF_TRANSPORT_EXECUTION_PROFILE", "selectedMode": mode, **values, "fecEncodeMsPerParity": 1, "fecDecodeMsPerErasure": 2, "controlRetryIntervalMs": 4, "deadlineMs": 10000}
    profile["deadlineMs"] = calculate_execution_bound(profile)["correctedExecutionBoundMs"]
    return profile


def main() -> None:
    fields = list(DOMAIN); rows = []; representative = None
    for profile_index, combination in enumerate(itertools.product(*(DOMAIN[f] for f in fields)), 1):
        values = dict(zip(fields, combination)); profile_id = f"D39-P{profile_index:04d}"
        for mode in MODES:
            profile = make_profile(values, mode)
            patterns = COMMON + (["fec_decode_failure"] if mode in {"BLOCK_FEC", "HYBRID_FEC_ARQ"} else [])
            for pattern in patterns:
                trace = simulate_mechanism_execution(profile, pattern)
                rows.append({"profileId": profile_id, **values, "mode": mode, **{k: v for k, v in trace.items() if k not in {"protocol", "version", "messageType", "selectedMode"}}})
                if representative is None and mode == "BLOCK_FEC" and pattern == "feedback_loss_max" and values == {"proofWireBytes": 3511, "fragmentPayloadBytes": 512, "maxProofBlockErasures": 2, "retryIntervalMs": 32, "successfulBaseRoundTripMs": 5, "clockErrorMs": 1, "linkRateBytesPerMs": 128, "controlAckLossBound": 2}:
                    representative = {"profile": profile, "trace": trace}
    data = HERE / "data"; data.mkdir(parents=True, exist_ok=True)
    with (data / "execution-grid.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    (data / "representative-profile.json").write_text(json.dumps(representative["profile"], indent=2) + "\n", encoding="utf-8")
    (data / "representative-trace.json").write_text(json.dumps(representative["trace"], indent=2) + "\n", encoding="utf-8")
    definition = {"study": "RDINP Day39 multi-mechanism event execution", "generatedOn": "2026-09-11", "domain": DOMAIN, "baseProfiles": 864, "modes": list(MODES), "commonPatterns": COMMON, "fecOnlyPattern": "fec_decode_failure", "executions": 19008, "correctedBound": "Day38 base mechanism bound + controlAckLossBound * controlRetryIntervalMs"}
    (data / "study-definition.json").write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
    inbound = [r for r in rows if r["inContract"]]; breach = [r for r in rows if r["pattern"] == "e_plus_one"]; decode = [r for r in rows if r["pattern"] == "fec_decode_failure"]
    gates = {"executions": len(rows), "inboundLearnedByCorrectedBound": sum(r["status"] == "LEARNED" and r["terminalAtMs"] <= r["correctedExecutionBoundMs"] for r in inbound), "inbound": len(inbound), "ePlusOneFailClosed": sum(r["status"] != "LEARNED" and r["terminalAtMs"] <= r["deadlineMs"] and r["learnWrites"] == 0 for r in breach), "ePlusOne": len(breach), "decodeFailClosed": sum(r["status"] == "FEC_DECODE_FAILED" and r["learnWrites"] == 0 for r in decode), "decode": len(decode)}
    print(json.dumps(gates))
    if gates != {"executions": 19008, "inboundLearnedByCorrectedBound": 13824, "inbound": 13824, "ePlusOneFailClosed": 3456, "ePlusOne": 3456, "decodeFailClosed": 1728, "decode": 1728}: raise SystemExit(1)


if __name__ == "__main__": main()
