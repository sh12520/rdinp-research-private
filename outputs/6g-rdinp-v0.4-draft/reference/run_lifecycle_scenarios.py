from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from profile_lifecycle import BurstDriftDetector, LifecycleError, ProfileRegistry, make_revoke, make_update


HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "scenario-output"
NOW = datetime(2026, 9, 9, 0, 0, 0, tzinfo=timezone.utc)
PROFILE_ID = "urn:rdinp:profile:edge-01"


def new_registry():
    handle = tempfile.NamedTemporaryFile(prefix="rdinp-v04-scenario-", suffix=".sqlite", delete=False)
    handle.close()
    return ProfileRegistry(handle.name), Path(handle.name)


def install(registry, version=1, sequence=1, previous=None, bound=2):
    message = make_update(
        profile_id=PROFILE_ID, version=version, sequence=sequence, previous_digest=previous,
        selected_loss_bound=bound, now=NOW, valid_until=NOW + timedelta(minutes=10),
    )
    ack = registry.handle_update(message, now=NOW)
    return message, ack


def main() -> int:
    OUTPUT.mkdir(exist_ok=True)
    results = []

    # Update pinning and idempotency.
    registry, path = new_registry()
    v1, ack1 = install(registry)
    pinned1 = registry.admit("n-old", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=10, now=NOW)
    duplicate_ack = registry.handle_update(v1, now=NOW)
    v2, ack2 = install(registry, 2, 2, v1["payload"]["profileDigest"], 4)
    pinned2 = registry.admit("n-new", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=10, now=NOW)
    results.append({"scenario": "update_pins_inflight", "passed": pinned1["pinnedVersion"] == 1 and pinned2["pinnedVersion"] == 2 and duplicate_ack["payload"]["duplicate"]})
    (OUTPUT / "profile_update.json").write_text(json.dumps(v2, indent=2), encoding="utf-8")
    (OUTPUT / "profile_ack.json").write_text(json.dumps(ack2, indent=2), encoding="utf-8")
    (OUTPUT / "update-pinning-trace.json").write_text(json.dumps(registry.snapshot(), indent=2), encoding="utf-8")
    registry.close(); path.unlink()

    # Scope: new admissions only.
    registry, path = new_registry(); v1, _ = install(registry)
    registry.admit("n-existing", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=10, now=NOW)
    revoke = make_revoke(profile_id=PROFILE_ID, version=1, sequence=2, profile_digest=v1["payload"]["profileDigest"], scope="NEW_ADMISSIONS_ONLY", now=NOW)
    registry.handle_revoke(revoke, now=NOW); registry.commit("n-existing")
    blocked = False
    try:
        registry.admit("n-new", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=5, now=NOW)
    except LifecycleError as error:
        blocked = error.code == "PROFILE_REVOKED"
    results.append({"scenario": "revoke_new_admissions_only", "passed": blocked and registry.snapshot()["ledger"]["committed"] == 10})
    (OUTPUT / "profile_revoke.json").write_text(json.dumps(revoke, indent=2), encoding="utf-8")
    registry.close(); path.unlink()

    # Emergency never rolls back committed resource.
    registry, path = new_registry(); v1, _ = install(registry)
    registry.admit("n-committed", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=10, now=NOW); registry.commit("n-committed")
    registry.admit("n-reserved", PROFILE_ID, deadline=NOW + timedelta(minutes=1), amount=20, now=NOW)
    revoke = make_revoke(profile_id=PROFILE_ID, version=1, sequence=2, profile_digest=v1["payload"]["profileDigest"], scope="EMERGENCY_ALL", now=NOW)
    registry.handle_revoke(revoke, now=NOW)
    snap = registry.snapshot(); states = {row["negotiation_id"]: row["state"] for row in snap["negotiations"]}
    pending_ok = states == {"n-committed": "RECOVERY_REQUIRED", "n-reserved": "REVOKE_PENDING"} and snap["ledger"]["committed"] == 10 and snap["ledger"]["tentative"] == 20
    registry.expire_pending(now=NOW + timedelta(minutes=2))
    expired_snap = registry.snapshot(); expired_states = {row["negotiation_id"]: row["state"] for row in expired_snap["negotiations"]}
    results.append({"scenario": "emergency_pending_then_expire", "passed": pending_ok and expired_states == {"n-committed": "RECOVERY_REQUIRED", "n-reserved": "REJECTED"} and expired_snap["ledger"]["committed"] == 10 and expired_snap["ledger"]["tentative"] == 0})
    (OUTPUT / "emergency-trace.json").write_text(json.dumps({"afterRevoke": snap, "afterWindowExpiry": expired_snap}, indent=2), encoding="utf-8")
    registry.close(); path.unlink()

    # Drift alert needs an authorized control message.
    registry, path = new_registry(); v1, _ = install(registry)
    detector = BurstDriftDetector(PROFILE_ID, 1, 2)
    alert = None
    for lost in [False, True, True, True]:
        alert = detector.observe(lost, NOW) or alert
    registry.record_drift_alert(alert)
    before = registry.snapshot()["heads"][0]["admission_open"]
    revoke = make_revoke(profile_id=PROFILE_ID, version=1, sequence=2, profile_digest=v1["payload"]["profileDigest"], scope="ALL_NON_COMMITTED", now=NOW)
    registry.handle_revoke(revoke, now=NOW)
    after = registry.snapshot()["heads"][0]["admission_open"]
    results.append({"scenario": "drift_authority_separation", "passed": before == 1 and after == 0})
    registry.close(); path.unlink()

    (OUTPUT / "scenario-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    for row in results:
        print(f"{row['scenario']}: {'PASS' if row['passed'] else 'FAIL'}")
    print(f"summary: {sum(row['passed'] for row in results)}/{len(results)} scenarios passed")
    return 0 if all(row["passed"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
