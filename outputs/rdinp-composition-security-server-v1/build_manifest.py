#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import pathlib


root = pathlib.Path(__file__).resolve().parent
manifest_path = root / "study-manifest.json"
records = []
for path in sorted(p for p in root.rglob("*") if p.is_file()):
    if path == manifest_path or "__pycache__" in path.parts or path.suffix == ".pyc":
        continue
    if "data" in path.parts:
        continue
    data = path.read_bytes()
    records.append({
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    })
document = {
    "study": "RDINP composition ES256 and wire-size server gate",
    "version": "server-v1",
    "expectedVectors": 14,
    "requiredNodeMajor": 16,
    "privilegeRequired": False,
    "files": records,
}
manifest_path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"files": len(records), "valid": True}, sort_keys=True))

