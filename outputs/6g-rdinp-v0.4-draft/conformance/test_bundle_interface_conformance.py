from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "reference"
sys.path.insert(0, str(REFERENCE))

from multi_resource_api import reserve_resource_bundle  # noqa: E402
from multi_resource_bundle import AtomicBundleLedger  # noqa: E402


class BundleInterfaceConformanceTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-bundle-api-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.ledger = AtomicBundleLedger(self.path)
        self.ledger.add_resource("cpu", version=3, unit="core", capacity_lower=100)
        self.ledger.add_resource("gpu", version=7, unit="TOPS", capacity_lower=100)
        self.now = datetime(2026, 9, 10, tzinfo=timezone.utc)
        self.message = {
            "protocol": "6G-RDINP", "version": "0.4-draft", "messageType": "RESERVE_BUNDLE",
            "messageId": "00000000-0000-4000-8000-000000000301",
            "negotiationId": "neg-bundle-api", "idempotencyKey": "bundle-api-key",
            "deadline": (self.now + timedelta(seconds=2)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "reservationUntil": (self.now + timedelta(seconds=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "profileId": "profile-1", "profileVersion": 1, "timingProfileDigest": "0"*64,
            "resourceSnapshotDigest": self.ledger.current_snapshot_digest(["cpu", "gpu"]),
            "resources": [
                {"resourceId": "cpu", "resourceVersion": 3, "amount": 60, "unit": "core"},
                {"resourceId": "gpu", "resourceVersion": 7, "amount": 60, "unit": "TOPS"},
            ],
            "signature": {"alg": "ES256", "kid": "key", "canonicalization": "JCS-RFC8785", "format": "JWS-COMPACT-DETACHED", "nonce": "n", "value": "0"*32},
        }

    def tearDown(self):
        self.ledger.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def call(self, message=None, **kwargs):
        return reserve_resource_bundle(
            self.ledger, path_negotiation_id=kwargs.pop("path", self.message["negotiationId"]),
            message=message or self.message, now=kwargs.pop("now", self.now), **kwargs,
        )

    def test_valid_bundle_is_201_and_all_dimensions_are_tentative(self):
        result = self.call()
        self.assertEqual(201, result["status"])
        self.assertEqual("BUNDLE_RESERVED", result["body"]["messageType"])
        self.assertEqual(["cpu", "gpu"], [item["resourceId"] for item in result["body"]["resourceBundle"]["items"]])
        self.assertEqual([60, 60], [row["tentative"] for row in self.ledger.snapshot()["resources"]])

    def test_embedded_schema_definitions_match_canonical_bundle_schema(self):
        canonical = json.loads((ROOT / "resource-bundle.schema.json").read_text(encoding="utf-8"))
        request = json.loads((ROOT / "resource-bundle-request.schema.json").read_text(encoding="utf-8"))
        receipt = json.loads((ROOT / "resource-bundle-receipt.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(canonical["$defs"]["resourceRequest"], request["$defs"]["resourceRequest"])
        self.assertEqual(canonical["$defs"]["resourceReservation"], receipt["$defs"]["resourceReservation"])
        self.assertEqual(canonical["$defs"]["resourceBundle"], receipt["$defs"]["resourceBundle"])

    def test_infeasible_dimension_is_422_without_partial_effect(self):
        message = copy.deepcopy(self.message)
        message["resources"][1]["amount"] = 101
        result = self.call(message)
        self.assertEqual(422, result["status"])
        self.assertEqual("BUNDLE_RESOURCE_INFEASIBLE", result["body"]["error"]["code"])
        self.assertEqual([0, 0], [row["tentative"] for row in self.ledger.snapshot()["resources"]])

    def test_stale_snapshot_is_409(self):
        message = copy.deepcopy(self.message)
        message["resourceSnapshotDigest"] = "stale-snapshot-digest"
        result = self.call(message)
        self.assertEqual(409, result["status"])
        self.assertEqual("RESOURCE_VERSION_CONFLICT", result["body"]["error"]["code"])

    def test_duplicate_resource_id_is_400(self):
        message = copy.deepcopy(self.message)
        message["resources"][1]["resourceId"] = "cpu"
        result = self.call(message)
        self.assertEqual(400, result["status"])
        self.assertEqual("RESOURCE_VECTOR_INVALID", result["body"]["error"]["code"])

    def test_path_mismatch_is_400(self):
        result = self.call(path="different")
        self.assertEqual(400, result["status"])
        self.assertEqual("PATH_NEGOTIATION_MISMATCH", result["body"]["error"]["code"])

    def test_unauthenticated_request_is_401_without_state_effect(self):
        result = self.call(authenticated=False)
        self.assertEqual(401, result["status"])
        self.assertEqual([], self.ledger.snapshot()["bundles"])

    def test_idempotent_request_returns_same_reservation(self):
        first = self.call()
        second = self.call()
        self.assertEqual(first["body"]["resourceBundle"]["reservationId"], second["body"]["resourceBundle"]["reservationId"])
        self.assertEqual(1, len(self.ledger.snapshot()["bundles"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
