# RDINP cross-host bounded-retry clock calibration V2

This package measures a bounded pairwise clock-offset interval between a
Windows client and an Ubuntu server over UDP.  It is the direct successor to
calibration V1, whose first cross-host run lost request sequences 3, 11, 22
and 23 and left the server waiting without a deadline.

V2 adds four fail-closed mechanisms:

1. a preregistered consecutive-loss bound `B=2`;
2. `(B+1)^2 = 9` attempts for every request/response transaction;
3. exact-attempt idempotency and a bounded finish handshake;
4. client, ready, session and finish-linger deadlines with explicit success
   and failure markers.

The package uses UDP port 46061 and requires no administrator privileges.  It
is calibration evidence, not a formal clock qualification.  See `RUNBOOK.md`
and `BOUNDED-RETRY-DERIVATION.md` before running it.
