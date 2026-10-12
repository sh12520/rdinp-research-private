# V3-B0 preregistration

## Independent variables

- lifecycle position: issue, one second after issue, exact 8-second remaining
  boundary, one nanosecond beyond that boundary, pre-expiry and expiry;
- binding mutation: client/server boot, challenge, run, trial, plan, approved
  qualification report, issuer/verifier build or evidence;
- semantic mutation: formal qualification, offset, drift, interval, anchor span,
  wall-clock step or old V2 shape.

## Repetitions and outcomes

There are 22 scenarios with three repetitions each, totaling 66 model trials.
The frozen oracle expects 9 accepts and 57 rejects. The primary reason for each
rejection is stored in `v3b0-clock-plan.json`.

## Formal cross-host phase (not yet implemented here)

The later V3-B0 qualification runner must use two physical hosts, a fresh server challenge,
25 bounded-retry samples, `(B+1)^2=9` attempts per round trip for `B=2`, dual
boot identities and local monotonic clocks. It must capture endpoint evidence,
packet evidence and exact attempt identities, then issue the certificate only
after all gates pass.

It qualifies an unchanged issuer/verifier build and publishes a report plus
sidecar hash. The build subsequently mints a fresh certificate per V3-B trial;
the qualification-run candidate certificate itself is not reused.

No run may be silently retried. A failed run is archived. Selection of a later
attempt must follow a preregistered maximum-attempt and first-eligible-run rule.

## Primary gates

1. plan and package identity;
2. cross-host identity;
3. challenge freshness;
4. exact sample/attempt accounting;
5. packet/evidence continuity;
6. interval and drift algebra;
7. dual boot/monotonic anchor integrity;
8. lifecycle matrix result;
9. old V2 rejection;
10. claim-boundary compliance.
