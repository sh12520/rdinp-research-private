# Research question

## Main question

Under bounded one-way delay, bounded timestamp error and bounded relative
oscillator drift, what certificate fields and consumption rule are sufficient
for two hosts to translate a 6-second V3-B negotiation deadline without
silently reusing an expired, reboot-stale, substituted or under-scoped clock
claim?

## Operational hypotheses

H1. If the certified offset interval plus the worst-case drift accumulated over
the full certificate lifetime remains within 100 ms, both endpoint boot
identities are unchanged, and at least 8 seconds remain on both local monotonic
expiry anchors, the certificate is composable with the 6-second V3-B trial.

H2. A certificate that is chronologically unexpired but has less than 8 seconds
remaining is not composable with V3-B and must be rejected before any resource
effect.

H3. Binding the certificate to both boot identities, trial, V3-B plan hash, a
fresh server challenge, the study run, an approved implementation-qualification
report, exact issuer/verifier builds and the evidence digest makes replay or
cross-run substitution detectable by the deterministic consumer.

H4. Clock V2 evidence cannot satisfy the V3-B0 contract because it lacks formal
qualification, dual boot/monotonic anchors and sufficient remaining lifetime.

## Falsification conditions

The contract is falsified if any frozen rejection case is accepted, any frozen
acceptance boundary case is rejected, the consumer depends on cross-host
comparison of raw monotonic values, or a certificate can survive a boot/run/
trial/plan/nonce/build/report/evidence substitution.
