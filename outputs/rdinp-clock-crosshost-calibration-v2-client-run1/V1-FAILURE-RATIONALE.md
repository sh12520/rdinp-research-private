# V1 cross-host failure and V2 design decision

The first Windows-to-Ubuntu calibration run sent 25 UDP probes once each.
The Windows client received 21 responses and timed out sequences 3, 11, 22
and 23.  The Ubuntu server recorded exactly the same 21 sequences under probe
ID `clock-8751687c57dd474ab5f50e1793432131`.

This cross-layer identity match supports the narrow conclusion that all four
observed failures were request-path losses in that run.  No response-path loss
was observed for the 21 requests that reached the server.  The observed probe
failure proportion was 4/25 (16%); this is a descriptive result from one run,
not an estimate of a stationary packet-loss probability.

The V1 server had no receive deadline and waited for 25 requests forever when
only 21 arrived.  The client wrapper also printed `COMPLETE` after the Python
probe returned exit code 1.  V2 therefore adds bounded two-direction retries,
server deadlines, a finish handshake, cross-layer attempt identities, and
unambiguous process exit propagation.

The V1 server evidence archive was reported as 3,347 bytes with SHA-256
`96369f9dd22a85286fe835fe05a94d1d9e9ee50dde308bb91bed287e27fb1093`.
The raw archive must be retained alongside the research evidence; its hash
sidecar alone is not a substitute for the archive.
