# RDINP V0.4 composition cross-runtime interoperability gate

Date: 2026-09-20

Result: **PASS for the frozen interface and terminal-mapping surface**.

- Python implementation independently reads `interface-matrix.csv`.
- Node.js implementation independently reads `rdinp-composition.openapi.yaml`.
- 4/4 terminal cases produced byte-equivalent normalized adapter results.
- 13 semantic assertions passed.
- Both implementations agree on terminal retrieval operation, A2A lifecycle
  projection, resource disposition and recovery requirement.
- `ASSUMPTION_BOUND_EXCEEDED` maps to A2A `FAILED`, never `REJECTED`.

This gate checks interface discovery and mapping behavior. It is not yet a
full independent network-stack implementation or a substitute for the pending
two-host bounded-clock experiment.

