"""Version the timing correction without overwriting the original preregistration."""
import hashlib
import json
from pathlib import Path

from timing import VERSION, contract, counterexamples


def main():
    root = Path(__file__).resolve().parent
    original = root.parent / "matrix-plan.json"
    raw = original.read_bytes()
    source_hash = hashlib.sha256(raw).hexdigest()
    expected = "3783d1b40c5a34f037a7f060d8331b3d0481a85f12dccf06215a2174bce3bfd2"
    if source_hash != expected:
        raise SystemExit("original matrix hash mismatch")
    document = json.loads(raw.decode("utf-8"))
    for row in document["rows"]:
        row["timingV1"] = {k: row[k] for k in ("responseGuardMs", "terminalDeadlineMs")}
        cfg = contract(row["B"])
        row["responseGuardMs"] = cfg["firstResponseGuardMs"]
        row["terminalDeadlineMs"] = cfg["terminalDeadlineMs"]
        row["timingV2"] = cfg
        if row["contractCase"] == "B_PLUS_ONE":
            row["expectedReasonV1"] = row["expectedReason"]
            row["expectedReason"] = "NO_CONFIRMED_INTENT_RESPONSE"
    document.update(version=VERSION, status="CANDIDATE_REQUIRES_SERVER_TIMING_CHECK",
                    originalMatrixSha256=source_hash, timingCounterexamples=counterexamples())
    with (root / "candidate-plan.json").open("x", encoding="utf-8") as stream:
        json.dump(document, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print("candidate rows=72; predicted router records=648; v1 source preserved")


if __name__ == "__main__":
    main()
