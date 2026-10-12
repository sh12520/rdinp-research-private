# RDINP V3-B0 server Python CJSON vector check

Purpose: independently recalculate the frozen `RDINP-CJSON-1` message vectors using the Linux server's own Python runtime. This is a local serializer/runtime check only; it does not run an experiment, open a network socket, use `sudo`, validate the live endpoint, or qualify clock/network behavior.

## Files and integrity

- `rdinp_v3b0_runtime_vector_check.py` — SHA-256 `9cd79e9e7b3e6f12f70059fe35e02487770949a1d541d6f39c2ec7ca44db01fa`
- `rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors.json` — SHA-256 `17db4869dbb65fb24cbaf85d07c8df3b8130a112a5823117434fc628f3d29d4b`

## Server steps

Upload these two files into a new, empty directory, for example `/home/apple/rdinp-v3b0-wire-check-20260923/`. Do not place them in an existing experiment or evidence directory. Then run as the ordinary user:

```bash
cd /home/apple/rdinp-v3b0-wire-check-20260923
sha256sum rdinp_v3b0_runtime_vector_check.py rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors.json
/usr/bin/python3 --version
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./rdinp_v3b0_runtime_vector_check.py --vectors ./rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors.json
```

Expected result fields:

```text
status=PASS_PYTHON_RUNTIME_CJSON_VECTORS
canonicalization=RDINP-CJSON-1
messageTypeCount=24
instanceCount=35
maxObservedBytes=972
maxObservedTypes=[B0_TRANSFER_CHUNK]
udpPayloadCapBytes=1000
vectorsSha256=17db4869dbb65fb24cbaf85d07c8df3b8130a112a5823117434fc628f3d29d4b
```

If either SHA-256 differs or the checker exits nonzero, stop and preserve the output. Do not modify the checker/vector file or treat a partial result as a pass. A successful run confirms only these fixed vectors under that Python runtime; it does not prove `sendto` lengths in a production endpoint.
