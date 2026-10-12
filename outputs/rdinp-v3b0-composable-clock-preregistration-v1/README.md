# RDINP V3-B0 — composable clock certificate preregistration

This package freezes the certificate contract that must be satisfied before the
V3-B clock/loss/resource composition matrix can run. It contains no formal
network runner and cannot authorize a V3-B experiment.

## Frozen result

- certificate lifetime: 10 s;
- minimum remaining lifetime at V3-B start: 8 s;
- V3-B trial deadline: 6 s, leaving a 2 s composition guard;
- maximum certified absolute offset at expiry: 100 ms;
- maximum relative drift: 100,000 ppb (100 ppm), evaluated with integer ceiling;
- two endpoint boot identities and two local-monotonic issue/expiry anchors;
- binding to study run, trial, V3-B plan, server challenge nonce, approved
  qualification report, exact issuer/verifier builds and evidence digest;
- SHA-256 is an integrity binding, **not** authentication or a digital signature;
- old Clock V2 certificates fail closed.

The deterministic model plan has 22 scenarios, three repetitions each (66
trials). Nine boundary cases are accepted for V3-B consumption and 57 cases
must reject.

Qualification is two-layered. A cross-host matrix first qualifies an unchanged
issuer/verifier build and publishes a long-lived qualification report. That
same build then loads the approved report and mints a fresh 10-second
certificate for each V3-B trial. A short-lived candidate certificate cannot
qualify its own implementation and cannot be reused across the 36-trial matrix.

## What this package proves

The preflight proves that the frozen contract, bound algebra, fail-closed
consumer and lifecycle matrix are internally consistent on the host where the
preflight runs.

It does **not** prove a cross-host clock bound, network delay bound, kernel loss
behavior, clock synchronization to UTC, identity authentication or the V3-B
protocol theorem. These require a later V3-B0 cross-host qualification run and
the still-blocked V3-B composition run.

## Preflight

Linux:

```bash
bash ./linux/preflight.sh
```

Windows PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\windows\Preflight.ps1"
```

Expected Linux markers:

```text
RDINP V3-B0 COMPOSABLE CLOCK DESIGN PREFLIGHT: PASS
FORMAL NETWORK RUN: BLOCKED
V3-B COMPOSITION RUN: BLOCKED
```
