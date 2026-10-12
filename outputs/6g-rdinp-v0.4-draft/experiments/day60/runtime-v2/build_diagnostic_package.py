"""Build an allowlisted portable server diagnostic package, no experiment run."""
import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    names = ["timing.py", "ledger.py", "udp_runtime.py", "test_ledger.py",
             "loopback_matrix.py", "verify_package.py", "candidate-plan.json",
             "README.md", "SERVER-DIAGNOSTIC.md"]
    files = {"runtime-v2/" + name: (root / name).read_bytes() for name in names}
    files["matrix-plan.json"] = (root.parent / "matrix-plan.json").read_bytes()
    manifest = {"kind": "DAY60_B2_UNPRIVILEGED_UDP_DIAGNOSTIC", "files": [
        {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in sorted(files.items())]}
    files["package-manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    with args.output.open("xb") as stream:
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for name, data in sorted(files.items()):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o644
                info.mtime = 0
                archive.addfile(info, io.BytesIO(data))
    print(json.dumps({"path": str(args.output.resolve()), "bytes": args.output.stat().st_size,
                      "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest()}, sort_keys=True))


if __name__ == "__main__":
    main()
