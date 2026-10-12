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
    manifest_path = root / "study-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = []
    for item in manifest.get("files", []):
        path = root / item["path"]
        if not path.is_file():
            errors.append("missing:{}".format(item["path"]))
            continue
        size = path.stat().st_size
        actual = digest(path)
        if size != item["bytes"]:
            errors.append("size:{}:expected={}:actual={}".format(item["path"], item["bytes"], size))
        if actual != item["sha256"]:
            errors.append("sha256:{}:expected={}:actual={}".format(item["path"], item["sha256"], actual))
    result = {"checked": len(manifest.get("files", [])), "errors": errors, "valid": not errors}
    print(json.dumps(result, sort_keys=True))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
