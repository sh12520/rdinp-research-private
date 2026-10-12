#!/usr/bin/env python3
"""Verify a V3-B0 evidence manifest and exact raw-file byte identities.

This checks packaging integrity only. It does not parse protocol semantics,
recompute timing claims, or qualify a host, clock, or network.
"""
from __future__ import print_function

import argparse
import datetime
import hashlib
import json
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path


MANIFEST_NAME = "evidence-manifest.json"
MANIFEST_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
MANIFEST_VERSION = "rdinp-v3b0-timing-evidence-manifest-v1"
STUDY = "RDINP V3-B0 cross-host composable clock implementation qualification"
PROTOCOL_VERSION = "v3b0q-qualification-v3"
SOURCE_BINDING_KEYS = (
    "sourcePackageSha256",
    "preregistrationSha256",
    "timingProfileSha256",
    "timingProfileSchemaSha256",
    "operationInventorySha256",
)
FILE_ROLES = {
    "client_event_log", "server_event_log", "relay_event_log", "packet_capture",
    "capture_summary", "host_clock_metadata", "host_environment", "run_summary",
    "certificate", "protocol_trace", "other_raw_evidence",
}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
UTC_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z$")
WINDOWS_DEVICE_NAMES = set(
    ["CON", "PRN", "AUX", "NUL"] +
    ["COM%d" % value for value in range(1, 10)] +
    ["LPT%d" % value for value in range(1, 10)]
)


