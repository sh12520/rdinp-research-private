# RDINP cross-host clock calibration V1

This package collects 25 four-timestamp UDP probes between the Windows client
and Ubuntu server without sudo. It is a calibration step for selecting a formal
`BOUNDED_OFFSET` Profile; it does not itself make a deterministic guarantee.

The server listens once on UDP port 46060. See `RUNBOOK.md`.

