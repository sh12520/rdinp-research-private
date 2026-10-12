# Day59 — resource-aware negotiation semantics baseline

Day59 is the first kernel-backed resource-awareness experiment after the Day58 bounded-loss transport mechanism passed its formal 36-trial matrix. It freezes the transport as a lower-layer dependency and isolates one new variable: a resource epoch may remain stable, or change once immediately before or after reservation. Package v2 makes the live UDP regression capability-aware: an ordinary Codex sandbox that denies socket creation records that single self-test as skipped, while the privileged namespace matrix remains the mandatory runtime network gate.

The preregistered matrix contains 12 trials: four resource scenarios × three operational replicates. Every client request and commit is deliberately replayed once with the same identity, so the same matrix tests resource feasibility, terminal agreement and idempotent side effects. No packet loss is injected in this baseline.

The resource vector is two-dimensional (`cpuMilli`, `bandwidthKbps`). Feasibility is component-wise. The resource agent uses a per-trial SQLite ledger and atomic transactions. An epoch change after reservation changes admission for new requests but preserves the already isolated reservation until its bounded commit window closes.

Execution has three gates:

1. `linux/preflight.sh` — ordinary-user manifest, compatibility and regression checks;
2. `linux/run-study-once.sh` — the only privileged operation; creates three namespaces and executes the 12-trial matrix once;
3. `linux/validate-and-package.sh` — ordinary-user validation and packaging.

The single authorized server run completed and passed 12/12 trials. All semantic, feasibility, no-oversell, terminal/digest agreement, idempotency, no-orphan, deadline, epoch-transition and capture gates passed; aggregate PCAP evidence was 144/144 with zero kernel drops. The strict analysis is in `analysis-output-v2/`, protocol implications are in `protocol-evidence-integration-v2.md`, and the post-run parent-directory permission defect is recorded in `permission-erratum-v2.md`.

Passing Day59 authorizes preregistration of the next composition experiment; it does not by itself prove bounded-loss behavior, signatures, multi-resource-agent agreement or dynamic discovery.
