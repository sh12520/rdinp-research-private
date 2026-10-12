from __future__ import annotations

import csv
import json
import sys
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
sys.path.insert(0, str(ROOT / "reference"))
from multi_resource_bundle import AtomicBundleLedger  # noqa: E402
from profile_lifecycle import LifecycleError  # noqa: E402
from replicated_resource_timing import admit  # noqa: E402


def timing_oracle() -> list[dict]:
    rows = []
    for line in (DATA / "node-timing-requests.jsonl").read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        expected = admit(item["profile"], item["deadlineMs"])
        actual = item["nodeResult"]
        rows.append({
            "profileId": item["profile"]["profileId"],
            "boundary": item["boundary"],
            "deadlineMs": item["deadlineMs"],
            "pythonDecision": expected["decision"],
            "nodeDecision": actual["decision"],
            "digestEqual": int(expected["profileDigest"] == actual["profileDigest"]),
            "exactMatch": int(expected == actual),
        })
    with (DATA / "timing-interop-results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def compact_state(ledger: AtomicBundleLedger) -> dict:
    snapshot = ledger.snapshot()
    return {
        "resources": [{
            "resourceId": row["resource_id"],
            "tentative": row["tentative"],
            "committed": row["committed"],
        } for row in snapshot["resources"]],
        "bundleCount": len(snapshot["bundles"]),
        "itemCount": len(snapshot["items"]),
    }


def resource_oracle() -> list[dict]:
    command = json.loads((DATA / "node-resource-commands.json").read_text(encoding="utf-8"))
    ledger = AtomicBundleLedger()
    for resource in command["setup"]:
        ledger.add_resource(
            resource["resourceId"], version=resource["resourceVersion"],
            unit=resource["unit"], capacity_lower=resource["capacityLowerBound"],
        )
    valid_until = datetime.fromisoformat(command["validUntil"])
    expected_snapshot = command["resourceSnapshotDigest"]
    results = []
    receipt = None

    def record(case_id: str, expected: str, call, predicate) -> None:
        before = compact_state(ledger)
        try:
            value = call()
            outcome = value.get("status", "OK")
            error = None
        except LifecycleError as exc:
            value = None
            outcome = exc.code
            error = exc.code
        after = compact_state(ledger)
        results.append({
            "caseId": case_id, "expectedOutcome": expected, "actualOutcome": outcome,
            "errorCode": error, "stateBefore": before, "stateAfter": after,
            "passed": bool(predicate(value, error, before, after)),
        })
        return value

    receipt = record("RESOURCE-01-RESERVE", "TENTATIVE", lambda: ledger.reserve_bundle(
        negotiation_id=command["negotiationId"], idempotency_key=command["idempotencyKey"],
        items=command["items"], expected_snapshot_digest=expected_snapshot, valid_until=valid_until,
    ), lambda value, error, before, after: error is None and value["status"] == "TENTATIVE"
        and after["resources"][0]["tentative"] == 8.5 and after["resources"][1]["tentative"] == 4.5)

    first_id = receipt["reservationId"]
    replay = record("RESOURCE-02-IDEMPOTENT-REPLAY", "TENTATIVE", lambda: ledger.reserve_bundle(
        negotiation_id=command["negotiationId"], idempotency_key=command["idempotencyKey"],
        items=command["items"], expected_snapshot_digest=expected_snapshot, valid_until=valid_until,
    ), lambda value, error, before, after: error is None and value["reservationId"] == first_id and before == after)

    record("RESOURCE-03-IDEMPOTENCY-CONFLICT", "BUNDLE_ATOMICITY_CONFLICT", lambda: ledger.reserve_bundle(
        negotiation_id=command["negotiationId"], idempotency_key=command["idempotencyKey"],
        items=command["conflictingItems"], expected_snapshot_digest=expected_snapshot, valid_until=valid_until,
    ), lambda value, error, before, after: error == "BUNDLE_ATOMICITY_CONFLICT" and before == after)

    record("RESOURCE-04-INFEASIBLE", "BUNDLE_RESOURCE_INFEASIBLE", lambda: ledger.reserve_bundle(
        negotiation_id=command["negotiationId"], idempotency_key="day50-infeasible",
        items=command["infeasibleItems"], expected_snapshot_digest=expected_snapshot, valid_until=valid_until,
    ), lambda value, error, before, after: error == "BUNDLE_RESOURCE_INFEASIBLE" and before == after)

    committed = record("RESOURCE-05-COMMIT-EQUALITY", "COMMITTED", lambda: ledger.commit_bundle(
        first_id, fencing_token=receipt["fencingToken"], now=valid_until,
    ), lambda value, error, before, after: error is None and value["status"] == "COMMITTED"
        and all(row["tentative"] == 0 for row in after["resources"])
        and after["resources"][0]["committed"] == 8.5 and after["resources"][1]["committed"] == 4.5)

    record("RESOURCE-06-COMMIT-REPLAY", "COMMITTED", lambda: ledger.commit_bundle(
        first_id, fencing_token=receipt["fencingToken"], now=valid_until + timedelta(seconds=1),
    ), lambda value, error, before, after: error is None and value["reservationId"] == committed["reservationId"] and before == after)

    ledger.close()
    (DATA / "resource-flow-results.json").write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
    return results


def main() -> None:
    timing = timing_oracle()
    resources = resource_oracle()
    print(json.dumps({
        "timingComparisons": len(timing),
        "timingExactMatches": sum(row["exactMatch"] for row in timing),
        "resourceOperations": len(resources),
        "resourceOperationsPassed": sum(item["passed"] for item in resources),
    }))


if __name__ == "__main__":
    main()
