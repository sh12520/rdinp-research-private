# Formal run gate

## Current state

`FORMAL NETWORK RUN: BLOCKED`

`V3-B COMPOSITION RUN: BLOCKED`

This package intentionally contains no `run-*` script.

## Requirements to unlock the V3-B0 network run

- implement server/client/relay runtime directly from this frozen contract;
- freeze the network topology, ports and capture points;
- record actual boot identities and local-monotonic anchors on both endpoints;
- implement fresh challenge generation, nonce burn/replay ledger and exact evidence binding;
- implement 25 samples with nine-attempt bounded retry;
- implement evidence validation, failure archiving, qualification report/sidecar
  generation and exact issuer/verifier build binding;
- pass Linux and Windows preflight without modifying the frozen plan;
- confirm the evidence directory and result archive are absent before the run.

## Requirements to unlock V3-B composition

- one V3-B0 cross-host result must qualify the frozen issuer/verifier builds;
- for every V3-B trial, those unchanged builds must load the approved report and
  mint a fresh trial-bound certificate;
- the freshly issued certificate must have at least 8 seconds remaining at
  composition start on both endpoint clocks;
- boot/run/plan/challenge/evidence bindings must match the V3-B run;
- the cross-host kernel gateway topology and packet/counter instrumentation must
  independently pass their gate;
- certificate consumption must occur before any resource reservation.

The old Clock V2 certificate cannot unlock either phase.
