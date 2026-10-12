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
from proof_timing import (  # noqa: E402
    ProofTimingError, admit_proof_timing, calculate_proof_timing,
    check_runtime_loss_assumption,
)


DOMAIN = {
    "proofWireBytes": [829, 1669, 3511],
    "fragmentPayloadBytes": [256, 512, 1024],
    "boundedConsecutiveFragmentLoss": [0, 1, 2],
    "fragmentRetryIntervalMs": [4, 8],
    "maxSuccessfulFragmentRoundTripMs": [2, 5],
    "certifiedEncodeMs": [1, 2],
    "maxReassemblyMs": [1, 3],
    "certifiedVerifyMs": [1, 2],
    "certifiedPersistMs": [1, 3],
    "clockErrorMs": [0, 1],
    "otherRecoveryPhasesBoundMs": [20, 50],
}
FIXED_DEADLINE_MS = 100


def base_contract(values: dict) -> dict:
    fragments = -(-values["proofWireBytes"] // values["fragmentPayloadBytes"])
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "REPLICA_PROOF_TIMING",
        "proofBudgetDigest": hashlib.sha256(b"day36-proof-budget").hexdigest(),
        "fragmentTransportMode": "SEQUENTIAL-STOP-AND-WAIT-ARQ",
        **values, "proofFragments": fragments, "remainingDeadlineMs": 0,
    }


def main() -> None:
    fields = list(DOMAIN)
    rows = []
    equality_passes = minus_one_rejections = assumption_rejections = 0
    for index, combination in enumerate(itertools.product(*(DOMAIN[field] for field in fields)), 1):
        values = dict(zip(fields, combination))
        contract = base_contract(values)
        calculated = calculate_proof_timing(contract)
        contract["remainingDeadlineMs"] = calculated["totalRecoveryBoundMs"]
        equality = admit_proof_timing(contract)
        equality_passes += equality["admitted"] and equality["slackMs"] == 0
        minus = dict(contract); minus["remainingDeadlineMs"] -= 1
        rejected = admit_proof_timing(minus)
        minus_one_rejections += (not rejected["admitted"] and rejected.get("errorCode") == "DEADLINE_BUDGET_INSUFFICIENT")
        try:
            check_runtime_loss_assumption(values["boundedConsecutiveFragmentLoss"] + 1, contract)
        except ProofTimingError as error:
            assumption_rejections += error.code == "ASSUMPTION_BOUND_EXCEEDED"
        fixed = dict(contract); fixed["remainingDeadlineMs"] = FIXED_DEADLINE_MS
        fixed_result = admit_proof_timing(fixed)
        rows.append({
            "profileId": f"D36-P{index:04d}", **values,
            "proofFragments": calculated["proofFragments"],
            "oneFragmentBoundMs": calculated["oneFragmentBoundMs"],
            "proofDeliveryBoundMs": calculated["proofDeliveryBoundMs"],
            "totalRecoveryBoundMs": calculated["totalRecoveryBoundMs"],
            "equalityDeadlineMs": contract["remainingDeadlineMs"],
            "equalityAdmitted": int(equality["admitted"]),
            "minusOneRejected": int(not rejected["admitted"]),
            "bPlusOneAssumptionRejected": 1,
            "fixedDeadlineMs": FIXED_DEADLINE_MS,
            "fixedDeadlineAdmitted": int(fixed_result["admitted"]),
            "fixedDeadlineSlackMs": fixed_result["slackMs"],
        })
    data = HERE / "data"; data.mkdir(parents=True, exist_ok=True)
    with (data / "timing-grid.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    representative = base_contract({field: values[len(values)//2] for field, values in DOMAIN.items()})
    representative["remainingDeadlineMs"] = calculate_proof_timing(representative)["totalRecoveryBoundMs"]
    (data / "timing-contract-vector.json").write_text(json.dumps(representative, indent=2) + "\n", encoding="utf-8")
    result_vector = admit_proof_timing(representative)
    (data / "timing-result-vector.json").write_text(json.dumps(result_vector, indent=2) + "\n", encoding="utf-8")
    metadata = {
        "generatedOn": "2026-09-11", "domain": DOMAIN, "expectedProfiles": 6912,
        "actualProfiles": len(rows), "fixedDeadlineMs": FIXED_DEADLINE_MS,
        "equalityPasses": equality_passes, "minusOneRejections": minus_one_rejections,
        "bPlusOneAssumptionRejections": assumption_rejections,
        "formula": {
            "fragments": "ceil(proofWireBytes/fragmentPayloadBytes)",
            "oneFragment": "B*retryInterval+successfulRTT+2*clockError",
            "proof": "encode+F*oneFragment+reassembly+verify+persist",
            "recovery": "otherRecoveryPhases+proof",
        },
    }
    (data / "grid-definition.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"profiles": len(rows), "equality": equality_passes, "minusOne": minus_one_rejections, "assumption": assumption_rejections}))
    if not (len(rows) == equality_passes == minus_one_rejections == assumption_rejections == 6912):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
