import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AcceptReceiptInterfaceConformanceTests(unittest.TestCase):
    def test_accept_receipt_schema_pins_identity_value_and_signature_scope(self):
        schema = json.loads((ROOT / "accept-receipt.schema.json").read_text(encoding="utf-8"))
        required = set(schema["required"])
        self.assertTrue({
            "transactionId", "ballot", "certificateDigest", "replicaId",
            "replicaSetDigest", "acceptedAt", "signature"
        }.issubset(required))
        signature = schema["properties"]["signature"]
        self.assertEqual(signature["properties"]["alg"]["const"], "ES256")
        self.assertEqual(signature["properties"]["canonicalization"]["const"], "JCS-RFC8785")
        self.assertEqual(
            set(signature["properties"]["format"]["enum"]),
            {"JWS-COMPACT-DETACHED", "COSE-SIGN1-DETACHED"},
        )
        self.assertEqual(
            signature["properties"]["scope"]["const"],
            "RDINP-REPLICA-ACCEPT-V0.4-DRAFT",
        )

    def test_replica_rpc_binding_exposes_receipt_on_accept_and_bundle_on_learn(self):
        binding = (ROOT / "replica-rpc.openapi.yaml").read_text(encoding="utf-8")
        self.assertIn("/accept:", binding)
        self.assertIn("required: [accepted, receipt]", binding)
        self.assertIn("receipt: {$ref: '#/components/schemas/AcceptReceipt'}", binding)
        self.assertIn("/learn:", binding)
        self.assertIn("required: [transactionId, certificate, acceptedBy, acceptReceipts]", binding)
        self.assertIn("items: {$ref: '#/components/schemas/AcceptReceipt'}", binding)

    def test_compact_cddl_preserves_all_dynamic_receipt_bindings(self):
        cddl = (ROOT / "accept-receipt-compact.cddl").read_text(encoding="utf-8")
        for field in ("transactionId", "ballot", "certificateDigest", "replicaId", "replicaSetDigest", "acceptedAt", "COSE_Sign1"):
            self.assertIn(field, cddl)
        self.assertIn("accept-receipt-quorum-proof = [2* accept-receipt-compact]", cddl)

    def test_replica_proof_budget_pins_wire_and_fragment_limits(self):
        schema = json.loads((ROOT / "replica-proof-budget.schema.json").read_text(encoding="utf-8"))
        required = set(schema["required"])
        self.assertTrue({
            "securityProfileId", "receiptMediaType", "maxAcceptReceiptWireBytes",
            "maxLearnProofWireBytes", "fragmentPayloadBytes", "maxFragmentsPerProof",
            "boundedConsecutiveFragmentLoss",
            "maxTransactionIdUtf8Bytes", "maxKidUtf8Bytes",
            "maxReplicaIdUtf8Bytes", "maxQuorumReceipts",
        }.issubset(required))
        self.assertIn(
            "RDINP-COSE-ES256-COMPACT-CBOR-2026A",
            schema["properties"]["securityProfileId"]["enum"],
        )


if __name__ == "__main__":
    unittest.main()
