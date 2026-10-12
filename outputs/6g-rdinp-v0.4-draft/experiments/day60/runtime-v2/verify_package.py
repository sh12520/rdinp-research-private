"""Read-only package hash check. Does not create sockets or evidence."""
import hashlib
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent.parent
    manifest = json.loads((root / "package-manifest.json").read_text(encoding="utf-8"))
    errors = []
    for entry in manifest["files"]:
        target = root / entry["path"]
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != entry["sha256"]:
            errors.append(entry["path"])
    print(json.dumps({"checked": len(manifest["files"]), "errors": errors, "valid": not errors}, sort_keys=True))
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
