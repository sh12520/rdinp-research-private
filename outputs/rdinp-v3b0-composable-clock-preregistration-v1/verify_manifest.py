#!/usr/bin/env python3
"""Verify all listed files and reject untracked package source."""

from __future__ import print_function

import hashlib
import json
import sys
from pathlib import Path


EXCLUDED_NAMES = {"study-manifest.json"}
EXCLUDED_PARTS = {"__pycache__", "data"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    manifest = json.loads((root / "study-manifest.json").read_text(encoding="utf-8"))
    errors = []
    listed = set()
    for entry in manifest.get("files", []):
        relative = entry["path"]
        listed.add(relative)
        path = root / relative
        if not path.is_file():
            errors.append("missing:%s" % relative)
            continue
        if path.stat().st_size != entry["bytes"]:
            errors.append("bytes:%s" % relative)
        if sha256(path) != entry["sha256"]:
            errors.append("sha256:%s" % relative)
    actual = set()
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if not path.is_file() or path.name in EXCLUDED_NAMES or any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        actual.add(relative.as_posix())
    for relative in sorted(actual - listed):
        errors.append("untracked:%s" % relative)
    for relative in sorted(listed - actual):
        if (root / relative).is_file():
            errors.append("unexpected-listing:%s" % relative)
    if manifest.get("formalNetworkRunAuthorized") is not False:
        errors.append("formal-network-run-authorized")
    if manifest.get("v3bCompositionRunAuthorized") is not False:
        errors.append("v3b-composition-run-authorized")
    result = {"checked": len(listed), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
