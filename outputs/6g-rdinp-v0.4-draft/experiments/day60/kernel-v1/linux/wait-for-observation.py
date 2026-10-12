#!/usr/bin/env python3
import argparse
import json
import time


def now_ns():
    return int(time.monotonic() * 1000000000)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("client_json")
    parser.add_argument("--release-deadline-ms", type=int, required=True)
    parser.add_argument("--margin-ms", type=int, default=30)
    args = parser.parse_args()
    with open(args.client_json, "r", encoding="utf-8") as stream:
        client = json.load(stream)
    target = client["startNs"] + (args.release_deadline_ms + args.margin_ms) * 1000000
    hard_limit = now_ns() + 1000000000
    if target > hard_limit:
        raise SystemExit("observation target exceeds one-second local bound")
    while now_ns() < target:
        time.sleep(min(0.005, float(target - now_ns()) / 1000000000.0))
    print(json.dumps({"event": "OBSERVATION_WINDOW_COMPLETE", "targetNs": target, "actualNs": now_ns()}, sort_keys=True))


if __name__ == "__main__":
    main()
