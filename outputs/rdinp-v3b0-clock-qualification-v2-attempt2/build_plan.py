#!/usr/bin/env python3
from __future__ import print_function

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "common"))

from plan import build_frozen_plan, validate_plan


def main():
    target = ROOT / "qualification-plan.json"
    if target.exists():
        raise SystemExit("refusing to overwrite qualification plan")
    document = build_frozen_plan(ROOT)
    errors = validate_plan(document, ROOT)
    if errors:
        raise SystemExit("generated invalid plan: " + ",".join(errors))
    target.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"planSha256": document["planSha256"],
                      "trials": document["trialCount"],
                      "liveObservations": document["liveObservationCount"],
                      "valid": True}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
