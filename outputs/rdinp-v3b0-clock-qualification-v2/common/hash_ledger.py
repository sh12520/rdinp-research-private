#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import os


ZERO_HASH = "0" * 64
CANONICALIZATION_ID = "RDINP-CJSON-1"


def reject_nonfinite(value):
    raise ValueError("non-finite JSON number: " + value)


def canonical_bytes(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


class HashLedger(object):
    def __init__(self, path):
        self.path = path
        if path.exists():
            raise ValueError("refusing to overwrite ledger " + str(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = path.open("w", encoding="utf-8", newline="\n")
        self.index = 0
        self.previous_hash = ZERO_HASH

    def append(self, document):
        record = dict(document)
        record["recordIndex"] = self.index
        record["previousHash"] = self.previous_hash
        record["canonicalizationId"] = CANONICALIZATION_ID
        record_hash = sha256_bytes(canonical_bytes(record))
        record["recordHash"] = record_hash
        self.handle.write(canonical_bytes(record).decode("utf-8") + "\n")
        self.handle.flush()
        self.index += 1
        self.previous_hash = record_hash
        return record

    def close(self):
        if not self.handle.closed:
            self.handle.flush()
            os.fsync(self.handle.fileno())
            self.handle.close()

    @property
    def chain_head(self):
        return self.previous_hash


def read_and_verify(path):
    records = []
    errors = []
    previous = ZERO_HASH
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line, parse_constant=reject_nonfinite)
        except ValueError as exc:
            errors.append("json:%d:%s" % (line_number, str(exc)))
            continue
        if not isinstance(record, dict):
            errors.append("record-not-object:%d" % line_number)
            continue
        if line != canonical_bytes(record).decode("utf-8"):
            errors.append("noncanonical-line:%d" % line_number)
        observed = record.get("recordHash")
        material = dict(record)
        material.pop("recordHash", None)
        expected = sha256_bytes(canonical_bytes(material))
        if record.get("recordIndex") != len(records):
            errors.append("index:%d" % len(records))
        if record.get("previousHash") != previous:
            errors.append("previous-hash:%d" % len(records))
        if record.get("canonicalizationId") != CANONICALIZATION_ID:
            errors.append("canonicalization:%d" % len(records))
        if observed != expected:
            errors.append("record-hash:%d" % len(records))
        previous = observed or ZERO_HASH
        records.append(record)
    return records, errors, previous
