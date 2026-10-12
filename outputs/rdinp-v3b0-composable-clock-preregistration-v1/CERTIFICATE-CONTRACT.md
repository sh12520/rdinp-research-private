# Certificate contract

## Identity and scope

The certificate is scoped by `certificateId`, `profileId`, `studyRunId`,
`trialId`, the frozen V3-B `planSha256`, a fresh 256-bit `challengeNonce`,
endpoint identities, endpoint boot identities, an approved qualification-report
digest, exact issuer/verifier build digests and `evidenceSha256`. Every field is
compared exactly.

`evidenceSha256` detects content substitution. It does not authenticate the
issuer. Authentication and signatures remain a later security layer.

## Two-layer qualification

The long-lived qualification report states which unchanged issuer and verifier
builds passed the formal cross-host matrix. Its digest and both build digests
form an allowlist tuple held by the V3-B consumer. The `formalQualification`
boolean is necessary but never sufficient: a self-asserted boolean with an
unknown report/build tuple rejects.

The already-qualified build then mints a new 10-second certificate after a
fresh server challenge for each V3-B trial. Candidate mode and qualified mode
use the same frozen build; loading an approved report changes runtime mode, not
source bytes.

## Time anchors

The issuer records four local-monotonic anchors:

- client issue and client expiry;
- server issue and server expiry.

Issue wall-clock anchors support wall-step detection. Each expiry minus its
corresponding monotonic issue value must equal 10 seconds. Raw
client and server monotonic values are never compared with one another. Each
endpoint evaluates elapsed/remaining time only in its own monotonic domain.

At V3-B start, both sides must show at least 8 seconds remaining. Equality is
accepted. One nanosecond less is rejected. Expiry is exclusive.

## Bound fields

The certificate carries the wall-clock offset intersection `[L,U]` propagated
from each sample to issuance, a 100,000 ppb maximum relative
drift assumption, a full-lifetime drift allowance and the certified absolute
offset at expiry:

`max(|L|, |U|) + ceil(validForNs * maxRelativeDriftPpb / 1,000,000,000)`.

This result must be no greater than the 100 ms profile maximum. Derived fields
are recomputed by the consumer rather than trusted.

## Fail-closed conditions

Consumption rejects missing fields, wrong protocol/version/type/profile,
missing formal qualification, unknown report/build tuples, binding mismatches, changed boot identities,
future/expired anchors, insufficient remaining lifetime, anchor-span
inconsistency, empty intervals, excessive delay/timestamp/drift/offset bounds,
wall-clock steps and assumption-set changes.

The old V2 certificate fails before resource allocation. Compatibility is an
explicit conversion/qualification problem, never implicit field defaulting.
