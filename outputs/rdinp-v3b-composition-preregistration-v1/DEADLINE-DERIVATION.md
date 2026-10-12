# Deadline and lease derivation

## Round-trip attempts

For directional consecutive-loss bound `B`, `B+1` request attempts guarantee
only one delivered request. Its response may still be lost. To force `B+1`
response opportunities, the sufficient round-trip budget is:

```text
A = (B + 1)^2
```

For `B=2`, `A=9`. Eight attempts are insufficient for the legal trace
`RRD RRD RR`, where `R` is a request loss and `D` a delivered request whose
response can be one of the two consecutive response losses.

## Trial deadline

V3-B has two critical request/response phases: `INTENT` and `COMMIT`.

```text
2 phases × 9 attempts × 250 ms                 = 4500 ms
bounded resource processing                     =  100 ms
client/server scheduling and dispatch guard      =  400 ms
two clock-translation guards (≤100 ms each)      =  200 ms
terminalization/evidence guard                   =  300 ms
derived worst-case budget                        = 5500 ms
fixed trial deadline                             = 6000 ms
unallocated reserve                              =  500 ms
```

The deadline is a hypothesis to validate, not a universal 6G constant.

## Clock certificate lifetime

At trial start, the certificate must retain at least 8000 ms validity:

```text
6000 ms trial deadline + 2000 ms ingest/start reserve = 8000 ms
```

The old Clock V2 certificate retained only 1000 ms and therefore must be
rejected.

## Resource lease

The server-local reservation lease is 4000 ms. It covers the full worst-case
commit round trip (2250 ms) plus processing, scheduling and clock guards. The
separate 7000 ms release deadline allows the validator to confirm cleanup after
the client terminates at 6000 ms.

The client never compares its monotonic clock directly with the server's. A
future runtime must derive a conservative client cutoff from the certificate
interval and server lease anchor.

