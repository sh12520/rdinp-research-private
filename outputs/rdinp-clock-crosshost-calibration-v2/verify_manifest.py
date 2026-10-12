#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import pathlib
import sys


root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
manifest = json.loads((root / "study-manifest.json").read_text(encoding="utf-8"))
errors = []
expected = set(record["path"] for record in manifest["files"])
for record in manifest["files"]:
    path = root / record["path"]
    if not path.is_file():
        errors.append("missing:" + record["path"])
    elif len(path.read_bytes()) != record["bytes"]:
        errors.append("bytes:" + record["path"])
    elif hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
        errors.append("sha256:" + record["path"])
actual = set()
for path in root.rglob("*"):
    if not path.is_file():
        continue
    relative = path.relative_to(root)
    if (path.name == "study-manifest.json" or "__pycache__" in relative.parts or
            path.suffix == ".pyc" or "data" in relative.parts or
            path.name.endswith(".tar.gz")):
        continue
    actual.add(relative.as_posix())
for item in sorted(actual - expected):
    errors.append("unexpected:" + item)
result = {"checked": len(manifest["files"]), "errors": errors, "valid": not errors}
print(json.dumps(result, sort_keys=True))
sys.exit(0 if not errors else 1)
