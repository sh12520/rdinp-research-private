"""Closed-boundary wire, field and fragmentation admission for replica proofs."""

from __future__ import annotations

import math
from typing import Any


class ProofBudgetError(RuntimeError):
    def __init__(self, detail: str):
        super().__init__(f"SECURITY_PROOF_TOO_LARGE: {detail}")
        self.code = "SECURITY_PROOF_TOO_LARGE"
        self.detail = detail


def utf8_bytes(value: str) -> int:
    return len(value.encode("utf-8"))


def _require_at_most(actual: int, maximum: int, field: str) -> None:
    if actual > maximum:
        raise ProofBudgetError(f"{field}={actual} exceeds {maximum}")


def admit_replica_proof(
    *,
    receipts: list[dict[str, Any]],
    receipt_wire_bytes: list[int],
    proof_wire_bytes: int,
    budget: dict[str, Any],
) -> dict[str, int]:
    """Return deterministic resource counts or fail before protocol state mutation.

    The caller supplies final encoded sizes. Equality is accepted; one byte,
    one field byte, one receipt, or one fragment over a negotiated cap rejects.
    """
    if len(receipts) != len(receipt_wire_bytes) or not receipts:
        raise ValueError("receipts and receipt_wire_bytes must be non-empty and aligned")
    fragment_payload = int(budget["fragmentPayloadBytes"])
    if fragment_payload < 1:
        raise ValueError("fragmentPayloadBytes must be positive")

    _require_at_most(len(receipts), int(budget["maxQuorumReceipts"]), "quorumReceipts")
    for receipt in receipts:
        _require_at_most(
            utf8_bytes(receipt["transactionId"]),
            int(budget["maxTransactionIdUtf8Bytes"]),
            "transactionIdUtf8Bytes",
        )
        _require_at_most(
            utf8_bytes(receipt["replicaId"]),
            int(budget["maxReplicaIdUtf8Bytes"]),
            "replicaIdUtf8Bytes",
        )
        _require_at_most(
            utf8_bytes(receipt["kid"]),
            int(budget["maxKidUtf8Bytes"]),
            "kidUtf8Bytes",
        )

    largest_receipt = max(receipt_wire_bytes)
    _require_at_most(largest_receipt, int(budget["maxAcceptReceiptWireBytes"]), "acceptReceiptWireBytes")
    _require_at_most(proof_wire_bytes, int(budget["maxLearnProofWireBytes"]), "learnProofWireBytes")
    receipt_fragments = math.ceil(largest_receipt / fragment_payload)
    proof_fragments = math.ceil(proof_wire_bytes / fragment_payload)
    _require_at_most(proof_fragments, int(budget["maxFragmentsPerProof"]), "proofFragments")
    burst = int(budget["boundedConsecutiveFragmentLoss"])
    if burst < 0:
        raise ValueError("boundedConsecutiveFragmentLoss must be non-negative")
    return {
        "largestReceiptWireBytes": largest_receipt,
        "proofWireBytes": proof_wire_bytes,
        "receiptFragments": receipt_fragments,
        "proofFragments": proof_fragments,
        "proofWorstCaseTransmissions": proof_fragments * (burst + 1),
    }
