#!/usr/bin/env python3
from __future__ import print_function

import hashlib
import json
import pathlib


ROOT = pathlib.Path(__file__).resolve().parent
TARGET = ROOT / "study-manifest.json"
PLAN = json.loads((ROOT / "qualification-plan.json").read_text(encoding="utf-8"))
records = []
for path in sorted(item for item in ROOT.rglob("*") if item.is_file()):
    relative = path.relative_to(ROOT)
    if (path == TARGET or "__pycache__" in relative.parts or path.suffix == ".pyc" or
            "data" in relative.parts or "analysis" in relative.parts or
            path.name.endswith(".tar.gz") or path.name.endswith(".tar.gz.sha256")):
        continue
    payload = path.read_bytes()
    records.append({"path": relative.as_posix(), "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest()})
document = {
    "protocol": "6G-RDINP",
    "study": PLAN["study"],
    "version": PLAN["version"],
    "evidenceClass": PLAN["evidenceClass"],
    "planSha256": PLAN["planSha256"],
    "trialCount": PLAN["trialCount"],
    "sampleTargetPerTrial": PLAN["sampleTargetPerTrial"],
    "burstBound": PLAN["burstBound"],
    "maxAttempts": PLAN["maxAttempts"],
    "attemptTimeoutMs": PLAN["attemptTimeoutMs"],
    "trialDeadlineMs": PLAN["trialDeadlineMs"],
    "matrixDeadlineMs": PLAN["matrixDeadlineMs"],
    "maximumFreshRunAttempts": PLAN["maximumFreshRunAttempts"],
    "runSelectionRule": PLAN["runSelectionRule"],
    "identityComparison": PLAN["identityComparison"],
    "instrumentFidelityRequired": PLAN["instrumentFidelityRequired"],
    "explicitAbortMessage": PLAN["explicitAbortMessage"],
    "externalUdpPort": PLAN["externalUdpPort"],
    "backendUdpPort": PLAN["backendUdpPort"],
    "privilegeRequired": False,
    "formalClockQualification": False,
    "files": records,
}
TARGET.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"files": len(records), "planSha256": PLAN["planSha256"],
                  "valid": True}, sort_keys=True))
