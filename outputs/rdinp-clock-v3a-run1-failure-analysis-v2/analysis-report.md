# V3-A run 1 failure analysis

## Analysis question

Why did the server reject `V3A-RESPONSE_DROP_1-R2` after the Windows client
completed all 25 logical samples with target attempt 2?

## Evidence-backed finding

The confirmatory run is invalid, and the failure is uniquely localized to one
client-to-relay ingress gap before the application relay. The Windows ledger
contains sequence 13, attempt 1 for the failed trial, while the relay, server
receive, server response and relay response ledgers do not. The exact missing identity is
`(studyRunId, V3A-RESPONSE_DROP_1-R2, probeId, 13, 1)`.

The preregistered scenario required that request to reach the relay and server,
after which the relay would drop response attempt 1. Instead, the request has a
send record at the client but no ingress record at the relay, so the relay could
not apply the response-side injection. Attempt 2 succeeded, so the retry mechanism
recovered at the client, but the server correctly rejected the finish because
its exact expected request/response key set contained 26 identities and it
observed 25.

## Integrity and scope

- Both transferred archives match their SHA-256 sidecars.
- All five hash-chained ledgers validate with zero chain errors.
- Client, relay and server share the same run ID, plan digest and package
  manifest digest.
- The client finish payload hash equals the server-received finish payload hash;
  the rejection was not caused by finish-message corruption.
- All identities shared by adjacent request/response layers have matching
  payload-hash multisets; the gap was not concealed payload corruption.
- Nine trials were accepted; trial 10 was recorded but rejected; trials 11–24
  were never executed.

## Decision

Do not count or combine this run as V3-A qualification, and do not rerun the
unchanged package as though the failure were random noise. The evidence shows a
design-level confound: the client-to-relay segment can produce an uncontrolled
ingress gap before the application relay, while the current confirmatory oracle
requires the injected trajectory to be
the only loss trajectory.

This run is therefore inconclusive for protocol qualification; it is not a
protocol-conformance failure. Application-layer evidence cannot distinguish a
client kernel/NIC, intervening network, Ubuntu receive path, or socket-delivery
cause.

The next package must preregister how uncontrolled ingress gaps are handled. A
defensible revision should retain the exact injected-loss gate as a separate
instrument-fidelity result, but qualify retry safety from the reconstructed *actual*
request/response trace: success for traces satisfying the observed `B<=2`
assumption, and deterministic fail-closed behavior for traces exceeding it.
This changes the scientific oracle rather than weakening it post hoc.

## Limits

This is one stopped run, not a population estimate of packet-loss probability.
The observed `1/265` client-to-relay ingress-gap fraction is descriptive only.
No hypothesis test, confidence interval or effect-size comparison is justified.
