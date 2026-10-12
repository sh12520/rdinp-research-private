import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path


def sha256(path):
    value = hashlib.sha256()
    value.update(path.read_bytes())
    return value.hexdigest()


def load_module(path):
    spec = importlib.util.spec_from_file_location("day58_original_validator", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compatible_parse_tcpdump(path, errors):
    if not path.is_file():
        errors.append("missing:{}".format(path.name))
        return {"captured": None, "received": None, "dropped": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    result = {}
    for key, pattern in (
        ("captured", r"(\d+) packets? captured"),
        ("received", r"(\d+) packets? received by filter"),
        ("dropped", r"(\d+) packets? dropped by kernel"),
    ):
        match = re.search(pattern, text)
        result[key] = int(match.group(1)) if match else None
        if match is None:
            errors.append("{}:missing-{}-counter".format(path.name, key))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    evidence_root = Path(args.evidence_root).resolve()
    output = Path(args.output).resolve()
    source = evidence_root / "validate_matrix.py"
    validator = load_module(source)
    validator.parse_tcpdump = compatible_parse_tcpdump
    result = validator.validate_matrix(evidence_root / "data" / "kernel-matrix")
    result["offlineCorrection"] = {
        "scope": "tcpdump grammar only",
        "change": "accept both 'packet' and 'packets' for captured, received and dropped counters",
        "originalValidatorSha256": sha256(source),
        "originalEvidenceModified": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "expectedTrials": result["expectedTrials"],
        "observedTrials": result["observedTrials"],
        "gates": result["gates"],
        "errorGroups": len(result["errors"]),
        "valid": result["valid"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
