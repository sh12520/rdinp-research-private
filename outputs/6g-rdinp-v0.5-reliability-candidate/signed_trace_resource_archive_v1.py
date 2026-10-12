"""Replay one immutable known-outcome archive into the signed trace/resource join.

No new export or wire Schema. Recovery uses the raw twelve-input join with None,
not this known-outcome-only legacy archive. Never execute caller-supplied SQL.
"""
import hashlib
import sqlite3
import tempfile
from pathlib import Path

import local_evidence_bundle_v1 as archive
import signed_trace_resource_evidence_v1 as joint

PINS = dict(joint.PINS, **{
    "signed_trace_resource_evidence_v1.py": "d118d37ee92e5decd2592822fbb5a5361decdca1a490942cec7a9c34c4dccaf9",
    "local_evidence_bundle_v1.py": "4dc88b9aaa486e48fdf1c2d7768c118faa5fa30cb38ed164f7aed07faa3bf68c",
    "local-evidence-bundle-v1.schema.json": "7da93494e75cfe541f1b4b98f05add1d2cb1cb696d6943dcc5cf6d281e42ed3e",
})


def audit_signed_trace_resource_archive_bytes(
        bundle_raw, bindings_raw, expected_negotiation_id, expected_initiator, expected_responder):
    """Five immutable raw/caller inputs; fresh SQLite replay of this exact archive."""
    result = {"valid": False, "errors": [], "archiveAudit": None, "signedTraceResourceAudit": None,
        "sameArchiveSignedTraceResourceReplayVerified": False, "archiveWireSha256": None,
        "acceptanceScope": "SIGNED_TRACE_RESOURCE_ARCHIVE_PYTHON_V1_REFERENCE_ONLY",
        "archiveSourceAuthenticated": False, "nodeResourceSnapshotReplayEquivalent": False,
        "status": "SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED"}
    result.update({name: False for name in joint.FALSE_GATES})
    try:
        if type(bundle_raw) is not bytes or len(bundle_raw) > archive.MAX_BUNDLE_BYTES:
            raise ValueError("bounded immutable archive bytes required")
        for name, digest in PINS.items():
            if hashlib.sha256((joint.ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError("unreviewed signed trace/resource archive dependency bytes: " + name)
        checked = archive.replay_local_evidence_bundle_bytes(bundle_raw)
        result["archiveAudit"] = checked
        if not checked["valid"]:
            raise ValueError("archive rejected: " + "; ".join(checked["errors"]))
        # Decode only the closed, canonical, hash/pin-verified immutable bytes.
        bundle = archive._decode(bundle_raw)
        inputs = archive._inputs(bundle)
        meta = bundle["ledgerSnapshot"]["metadata"][0]
        with tempfile.TemporaryDirectory(prefix="rdinp-signed-trace-replay-") as temporary:
            ledger = archive.ResourceLedger(Path(temporary) / "ledger.sqlite", meta[1], meta[2],
                meta[8], inputs[0], meta[10], clock=lambda: bundle["auditNowServerNs"], boot_id=meta[11])
            try:
                with ledger._transaction():
                    for table, columns in archive.COLUMNS.items():
                        ledger.db.execute("DELETE FROM " + table)
                        ledger.db.executemany("INSERT INTO " + table + " (" + ",".join(columns) +
                            ") VALUES (" + ",".join("?" for _ in columns) + ")", bundle["ledgerSnapshot"][table])
                signed = joint.audit_signed_trace_resource_evidence_bytes(*inputs, bindings_raw,
                    expected_negotiation_id, expected_initiator, expected_responder, ledger)
            finally:
                ledger.close()
        result["signedTraceResourceAudit"] = signed
        if not signed["valid"]:
            raise ValueError("signed archive join rejected: " + "; ".join(signed["errors"]))
        if signed["manifest"]["resourceSnapshotManifestJcsSha256"] != bundle["expectedManifestJcsSha256"]:
            raise ValueError("signed replay resource manifest differs from exact archive")
        result.update(valid=True, sameArchiveSignedTraceResourceReplayVerified=True,
            archiveWireSha256=hashlib.sha256(bundle_raw).hexdigest(),
            manifest=signed["manifest"], manifestJcsSha256=signed["manifestJcsSha256"])
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, sqlite3.Error) as exc:
        result["errors"].append(str(exc))
    return result
