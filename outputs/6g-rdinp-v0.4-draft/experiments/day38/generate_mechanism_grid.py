from __future__ import annotations

import csv
import itertools
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "reference"))
from transport_mechanisms import MODES, select_transport_mechanism  # noqa: E402


DOMAIN = {
    "proofWireBytes": [829, 1669, 3511],
    "fragmentPayloadBytes": [256, 512, 1024],
    "maxProofBlockErasures": [0, 1, 2],
    "retryIntervalMs": [16, 32],
    "successfulBaseRoundTripMs": [2, 5],
    "clockErrorMs": [0, 1],
    "linkRateBytesPerMs": [128, 256],
    "deadlineMs": [50, 100, 200],
}


def request(values: dict) -> dict:
    return {
        "protocol": "6G-RDINP", "version": "0.4-draft",
        "messageType": "PROOF_TRANSPORT_SELECTION", **values,
        "fecEncodeMsPerParity": 1, "fecDecodeMsPerErasure": 2,
    }


def main() -> None:
    rows = []; selections = []; representative = None
    fields = list(DOMAIN)
    for index, combination in enumerate(itertools.product(*(DOMAIN[field] for field in fields)), 1):
        values = dict(zip(fields, combination)); profile_id = f"D38-P{index:04d}"
        req = request(values); result = select_transport_mechanism(req)
        selections.append({
            "profileId": profile_id, **values, "status": result["status"],
            "selectedMode": result["selectedMode"] or "NONE",
            "selectionDigest": result["selectionDigest"],
        })
        for item in result["alternatives"]:
            rows.append({"profileId": profile_id, **values, **item, "selected": item["mode"] == result["selectedMode"]})
        if representative is None and values == {
            "proofWireBytes": 3511, "fragmentPayloadBytes": 512,
            "maxProofBlockErasures": 2, "retryIntervalMs": 32,
            "successfulBaseRoundTripMs": 5, "clockErrorMs": 1,
            "linkRateBytesPerMs": 128, "deadlineMs": 100,
        }:
            representative = {"request": req, "result": result}
    data = HERE / "data"; data.mkdir(parents=True, exist_ok=True)
    with (data / "mechanism-grid.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    with (data / "selection-results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=selections[0].keys()); writer.writeheader(); writer.writerows(selections)
    (data / "representative-request.json").write_text(json.dumps(representative["request"], indent=2) + "\n", encoding="utf-8")
    (data / "representative-result.json").write_text(json.dumps(representative["result"], indent=2) + "\n", encoding="utf-8")
    definition = {
        "study": "RDINP Day38 proof transport mechanism Pareto comparison",
        "generatedOn": "2026-09-11", "domain": DOMAIN,
        "modes": list(MODES), "profiles": 1296, "mechanismEvaluations": 5184,
        "faultContract": "at most E erasures over one proof block",
        "objectives": ["minimize nominalWireBytes", "minimize worstLatencyMs"],
        "selectionRule": "among deadline-feasible Pareto modes, minimize nominal wire, then worst latency, then canonical mode order",
        "fixedFecCosts": {"fecEncodeMsPerParity": 1, "fecDecodeMsPerErasure": 2},
    }
    (data / "grid-definition.json").write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"profiles": len(selections), "evaluations": len(rows), "selected": sum(s["status"] == "SELECTED" for s in selections), "rejected": sum(s["status"] == "REJECTED" for s in selections)}))
    if len(selections) != 1296 or len(rows) != 5184:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
