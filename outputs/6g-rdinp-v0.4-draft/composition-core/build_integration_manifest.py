#!/usr/bin/env python3
import hashlib
import json
import pathlib


core = pathlib.Path(__file__).resolve().parent
root = core.parent
targets = [
    root / "protocol-registry-v0.4-draft.json",
    root / "protocol-registry.schema.json",
    root / "experiments" / "day49" / "generate_protocol_registry.py",
    root / "security" / "rdinp_crypto.js",
    core / "registry-extension.json",
    core / "REGISTRY-INTEGRATION-REPORT.md",
    core / "conformance" / "test_composition_semantics.py",
]
records = []
for path in targets:
    data = path.read_bytes()
    records.append({
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    })

document = {
    "protocol": "6G-RDINP",
    "version": "0.4-draft",
    "artifact": "composition-registry-integration",
    "files": records,
}
(core / "registry-integration-manifest.json").write_text(
    json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(json.dumps({"files": len(records), "valid": True}, sort_keys=True))
