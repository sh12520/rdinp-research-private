"""Child process used to emulate an abrupt process death at a named failpoint."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path


HERE = Path(__file__).resolve().parent
V04_REFERENCE = HERE.parent / "reference"
V03_REFERENCE = HERE.parents[1] / "6g-rdinp-v0.3" / "reference"
sys.path.insert(0, str(V04_REFERENCE))
sys.path.insert(0, str(V03_REFERENCE))

from profile_lifecycle import ProfileRegistry  # noqa: E402
from rdinp_reference import ResponderStore  # noqa: E402


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def abrupt_exit(name: str) -> None:
    print(f"CRASH_AT={name}", flush=True)
    os._exit(97)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=["profile-update", "profile-revoke", "profile-expire", "rdinp-commit"], required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--message", required=True)
    parser.add_argument("--now", required=True)
    parser.add_argument("--failpoint", required=True)
    args = parser.parse_args()

    message = json.loads(Path(args.message).read_text(encoding="utf-8"))
    now = parse_time(args.now)
    if args.kind in {"profile-update", "profile-revoke", "profile-expire"}:
        registry = ProfileRegistry(args.db, failpoint=args.failpoint, crash_hook=abrupt_exit)
        if args.kind == "profile-update":
            registry.handle_update(message, now=now)
        elif args.kind == "profile-revoke":
            registry.handle_revoke(message, now=now)
        else:
            registry.expire_pending(now=now)
    else:
        store = ResponderStore(args.db, failpoint=args.failpoint, crash_hook=abrupt_exit)
        store.handle_commit(message, now=now)

    raise RuntimeError(f"Failpoint was not reached: {args.failpoint}")


if __name__ == "__main__":
    main()
