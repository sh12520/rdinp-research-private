import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rdinp_reference import InitiatorSession, ResponderStore, without_internal_context


def main():
    output_dir = Path(__file__).resolve().parent / "demo-output"
    output_dir.mkdir(exist_ok=True)
    db_path = output_dir / "demo.db"
    if db_path.exists():
        db_path.unlink()

    start = datetime(2026, 8, 15, 2, 0, 0, tzinfo=timezone.utc)
    deadline = start + timedelta(seconds=1)
    initiator = InitiatorSession.create("did:example:initiator-01", "did:example:resource-01")
    responder = ResponderStore(db_path)
    responder.add_resource("edge-pool-01", 10)

    propose = initiator.propose(now=start, deadline=deadline, amount=10, resource_id="edge-pool-01")
    offer_receipt = responder.handle_propose(propose, now=start + timedelta(milliseconds=50))
    offer = offer_receipt["responseMessage"]
    duplicate_offer_receipt = responder.handle_propose(propose, now=start + timedelta(milliseconds=60))
    commit = initiator.commit(offer, now=start + timedelta(milliseconds=700))
    ack_receipt = responder.handle_commit(commit, now=start + timedelta(milliseconds=780))
    ack = ack_receipt["responseMessage"]
    duplicate_ack_receipt = responder.handle_commit(commit, now=start + timedelta(milliseconds=790))
    initiator.accept_terminal(ack)

    responder.add_resource("edge-pool-abort", 5)
    aborting = InitiatorSession.create("did:example:initiator-02", "did:example:resource-01")
    abort_propose = aborting.propose(now=start, deadline=deadline, amount=5, resource_id="edge-pool-abort")
    abort_offer = responder.handle_propose(abort_propose, now=start + timedelta(milliseconds=50))["responseMessage"]
    abort_request = aborting.abort(abort_offer, now=start + timedelta(milliseconds=600))
    terminate = responder.handle_abort(abort_request, now=start + timedelta(milliseconds=680))["responseMessage"]
    aborting.accept_terminal(terminate)

    artifacts = {
        "propose": propose,
        "offer": without_internal_context(offer),
        "commit": commit,
        "commit_ack": ack,
        "abort_request": abort_request,
        "terminate": terminate,
        "snapshot": responder.snapshot(),
        "summary": {
            "initiatorState": initiator.state,
            "duplicateProposeReturnedSameOffer": duplicate_offer_receipt["responseMessage"]["messageId"] == offer["messageId"],
            "duplicateCommitReturnedSameAck": duplicate_ack_receipt["responseMessage"]["messageId"] == ack["messageId"],
            "abortingInitiatorState": aborting.state,
        },
    }
    for name, value in artifacts.items():
        (output_dir / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    responder.close()
    print(json.dumps(artifacts["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
