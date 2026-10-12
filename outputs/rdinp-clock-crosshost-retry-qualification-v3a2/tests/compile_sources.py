#!/usr/bin/env python3
from __future__ import print_function

import pathlib
import sys


ROOT = pathlib.Path(__file__).resolve().parents[1]
paths = sorted(
    list(ROOT.glob("*.py")) +
    list((ROOT / "common").glob("*.py")) +
    list((ROOT / "tests").glob("*.py")))
for path in paths:
    source = path.read_text(encoding="utf-8")
    compile(source, str(path), "exec")
print("compiled=%d" % len(paths))
sys.exit(0)
