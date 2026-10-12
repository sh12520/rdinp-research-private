from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from offer_window import accept_offer, make_offer
from profile_lifecycle import make_update


HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "negotiation-examples"


def save(name: str, value: dict) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    now = datetime(2026, 9, 9, 8, 0, 0, tzinfo=timezone.utc)
    update = make_update(
        profile_id="urn:rdinp:profile:offer-example",
        version=1,
        sequence=1,
        previous_digest=None,
        selected_loss_bound=2,
        now=now,
        valid_until=now + timedelta(minutes=10),
    )
    profile = update["payload"]["guaranteeProfile"]
    commit_by = now + timedelta(seconds=1)
    reservation_until = commit_by + timedelta(milliseconds=82)
    offer = make_offer(
        negotiation_id="negotiation-example-01",
        intent_id="intent-example-01",
        proposal_id="proposal-example-01",
        profile_id=update["profileId"],
        profile_version=1,
        profile_digest=update["payload"]["profileDigest"],
        guarantee_profile=profile,
        sender_id="did:example:resource-01",
        recipient_id="did:example:initiator-01",
        created_at=now,
        commit_by=commit_by,
        reservation_until=reservation_until,
        deadline=now + timedelta(seconds=2),
        resource_id="edge-gpu-01",
        amount=10,
        unit="TOPS",
        message_id="00000000-0000-4000-8000-000000000401",
    )
    result = accept_offer(
        path_negotiation_id=offer["negotiationId"],
        message=offer,
        pinned_profile_id=update["profileId"],
        pinned_profile_version=1,
        pinned_profile_digest=update["payload"]["profileDigest"],
        guarantee_profile=profile,
        now=now,
    )
    invalid = copy.deepcopy(offer)
    invalid["payload"].pop("remainingPathBound")
    save("offer-valid.json", offer)
    save("offer-receipt-valid.json", result["body"])
    save("offer-invalid-missing-derivation.json", invalid)
    print("Generated 2 valid negotiation vectors and 1 schema-negative vector.")


if __name__ == "__main__":
    main()
