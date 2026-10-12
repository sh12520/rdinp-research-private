import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "study-manifest.json"


def digest(path):
    value = hashlib.sha256()
    value.update(path.read_bytes())
    return value.hexdigest()


def main():
    files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT or "__pycache__" in path.parts or "data" in path.parts:
            continue
        files.append({"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": digest(path)})
    result = {"study": "RDINP v3 initial-burst injector calibration v2", "artifactVersion": "v3-calibration-v2", "expectedTrials": 24, "runtimeProject": "/home/apple/rdinp-day58-v3-calibration-v2", "files": files}
    OUTPUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(files), "output": str(OUTPUT)}, sort_keys=True))


if __name__ == "__main__":
    main()
