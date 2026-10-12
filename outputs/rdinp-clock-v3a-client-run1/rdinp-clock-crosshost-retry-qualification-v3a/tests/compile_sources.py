#!/usr/bin/env python3
from __future__ import print_function

import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
paths = [
    ROOT / "common" / "plan.py",
    ROOT / "common" / "hash_ledger.py",
    ROOT / "common" / "qualification_server.py",
    ROOT / "common" / "loss_relay.py",
    ROOT / "common" / "qualification_client.py",
    ROOT / "analyze_qualification.py",
    ROOT / "build_plan.py",
    ROOT / "build_manifest.py",
    ROOT / "verify_manifest.py",
    ROOT / "tests" / "test_v3a.py",
    ROOT / "tests" / "run_loopback_smoke.py",
]
for path in paths:
    source = path.read_text(encoding="utf-8")
    compile(source, str(path), "exec")
print("compiled=%d" % len(paths))
sys.exit(0)

