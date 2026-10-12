#!/usr/bin/env python3
"""Build the closed source manifest for the V3-B0 design package."""

from __future__ import print_function

import hashlib
import json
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
    root = Path(__file__).resolve().parent
    files = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or path.name in EXCLUDED_NAMES or any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        files.append({"path": relative.as_posix(), "bytes": path.stat().st_size, "sha256": sha256(path)})
    plan = json.loads((root / "v3b0-clock-plan.json").read_text(encoding="utf-8"))
    manifest = {
        "study": plan["study"],
        "version": plan["version"],
        "planSha256": plan["planSha256"],
        "formalNetworkRunAuthorized": False,
        "v3bCompositionRunAuthorized": False,
        "files": files,
    }
    (root / "study-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "planSha256": plan["planSha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
