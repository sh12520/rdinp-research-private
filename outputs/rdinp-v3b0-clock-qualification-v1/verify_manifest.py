#!/usr/bin/env python3
"""Verify the qualification package source manifest and reject drift."""

from __future__ import print_function

import hashlib
import json
import sys
from pathlib import Path

from build_manifest import EXCLUDED_NAMES, EXCLUDED_PARTS, included


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    manifest_path = root / "study-manifest.json"
    errors = []
    if not manifest_path.is_file():
        print(json.dumps({"checked": 0, "errors": ["missing:study-manifest.json"],
                          "valid": False}, sort_keys=True))
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    listed = set()
    for entry in manifest.get("files", []):
        relative = entry.get("path")
        if not isinstance(relative, str) or relative in listed:
            errors.append("duplicate-or-invalid-path:%s" % relative)
            continue
        listed.add(relative)
        path = root / relative
        if not path.is_file():
            errors.append("missing:%s" % relative)
            continue
        if path.stat().st_size != entry.get("bytes"):
            errors.append("bytes:%s" % relative)
        if sha256(path) != entry.get("sha256"):
            errors.append("sha256:%s" % relative)
    actual = set()
    for path in root.rglob("*"):
        if included(root, path):
            actual.add(path.relative_to(root).as_posix())
    for relative in sorted(actual - listed):
        errors.append("untracked:%s" % relative)
    for relative in sorted(listed - actual):
        if (root / relative).is_file():
            errors.append("unexpected-listing:%s" % relative)
    plan_path = root / "qualification-plan.json"
    if plan_path.is_file():
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        for name in ("qualificationPlanSha256", "v3bCompositionPlanSha256",
                     "issuerBuildSha256", "verifierBuildSha256",
                     "instrumentBuildSha256"):
            plan_name = "planSha256" if name == "qualificationPlanSha256" else name
            if manifest.get(name) != plan.get(plan_name):
                errors.append("manifest-plan-binding:%s" % name)
    else:
        errors.append("missing:qualification-plan.json")
    if manifest.get("formalNetworkQualificationRunAuthorized") is not True:
        errors.append("qualification-run-not-authorized")
    if manifest.get("v3bCompositionRunAuthorized") is not False:
        errors.append("v3b-composition-run-authorized")
    if manifest.get("qualificationCertificateEmission") != "CANDIDATE_ONLY":
        errors.append("candidate-only-emission-missing")
    result = {"checked": len(listed), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
