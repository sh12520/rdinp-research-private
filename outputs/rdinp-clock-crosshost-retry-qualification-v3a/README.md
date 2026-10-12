# RDINP V3-A cross-host bounded-retry qualification

This package isolates one claim: the two-direction `(B+1)^2` retry mechanism
conforms to its frozen state-machine and evidence model across a real Windows to
Ubuntu UDP path. `B=2`, so each logical sample has at most nine attempts.

The Windows client sends 24 preregistered trials. Each successful trial has 25
logical samples; deterministic loss targets only sequence 13. The Ubuntu relay
drops exact request/response attempts and forwards all other payload bytes
unchanged to a separate UDP server on `127.0.0.1:46062`.

This is not V3-B clock qualification. It does not claim accurate clock offset,
UTC synchronization, kernel-level loss, PCAP coverage or a deployment loss
probability. The formal clock result remains false/pending until V3-B.
The positive V3-A claim is named `applicationRelayRetryQualification`: it is a
cross-host implementation-conformance result under deterministic user-space
relay decisions, not a generic network-loss qualification.

Workflow:

1. Run `linux/preflight.sh` and `windows/Preflight.ps1` in fresh copies.
2. On Ubuntu, run `bash ./linux/run-host-matrix-once.sh` and wait for READY.
3. On Windows, run `windows/Run-ClientMatrixOnce.ps1 -ServerIp <Ubuntu-IP>`.
4. Wait for Ubuntu COMPLETE, then run `linux/package-host-evidence-once.sh`.
5. Download the host archive beside the Windows client directory and run the
   combined analyzer described in `RUNBOOK.md`.

All formal runners refuse an existing `data` directory. Never delete or reuse a
failed evidence directory.
