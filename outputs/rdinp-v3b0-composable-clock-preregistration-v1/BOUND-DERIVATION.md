# Bound derivation

Let `theta = server_time - client_time`. For a sample with client send `c1`,
server receive `s2`, server send `s3` and client receive `c4`, assume each
one-way delay is in `[0,D]` and each timestamp equation has uncertainty `E`.

The request direction gives:

`s2 - c1 - D - E <= theta <= s2 - c1 + E`.

The response direction gives:

`s3 - c4 - E <= theta <= s3 - c4 + D + E`.

The sample interval is the intersection of those two intervals. Before samples
are intersected, each interval is expanded from its sample time to issuance by
`ceil(ageNs * driftPpb / 1,000,000,000)`. This prevents an old sample from being
treated as though measured at the issue anchors. The certificate interval is
the intersection of all issue-time intervals. An empty interval rejects.

For certificate duration `T=10 s` and relative drift bound `rho=100,000 ppb`, the
worst drift growth is:

`ceil(T * rho / 1,000,000,000) = 1,000,000 ns = 1 ms`.

The expiry bound is therefore `max(|L|,|U|)+1 ms`, and must not exceed 100 ms.

The V3-B fixed deadline is 6 seconds. Requiring 8 seconds of remaining
certificate validity reserves 2 seconds for composition/terminalization guard.
This is a deterministic admission rule; it is not an empirical percentile.

Wall-clock offset and monotonic age are distinct. The certificate never
subtracts the absolute monotonic readings of different hosts because their
origins are unrelated.
