# Bounded round-trip retry derivation

## Assumptions

For one logical clock sample, assume:

- at most `B` consecutive client-to-server request packets are lost;
- at most `B` consecutive server-to-client response packets are lost;
- every non-lost request and response is delivered within the fixed attempt
  timeout;
- the server responds to every newly delivered `(probeId, sequence, attempt)`;
- exact duplicate attempt identifiers are replayed idempotently;
- endpoints are crash-free and non-Byzantine during the bounded session.

## Why `B+1` attempts are insufficient for a round trip

`B+1` request transmissions guarantee only one delivered request.  The single
response generated for that request may itself be one of up to `B` consecutive
response losses.  A one-way retry bound therefore cannot be reused unchanged
for a two-way request/response transaction.

## Sufficient attempt budget

Every block of `B+1` request transmissions contains at least one delivered
request.  Sending `(B+1)^2` request attempts therefore forces at least `B+1`
delivered requests and hence at least `B+1` response transmissions.  Among
those response transmissions at least one must be delivered.  Thus

```text
A_round_trip = (B + 1)^2
```

is sufficient under the stated assumptions.

For this calibration package, `B=2`, so `A_round_trip=9`.  Eight attempts are
not sufficient: `loss, loss, deliver, loss, loss, deliver, loss, loss` obeys
the request loss bound but produces only two responses, both of which may be
lost while still obeying the response loss bound.

## Deadline derivation

The preregistered client upper budget is:

```text
25 samples * 9 attempts * 250 ms
+ 24 inter-sample gaps * 100 ms
+ 9 finish attempts * 250 ms
= 60.9 s
```

The client absolute deadline is 70 s, leaving 9.1 s of processing guard.  The
server session deadline is 75 s from the first accepted request.  Before the
first request the server has a separate 600 s operator-start window.  After
the first finish message it remains available for 3 s, longer than the full
2.25 s finish retry budget.

## Scope

This derivation guarantees transaction completion only if the loss and delay
assumptions hold.  It does not prove that `B=2`, 100 ms one-way delay, 2 ms
timestamp error, or 100 ppm relative drift hold in a target 6G deployment.
Those assumptions require a separate preregistered qualification matrix.
