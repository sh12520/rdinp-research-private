# D4 peer-visible collision candidate — v1

Status: local, non-binding candidate for the user-confirmed drafting baseline.
This is neither an owner decision nor a protocol freeze. Production messages,
schemas, enums, endpoint code, and archived evidence are unchanged.

## Scope

The candidate chooses no new `B0_PROBE_REJECT` message. A server-side
`PROBE_ATTEMPT_CONTENT_COLLISION` is conveyed through the existing
`B0_TRIAL_FINISH_ACK` candidate schema. The client confirms that common reason
only when the closed ACK schema, immutable FINISH request ID, sent response
attempt, and local strict-before-deadline check all pass.

The observer keeps two distinct facts:

- timely correlated ACK: local and peer-visible failure reason are both
  `PROBE_ATTEMPT_CONTENT_COLLISION`;
- missing or not-timely ACK: the local result is
  `PEER_OUTCOME_UNCONFIRMED`; no bilateral/common-reason claim is made. A
  later matching ACK is retained as evidence but cannot rewrite the already
  latched local deadline outcome in this candidate.

For a repeated FINISH operation, `responseToAttempt` may differ only when that
attempt was actually sent. All semantic ACK fields remain identical. A changed
semantic terminal is an evidence-integrity failure and never overwrites the
first observed terminal.

## Local test

Run with Python 3 and `jsonschema` installed:

```text
python -B -m unittest discover -s outputs/rdinp-v3b0-d4-peer-ack-candidate-v1 -v
```

The tests include two composed traces against the existing local PROBE/FINISH
server model: timely correlated collision ACK and lost-then-late ACK. They are
finite in-memory reference checks. They do not exercise UDP, process scheduling,
durable storage, a Linux/Windows implementation, or a real host/network.
Candidate timeout values in tests are abstract ticks, not a qualified duration.

## Still open

The owner must decide whether this is the intended peer-visible contract and
whether a timed-out client may later record a peer decision as diagnostic
evidence without changing its terminal classification. D11 timing/linearizing
endpoint choices and all host qualification remain unresolved. Do not port
this candidate to production before those decisions and cross-implementation
checks.
