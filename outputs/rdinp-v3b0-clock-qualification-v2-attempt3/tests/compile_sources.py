#!/usr/bin/env python3
from __future__ import print_function

import ast
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    sources = [path for path in root.rglob("*.py")
               if "__pycache__" not in path.parts]
    for path in sources:
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")
        try:
            ast.parse(source, filename=str(path), feature_version=(3, 6))
        except TypeError:
            ast.parse(source, filename=str(path))
    print("compiled=%d" % len(sources))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
