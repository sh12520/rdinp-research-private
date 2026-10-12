# Calibration package local smoke report

Date: 2026-09-20

Result: **implementation PASS; not cross-host evidence**.

- Linux-path server wrapper accepted and logged exactly 25 UDP probes.
- Independent Windows-path client wrapper collected 25/25 responses.
- Server/client identities and sample counts matched.
- Offline calibration analysis completed with `errors=[]`.
- Loose calibration certificate was valid.
- Observed loopback RTT: 0.325632–0.783616 ms, median 0.443136 ms.
- Observed certificate bound at expiry: 2.268704 ms.

Both processes ran on the same Windows host. These values only verify package
plumbing and must not be cited as cross-host timing evidence or used to freeze
the formal Profile.