class ManifestError(ValueError):
    pass


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(str(path), "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError("duplicate JSON object key: %s" % key)
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ManifestError("non-standard JSON constant: %s" % value)


def _portable_relative_path(value):
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise ManifestError("file path must be a non-empty string of at most 1024 characters")
    if value != unicodedata.normalize("NFC", value):
        raise ManifestError("file path must use Unicode NFC normalization: %r" % value)
    if value.startswith("/") or "\\" in value or ":" in value:
        raise ManifestError("file path must be a portable relative POSIX path: %r" % value)
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ManifestError("file path contains a control character")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ManifestError("file path contains an empty, dot, or parent component: %r" % value)
    for part in parts:
        if part.endswith((".", " ")):
            raise ManifestError("file path component has a Windows-ambiguous suffix: %r" % part)
        stem = part.split(".", 1)[0].upper()
        if stem in WINDOWS_DEVICE_NAMES:
            raise ManifestError("file path contains a reserved Windows device name: %r" % part)
    if value.casefold() == MANIFEST_NAME.casefold():
        raise ManifestError("manifest must not list itself")
    return parts


def _strict_manifest_structure(document):
    required = {
        "$schema", "manifestVersion", "study", "protocolVersion", "studyRunId",
        "attemptOrdinal", "createdAtUtc", "sourceBindings", "files",
    }
    if not isinstance(document, dict) or set(document) != required:
        raise ManifestError("manifest root keys must exactly match schema v1")
    if document["$schema"] != MANIFEST_SCHEMA:
        raise ManifestError("unexpected JSON Schema identifier")
    if document["manifestVersion"] != MANIFEST_VERSION:
        raise ManifestError("unsupported manifestVersion")
    if document["study"] != STUDY or document["protocolVersion"] != PROTOCOL_VERSION:
        raise ManifestError("study/protocol identity mismatch")
    if not isinstance(document["studyRunId"], str) or not RUN_ID_RE.match(document["studyRunId"]):
        raise ManifestError("invalid studyRunId")
    ordinal = document["attemptOrdinal"]
    if not isinstance(ordinal, int) or isinstance(ordinal, bool) or ordinal < 1:
        raise ManifestError("attemptOrdinal must be an integer >= 1")
    if not isinstance(document["createdAtUtc"], str) or not UTC_RE.match(document["createdAtUtc"]):
        raise ManifestError("createdAtUtc must be canonical RFC3339 UTC ending in Z")
    timestamp_without_fraction = document["createdAtUtc"].rstrip("Z").split(".", 1)[0]
    try:
        datetime.datetime.strptime(timestamp_without_fraction, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        raise ManifestError("createdAtUtc contains an invalid calendar/time value")

    bindings = document["sourceBindings"]
    if not isinstance(bindings, dict) or set(bindings) != set(SOURCE_BINDING_KEYS):
        raise ManifestError("sourceBindings keys must exactly match schema v1")
    for name, digest in bindings.items():
        if not isinstance(digest, str) or not SHA256_RE.match(digest):
            raise ManifestError("source binding %s is not lowercase SHA-256" % name)

    files = document["files"]
    if not isinstance(files, list) or not files:
        raise ManifestError("files must be a non-empty array")
    listed_paths = []
    normalized_paths = set()
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            raise ManifestError("files[%d] must be an object" % index)
        keys = set(item)
        if keys not in (set(("path", "role", "bytes", "sha256")),
                        set(("path", "role", "bytes", "sha256", "trialId"))):
            raise ManifestError("files[%d] keys do not match schema v1" % index)
        path_value = item["path"]
        _portable_relative_path(path_value)
        folded = path_value.casefold()
        if folded in normalized_paths:
            raise ManifestError("duplicate/case-colliding evidence path: %s" % path_value)
        normalized_paths.add(folded)
        listed_paths.append(path_value)
        if item["role"] not in FILE_ROLES:
            raise ManifestError("unsupported role for %s" % path_value)
        byte_count = item["bytes"]
        if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
            raise ManifestError("bytes for %s must be an integer >= 0" % path_value)
        if not isinstance(item["sha256"], str) or not SHA256_RE.match(item["sha256"]):
            raise ManifestError("sha256 for %s is invalid" % path_value)
        if "trialId" in item and (not isinstance(item["trialId"], str) or
                                  not item["trialId"] or len(item["trialId"]) > 160):
            raise ManifestError("trialId for %s is invalid" % path_value)
    if listed_paths != sorted(listed_paths):
        raise ManifestError("files must be sorted lexicographically by canonical path")


def _is_reparse_or_symlink(path, st=None):
    st = st or os.lstat(str(path))
    if stat.S_ISLNK(st.st_mode):
        return True
    file_attributes = getattr(st, "st_file_attributes", 0)
    return bool(file_attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT on Windows


def _enumerate_regular_files(root):
    found = set()
    errors = []

    def descend(directory, prefix):
        try:
            entries = list(os.scandir(str(directory)))
        except OSError as error:
            errors.append("cannot enumerate %s: %s" % (prefix or ".", error))
            return
        for entry in entries:
            relative = (prefix + "/" if prefix else "") + entry.name
            entry_path = Path(entry.path)
            try:
                st = os.lstat(str(entry_path))
                if _is_reparse_or_symlink(entry_path, st):
                    errors.append("symlink/reparse point is forbidden: %s" % relative)
                elif stat.S_ISDIR(st.st_mode):
                    descend(entry_path, relative)
                elif stat.S_ISREG(st.st_mode):
                    found.add(relative)
                else:
                    errors.append("non-regular evidence object is forbidden: %s" % relative)
            except OSError as error:
                errors.append("cannot inspect %s: %s" % (relative, error))

    descend(root, "")
    found.discard(MANIFEST_NAME)
    return found, errors


def verify_evidence_root(root, expected_manifest_sha256):
    """Return a deterministic verification result; never mutates evidence."""
    errors = []
    root_path = Path(root)
    if not isinstance(expected_manifest_sha256, str) or not SHA256_RE.match(expected_manifest_sha256):
        return _result(False, ["expected manifest SHA-256 is missing or malformed"], None, 0, 0, 0)
    try:
        root_st = os.lstat(str(root_path))
        if _is_reparse_or_symlink(root_path, root_st) or not stat.S_ISDIR(root_st.st_mode):
            return _result(False, ["evidence root must be a real directory, not a symlink/reparse point"], None, 0, 0, 0)
        manifest_path = root_path / MANIFEST_NAME
        manifest_st = os.lstat(str(manifest_path))
        if _is_reparse_or_symlink(manifest_path, manifest_st) or not stat.S_ISREG(manifest_st.st_mode):
            return _result(False, ["manifest must be a regular non-symlink file at root/evidence-manifest.json"], None, 0, 0, 0)
        raw_manifest = manifest_path.read_bytes()
    except OSError as error:
        return _result(False, ["cannot read evidence manifest/root: %s" % error], None, 0, 0, 0)

    manifest_digest = sha256_bytes(raw_manifest)
    if manifest_digest != expected_manifest_sha256:
        errors.append("manifest exact-byte SHA-256 does not match the externally bound digest")
    try:
        document = json.loads(raw_manifest.decode("utf-8"), object_pairs_hook=_unique_object,
                              parse_constant=_reject_json_constant)
        _strict_manifest_structure(document)
        canonical = (json.dumps(document, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        if raw_manifest != canonical:
            raise ManifestError("manifest bytes are not canonical JSON v1")
    except (UnicodeDecodeError, ValueError, TypeError) as error:
        errors.append("invalid manifest: %s" % error)
        return _result(False, errors, manifest_digest, 0, 0, 0)

    declared = {item["path"]: item for item in document["files"]}
    actual, enumeration_errors = _enumerate_regular_files(root_path)
    errors.extend(enumeration_errors)
    missing = sorted(set(declared) - actual)
    unlisted = sorted(actual - set(declared))
    if missing:
        errors.append("declared evidence files are missing: %s" % ", ".join(missing))
    if unlisted:
        errors.append("unlisted files are present in evidence root: %s" % ", ".join(unlisted))

    matched = 0
    root_abs = os.path.abspath(str(root_path))
    for relative in sorted(set(declared) & actual):
        parts = relative.split("/")
        candidate = root_path.joinpath(*parts)
        candidate_abs = os.path.abspath(str(candidate))
        try:
            if os.path.commonpath([os.path.normcase(root_abs), os.path.normcase(candidate_abs)]) != os.path.normcase(root_abs):
                errors.append("resolved path escaped evidence root: %s" % relative)
                continue
            before = os.lstat(str(candidate))
            if _is_reparse_or_symlink(candidate, before) or not stat.S_ISREG(before.st_mode):
                errors.append("listed evidence is not a regular non-symlink file: %s" % relative)
                continue
            digest = sha256_file(candidate)
            after = os.lstat(str(candidate))
            before_signature = (before.st_size, getattr(before, "st_mtime_ns", None), getattr(before, "st_ino", None))
            after_signature = (after.st_size, getattr(after, "st_mtime_ns", None), getattr(after, "st_ino", None))
            if before_signature != after_signature:
                errors.append("evidence changed while being hashed: %s" % relative)
                continue
            item = declared[relative]
            if before.st_size != item["bytes"]:
                errors.append("byte length mismatch for %s: manifest=%d actual=%d" % (relative, item["bytes"], before.st_size))
            if digest != item["sha256"]:
                errors.append("SHA-256 mismatch for %s" % relative)
            if before.st_size == item["bytes"] and digest == item["sha256"]:
                matched += 1
        except (OSError, ValueError) as error:
            errors.append("cannot verify %s: %s" % (relative, error))

    return _result(not errors, errors, manifest_digest, len(declared), len(actual), matched)


def _result(valid, errors, manifest_digest, declared_count, observed_count, matched_count):
    return {
        "valid": bool(valid),
        "errors": errors,
        "manifestSha256": manifest_digest,
        "declaredFiles": declared_count,
        "observedFilesExcludingManifest": observed_count,
        "byteIdentityMatches": matched_count,
        "verificationScope": "BYTE_IDENTITY_ONLY_NO_PROTOCOL_SEMANTICS_NO_TIMING_QUALIFICATION",
        "hostEvidenceQualified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Quiescent evidence directory containing evidence-manifest.json")
    parser.add_argument("--expected-manifest-sha256", required=True,
                        help="Externally bound exact-byte digest from the qualification report")
    args = parser.parse_args()
    result = verify_evidence_root(args.root, args.expected_manifest_sha256)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
