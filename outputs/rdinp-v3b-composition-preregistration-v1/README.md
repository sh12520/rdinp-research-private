# RDINP V3-B clock–loss–resource composition preregistration

This package freezes the next research question, assumptions, message identity,
deadline algebra, resource state machine, 36-trial matrix and validation gates.

It is deliberately **not** a formal experiment runner. The formal run remains
blocked until both dependencies exist:

1. a fresh V3-B0 clock certificate with `formalQualification=true`, dual-host
   monotonic/boot bindings and at least 8 seconds of remaining validity; and
2. an implemented cross-host Linux kernel gateway that can prove exact
   directional loss with PCAP and kernel counters.

The previous Clock V2 certificate is a negative regression fixture only. It has
`formalQualification=false`, a one-second lifetime and no composable boot/expiry
bindings.

## Frozen result of this package

- `B=2`
- per-round-trip attempt budget `(B+1)^2=9`
- two critical round trips: `INTENT` and `COMMIT`
- trial deadline: 6000 ms
- server-authoritative resource lease: 4000 ms
- resource release deadline: 7000 ms
- 12 scenarios × 3 repetitions = 36 trials
- no dynamic discovery and no security claim in this phase

## Local verification

Linux:

```bash
bash ./linux/preflight.sh
```

Windows PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\windows\Preflight.ps1
```

Both commands validate the package but must continue to report that the formal
run is blocked.

## Main artifacts

- `RESEARCH-QUESTION.md`
- `assumption-contract.json`
- `schemas/certificate-v3.schema.json`
- `schemas/protocol-envelope.schema.json`
- `STATE-MACHINE.md`
- `DEADLINE-DERIVATION.md`
- `PREREGISTRATION.md`
- `v3b-plan.json`
- `FORMAL-RUN-GATE.md`

