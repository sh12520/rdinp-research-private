#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            value.update(block)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest = json.loads((root / "study-manifest.json").read_text(encoding="utf-8"))
    errors = []
    for item in manifest.get("files", []):
        path = root / item["path"]
        if not path.is_file():
            errors.append("missing:" + item["path"])
            continue
        if path.stat().st_size != item["bytes"]:
            errors.append("size:" + item["path"])
        if digest(path) != item["sha256"]:
            errors.append("sha256:" + item["path"])
    result = {"checked": len(manifest.get("files", [])), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
