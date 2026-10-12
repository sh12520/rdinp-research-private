# Day60 B2: UDP + SQLite candidate runtime

This directory contains actual UDP endpoints and a transactional SQLite ledger.
`loopback_matrix.py` tests them through an independent userspace UDP relay with
an initial burst of request/response losses and a nominal 5 ms delay each way.
It uses all 72 factor rows from the preserved Day60 matrix. Runtime timing comes
from `timing.py`, not the old matrix's deadline fields.

## Correction before kernel deployment

The original `90+50B ms` terminal deadline omitted INTENT replay, COMMIT and
COMMIT replay. `timing.counterexamples()` demonstrates three legal first-stage
trajectories that miss that deadline during the following exchanges. The B1
reference assigned `terminalAtOrBeforeMs` from the plan without modelling the
elapsed time; its result is a semantic check, not a timing validation.

The candidate contract keeps the first response guard `G=70+50B ms` and budgets
70 ms per clean subsequent exchange, including send/receive dispatch. The
uniform final deadline is `G+3*70+20=300+50B ms`. The resource lease expires at
`G+140 ms`, with release recorded by `G+160 ms`; cached COMMIT receipts remain
readable after the lease because committed resources do not expire.

The 30 ms base exchange term includes round-trip network delay and server
service. These are declared assumptions to measure on the server; the desktop
test does not certify them. A 70 ms exchange timeout is not evidence of a
particular physical cause. B+1 client reason is therefore
`NO_CONFIRMED_INTENT_RESPONSE` rather than claiming it diagnosed packet loss.

## Explicit scope

- Single resource server, one atomic two-dimensional vector per negotiation.
- Epoch reduction limits admission of new requests, not protected physical capacity.
- Initial burst losses only; all post-intent exchanges are assumed clean.
- Shared host monotonic clock, including Linux namespaces. Unsynchronized hosts
  and restart across a host reboot are outside this candidate contract.
- Cached replies are durable and idempotent. Replays produce transport logs,
  without another database write/fsync.
- If COMMIT might have taken effect but its receipt is unconfirmed, the client
  reports `UNCONFIRMED_OR_LOCAL_FAILURE`; it must not claim resource rejection.
- Client/server threads communicate through real UDP sockets and a relay.
  Linux multi-process namespace and kernel capture verification remain separate.

## Run on a normal host with UDP permission

From this directory:

```bash
python3 -B test_ledger.py
python3 -B loopback_matrix.py --output /absolute/path/to/a/new-empty-name
```

The output path must not exist. Each trial saves client, server and relay
messages, validation results and its SQLite database. Raw data is retained when
validation fails. The matrix continues across semantic failures to report all
rows, but does not retry any row. A runtime exception terminates the run and
preserves completed rows.

`relayWireWeight` counts 1 for each dropped datagram and 2 for each forwarded
datagram to predict the router PCAP shape. It is not a measured PCAP count.
Only future tcpdump evidence may be called captured packets.

`candidate-plan.json` versions the timing/reason changes while preserving the
original plan hash. No Day60 privileged matrix is authorized by a local PASS.
