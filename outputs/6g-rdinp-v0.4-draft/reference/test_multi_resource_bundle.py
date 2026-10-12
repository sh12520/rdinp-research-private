from __future__ import annotations

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from multi_resource_bundle import AtomicBundleLedger
from profile_lifecycle import LifecycleError


class AtomicBundleLedgerTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="rdinp-bundle-", suffix=".sqlite", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.ledger = AtomicBundleLedger(self.path)
        self.ledger.add_resource("cpu", version=3, unit="core", capacity_lower=100)
        self.ledger.add_resource("gpu", version=7, unit="TOPS", capacity_lower=100)
        self.now = datetime(2026, 9, 10, 0, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.ledger.close()
        try:
            self.path.unlink()
        except OSError:
            pass

    def items(self, amount=60):
        return [
            {"resourceId": "gpu", "resourceVersion": 7, "amount": amount, "unit": "TOPS"},
            {"resourceId": "cpu", "resourceVersion": 3, "amount": amount, "unit": "core"},
        ]

    def reserve(self, key="key-1", amount=60):
        return self.ledger.reserve_bundle(
            negotiation_id=f"neg-{key}", idempotency_key=key,
            items=self.items(amount),
            expected_snapshot_digest=self.ledger.current_snapshot_digest(["cpu", "gpu"]),
            valid_until=self.now + timedelta(seconds=1),
        )

    def test_reservation_is_sorted_and_updates_all_dimensions(self):
        receipt = self.reserve()
        self.assertEqual(["cpu", "gpu"], [item["resourceId"] for item in receipt["items"]])
        self.assertEqual("ALL_OR_NOTHING", receipt["atomicity"])
        resources = self.ledger.snapshot()["resources"]
        self.assertEqual([60, 60], [row["tentative"] for row in resources])

    def test_one_infeasible_dimension_rolls_back_every_dimension(self):
        items = self.items(60)
        items[0]["amount"] = 101
        with self.assertRaisesRegex(LifecycleError, "BUNDLE_RESOURCE_INFEASIBLE"):
            self.ledger.reserve_bundle(
                negotiation_id="neg-bad", idempotency_key="key-bad", items=items,
                expected_snapshot_digest=self.ledger.current_snapshot_digest(["cpu", "gpu"]),
                valid_until=self.now + timedelta(seconds=1),
            )
        self.assertEqual([0, 0], [row["tentative"] for row in self.ledger.snapshot()["resources"]])
        self.assertEqual([], self.ledger.snapshot()["bundles"])

    def test_commit_moves_every_dimension_with_one_fencing_token(self):
        receipt = self.reserve()
        committed = self.ledger.commit_bundle(receipt["reservationId"], fencing_token=receipt["fencingToken"], now=self.now)
        self.assertEqual("COMMITTED", committed["status"])
        resources = self.ledger.snapshot()["resources"]
        self.assertEqual([0, 0], [row["tentative"] for row in resources])
        self.assertEqual([60, 60], [row["committed"] for row in resources])

    def test_bad_fencing_token_has_no_partial_effect(self):
        receipt = self.reserve()
        with self.assertRaisesRegex(LifecycleError, "BUNDLE_ATOMICITY_CONFLICT"):
            self.ledger.commit_bundle(receipt["reservationId"], fencing_token="wrong", now=self.now)
        resources = self.ledger.snapshot()["resources"]
        self.assertEqual([60, 60], [row["tentative"] for row in resources])
        self.assertEqual([0, 0], [row["committed"] for row in resources])

    def test_expiry_releases_every_dimension(self):
        receipt = self.reserve()
        expired = self.ledger.expire_bundle(receipt["reservationId"], now=self.now + timedelta(seconds=1))
        self.assertEqual("EXPIRED", expired["status"])
        self.assertEqual([0, 0], [row["tentative"] for row in self.ledger.snapshot()["resources"]])

    def test_idempotent_reserve_returns_same_bundle(self):
        first = self.reserve()
        second = self.reserve()
        self.assertEqual(first["reservationId"], second["reservationId"])
        self.assertEqual(1, len(self.ledger.snapshot()["bundles"]))

    def test_stale_resource_version_is_rejected(self):
        items = self.items()
        items[0]["resourceVersion"] = 6
        with self.assertRaisesRegex(LifecycleError, "RESOURCE_VERSION_CONFLICT"):
            self.ledger.reserve_bundle(
                negotiation_id="neg-stale", idempotency_key="key-stale", items=items,
                expected_snapshot_digest=self.ledger.current_snapshot_digest(["cpu", "gpu"]),
                valid_until=self.now + timedelta(seconds=1),
            )

    def test_concurrent_bundles_cannot_oversell_or_partially_reserve(self):
        snapshot = self.ledger.current_snapshot_digest(["cpu", "gpu"])
        barrier = threading.Barrier(2)

        def attempt(index):
            local = AtomicBundleLedger(self.path)
            barrier.wait()
            try:
                local.reserve_bundle(
                    negotiation_id=f"neg-c{index}", idempotency_key=f"key-c{index}",
                    items=self.items(), expected_snapshot_digest=snapshot,
                    valid_until=self.now + timedelta(seconds=1),
                )
                return "reserved"
            except LifecycleError as error:
                return error.code
            finally:
                local.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, (1, 2)))
        self.assertEqual(1, results.count("reserved"))
        self.assertEqual(1, results.count("BUNDLE_RESOURCE_INFEASIBLE"))
        resources = self.ledger.snapshot()["resources"]
        self.assertEqual([60, 60], [row["tentative"] for row in resources])


if __name__ == "__main__":
    unittest.main(verbosity=2)
