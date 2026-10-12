#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import pathlib
import sys


ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
manifest_path = ROOT / "study-manifest.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
errors = []
expected = set(record["path"] for record in manifest["files"])
for record in manifest["files"]:
    path = ROOT / record["path"]
    if not path.is_file():
        errors.append("missing:" + record["path"])
        continue
    payload = path.read_bytes()
    if len(payload) != record["bytes"]:
        errors.append("bytes:" + record["path"])
    if hashlib.sha256(payload).hexdigest() != record["sha256"]:
        errors.append("sha256:" + record["path"])

actual = set()
for path in ROOT.rglob("*"):
    if not path.is_file():
        continue
    relative = path.relative_to(ROOT)
    if (path == manifest_path or "__pycache__" in relative.parts or path.suffix == ".pyc" or
            "data" in relative.parts or "analysis" in relative.parts or
            path.name.endswith(".tar.gz") or path.name.endswith(".tar.gz.sha256")):
        continue
    actual.add(relative.as_posix())
for item in sorted(actual - expected):
    errors.append("unexpected:" + item)
for item in sorted(expected - actual):
    if not (ROOT / item).is_file():
        continue
    errors.append("untracked:" + item)

plan = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8-sig"))
if manifest.get("planSha256") != plan.get("planSha256"):
    errors.append("plan-sha256")
result = {"checked": len(manifest["files"]), "errors": errors, "valid": not errors}
print(json.dumps(result, sort_keys=True))
sys.exit(0 if not errors else 1)

