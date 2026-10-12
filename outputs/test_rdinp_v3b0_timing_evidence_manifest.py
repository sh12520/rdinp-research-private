#!/usr/bin/env python3
"""Synthetic-only tests for V3-B0 evidence-manifest schema and byte verifier."""
from __future__ import print_function

import sys
sys.dont_write_bytecode = True

import copy
import hashlib
import json
import os
import argparse
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import verify_rdinp_v3b0_timing_evidence_manifest as verifier


ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "rdinp-v3b0-timing-evidence-manifest.schema.json"
DEFAULT_OUTPUT = ROOT / "rdinp-v3b0-clock-qualification-v3-evidence-manifest-check-v3-20260924.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sample_document(payload):
    return {
        "$schema": verifier.MANIFEST_SCHEMA,
        "manifestVersion": verifier.MANIFEST_VERSION,
        "study": verifier.STUDY,
        "protocolVersion": verifier.PROTOCOL_VERSION,
        "studyRunId": "SYNTHETIC-RUN-ONLY",
        "attemptOrdinal": 1,
        "createdAtUtc": "2026-09-24T00:00:00Z",
        "sourceBindings": dict((key, "a" * 64) for key in verifier.SOURCE_BINDING_KEYS),
        "files": [{"path": "trial-001/client.jsonl", "role": "client_event_log",
                   "bytes": len(payload), "sha256": sha(payload), "trialId": "SYNTHETIC-TRIAL-ONLY"}],
    }


def write_fixture(root, payload=b"synthetic-only\n", document=None, raw_manifest=None):
    evidence = root / "trial-001"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "client.jsonl").write_bytes(payload)
    if raw_manifest is None:
        document = document or sample_document(payload)
        raw_manifest = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    (root / verifier.MANIFEST_NAME).write_bytes(raw_manifest)
    return sha(raw_manifest)


class EvidenceManifestVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rdinp-v3b0-manifest-")
        self.root = Path(self.temp.name)
        self.payload = b"synthetic-only\n"
        self.manifest_sha = write_fixture(self.root, self.payload)

    def tearDown(self):
        self.temp.cleanup()

    def test_schema_accepts_closed_synthetic_manifest(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        document = sample_document(self.payload)
        errors = list(Draft202012Validator(schema).iter_errors(document))
        self.assertEqual([], [error.message for error in errors])

    def test_schema_rejects_unknown_root_and_file_properties(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        root_mutation = sample_document(self.payload)
        root_mutation["unregistered"] = True
        self.assertFalse(validator.is_valid(root_mutation))
        file_mutation = sample_document(self.payload)
        file_mutation["files"][0]["unregistered"] = True
        self.assertFalse(validator.is_valid(file_mutation))

    def test_exact_manifest_and_payload_pass_but_do_not_qualify_host(self):
        result = verifier.verify_evidence_root(self.root, self.manifest_sha)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(1, result["byteIdentityMatches"])
        self.assertFalse(result["hostEvidenceQualified"])

    def test_changed_payload_bytes_fail(self):
        (self.root / "trial-001" / "client.jsonl").write_bytes(b"changed\n")
        result = verifier.verify_evidence_root(self.root, self.manifest_sha)
        self.assertFalse(result["valid"])
        self.assertTrue(any("mismatch" in error for error in result["errors"]))

    def test_unlisted_file_fails_exact_tree_check(self):
        (self.root / "extra.bin").write_bytes(b"extra")
        result = verifier.verify_evidence_root(self.root, self.manifest_sha)
        self.assertFalse(result["valid"])
        self.assertTrue(any("unlisted files" in error for error in result["errors"]))

    def test_missing_declared_file_fails(self):
        (self.root / "trial-001" / "client.jsonl").unlink()
        result = verifier.verify_evidence_root(self.root, self.manifest_sha)
        self.assertFalse(result["valid"])
        self.assertTrue(any("missing" in error for error in result["errors"]))

    def test_parent_traversal_is_rejected(self):
        document = sample_document(self.payload)
        document["files"][0]["path"] = "../outside.jsonl"
        digest = write_fixture(self.root, self.payload, document=document)
        result = verifier.verify_evidence_root(self.root, digest)
        self.assertFalse(result["valid"])
        self.assertIn("invalid manifest:", result["errors"][0])

    def test_absolute_and_backslash_paths_are_rejected(self):
        for bad_path in ("/tmp/evidence.jsonl", "C:/evidence.jsonl", "trial-001\\client.jsonl"):
            with self.subTest(path=bad_path):
                document = sample_document(self.payload)
                document["files"][0]["path"] = bad_path
                digest = write_fixture(self.root, self.payload, document=document)
                result = verifier.verify_evidence_root(self.root, digest)
                self.assertFalse(result["valid"])

    def test_casefold_path_collision_is_rejected(self):
        document = sample_document(self.payload)
        second = dict(document["files"][0])
        second["path"] = "TRIAL-001/client.jsonl"
        document["files"].append(second)
        document["files"].sort(key=lambda item: item["path"])
        digest = write_fixture(self.root, self.payload, document=document)
        result = verifier.verify_evidence_root(self.root, digest)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate/case-colliding" in error for error in result["errors"]))

    def test_duplicate_json_keys_are_rejected(self):
        raw = b'{"manifestVersion":"wrong","manifestVersion":"wrong-again"}'
        digest = write_fixture(self.root, self.payload, raw_manifest=raw)
        result = verifier.verify_evidence_root(self.root, digest)
        self.assertFalse(result["valid"])
        self.assertTrue(any("duplicate JSON" in error for error in result["errors"]))

    def test_external_manifest_digest_binding_is_enforced(self):
        result = verifier.verify_evidence_root(self.root, "0" * 64)
        self.assertFalse(result["valid"])
        self.assertTrue(any("externally bound digest" in error for error in result["errors"]))

    def test_self_listing_manifest_is_rejected(self):
        for self_path in (verifier.MANIFEST_NAME, verifier.MANIFEST_NAME.upper()):
            with self.subTest(path=self_path):
                document = sample_document(self.payload)
                self_item = {"path": self_path, "role": "other_raw_evidence",
                             "bytes": 1, "sha256": "0" * 64}
                document["files"].append(self_item)
                document["files"].sort(key=lambda item: item["path"])
                digest = write_fixture(self.root, self.payload, document=document)
                result = verifier.verify_evidence_root(self.root, digest)
                self.assertFalse(result["valid"])
                self.assertTrue(any("must not list itself" in error for error in result["errors"]))

    def test_noncanonical_manifest_bytes_are_rejected(self):
        document = sample_document(self.payload)
        raw = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode("utf-8")
        digest = write_fixture(self.root, self.payload, raw_manifest=raw)
        result = verifier.verify_evidence_root(self.root, digest)
        self.assertFalse(result["valid"])
        self.assertTrue(any("not canonical JSON" in error for error in result["errors"]))

    def test_invalid_calendar_timestamp_is_rejected(self):
        document = sample_document(self.payload)
        document["createdAtUtc"] = "2026-99-99T99:99:99Z"
        digest = write_fixture(self.root, self.payload, document=document)
        result = verifier.verify_evidence_root(self.root, digest)
        self.assertFalse(result["valid"])
        self.assertTrue(any("invalid calendar/time" in error for error in result["errors"]))

    def test_symlink_is_rejected_when_platform_allows_creation(self):
        target = self.root.parent / (self.root.name + "-outside")
        target.write_bytes(b"outside")
        link = self.root / "escape.bin"
        try:
            os.symlink(str(target), str(link))
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation is unavailable in this environment")
        try:
            result = verifier.verify_evidence_root(self.root, self.manifest_sha)
            self.assertFalse(result["valid"])
            self.assertTrue(any("symlink/reparse" in error for error in result["errors"]))
        finally:
            try:
                link.unlink()
            except OSError:
                pass
            try:
                target.unlink()
            except OSError:
                pass


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("refusing to overwrite %s" % output)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceManifestVerifierTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = ["failure:%s" % test for test, unused in result.failures]
    failures.extend("error:%s" % test for test, unused in result.errors)
    skips = ["%s: %s" % (test, reason) for test, reason in result.skipped]
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    snapshot = {
        "study": "RDINP V3-B0 raw evidence manifest byte verifier",
        "version": "evidence-manifest-check-v2",
        "status": "PASS" if not failures else "FAIL",
        "valid": not failures,
        "testsRun": result.testsRun,
        "failureCount": len(result.failures),
        "errorCount": len(result.errors),
        "skipCount": len(result.skipped),
        "failures": failures,
        "skips": skips,
        "scope": "Synthetic fixtures only: manifest schema, safe portable paths, exact tree membership, externally bound manifest bytes, and evidence byte counts/SHA-256. No host evidence, protocol semantics, timing statistics, or qualification is evaluated.",
        "hostEvidenceQualified": False,
        "exactEvidenceFilesVerified": False,
        "inputs": {
            "schema": SCHEMA_PATH.name,
            "schemaSha256": sha256_file(SCHEMA_PATH),
            "verifier": "verify_rdinp_v3b0_timing_evidence_manifest.py",
            "verifierSha256": sha256_file(ROOT / "verify_rdinp_v3b0_timing_evidence_manifest.py"),
            "testSha256": sha256_file(Path(__file__).resolve()),
        },
    }
    output.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"valid": snapshot["valid"], "testsRun": snapshot["testsRun"],
                      "failureCount": snapshot["failureCount"], "errorCount": snapshot["errorCount"],
                      "skipCount": snapshot["skipCount"], "hostEvidenceQualified": False,
                      "result": str(output)}, sort_keys=True))
    return 0 if snapshot["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
