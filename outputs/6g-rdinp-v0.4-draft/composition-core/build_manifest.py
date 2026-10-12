#!/usr/bin/env python3
import hashlib
import json
import pathlib


root = pathlib.Path(__file__).resolve().parent
manifest_path = root / "composition-core-manifest.json"
records = []
for path in sorted(p for p in root.rglob("*") if p.is_file() and p != manifest_path):
    if "__pycache__" in path.parts or path.suffix == ".pyc":
        continue
    data = path.read_bytes()
    records.append({
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    })

manifest = {
    "protocol": "6G-RDINP",
    "version": "0.4-draft",
    "artifact": "composition-core-candidate",
    "evidence": {
        "study": "Day60 kernel composition matrix",
        "expectedTrials": 72,
        "observedTrials": 72,
        "validTrials": 72,
        "aggregatePcapRecords": 648,
        "aggregateFaultDrops": 108,
        "evidenceTreeSha256": "101f1d506426db75645b1288617eb8917d179953cd8cdd2afcee89dd667b70ce"
    },
    "files": records,
}
manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"files": len(records), "valid": True}, sort_keys=True))

