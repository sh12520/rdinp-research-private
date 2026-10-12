#!/usr/bin/env python3
"""Build the closed source manifest for the V3-B0 qualification package."""

from __future__ import print_function

import hashlib
import json
from pathlib import Path


EXCLUDED_NAMES = {
    "study-manifest.json",
    "rdinp-v3b0-clock-host-evidence.tar.gz",
    "rdinp-v3b0-clock-host-evidence.tar.gz.sha256",
    "rdinp-v3b0-clock-client-evidence.tar.gz",
    "rdinp-v3b0-clock-client-evidence.tar.gz.sha256",
    "rdinp-v3b0-clock-qualification-result.tar.gz",
    "rdinp-v3b0-clock-qualification-result.tar.gz.sha256",
}
EXCLUDED_PARTS = {"__pycache__", "data", "analysis", "trusted"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def included(root, path):
    relative = path.relative_to(root)
    return bool(
        path.is_file() and
        path.name not in EXCLUDED_NAMES and
        not any(part in EXCLUDED_PARTS for part in relative.parts) and
        path.suffix not in (".pyc", ".pyo") and
        not path.name.endswith(".partial"))


def main():
    root = Path(__file__).resolve().parent
    plan = json.loads((root / "qualification-plan.json").read_text(encoding="utf-8"))
    files = []
    for path in sorted(root.rglob("*")):
        if included(root, path):
            relative = path.relative_to(root).as_posix()
            files.append({"path": relative, "bytes": path.stat().st_size,
                          "sha256": sha256(path)})
    manifest = {
        "protocol": plan["protocol"],
        "study": plan["study"],
        "version": plan["version"],
        "qualificationPlanSha256": plan["planSha256"],
        "v3bCompositionPlanSha256": plan["v3bCompositionPlanSha256"],
        "issuerBuildSha256": plan["issuerBuildSha256"],
        "verifierBuildSha256": plan["verifierBuildSha256"],
        "instrumentBuildSha256": plan["instrumentBuildSha256"],
        "formalNetworkQualificationRunAuthorized": True,
        "v3bCompositionRunAuthorized": False,
        "qualificationCertificateEmission": "CANDIDATE_ONLY",
        "files": files,
    }
    target = root / "study-manifest.json"
    target.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    print(json.dumps({"files": len(files),
                      "qualificationPlanSha256": plan["planSha256"]},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
