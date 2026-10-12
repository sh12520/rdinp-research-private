import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    value = hashlib.sha256()
    value.update(path.read_bytes())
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
            errors.append("missing:{}".format(item["path"]))
        elif path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]:
            errors.append("mismatch:{}".format(item["path"]))
    result = {"checked": len(manifest.get("files", [])), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
