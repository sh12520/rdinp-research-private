# RDINP project rules

## Start here

Read `docs/handoff/NEW_SESSION_START.md`, then `PROJECT_STATE.md`,
`OWNER_DECISIONS.md`, `NEXT_STEPS.md` in that directory. Use `EVIDENCE_INDEX.md`
for precise sources; do not infer current approval from an old candidate report.

## Scope and authority

- Final goal: `outputs/rdinp-final-goal-v1-20260924.md`. Current approved scope
  is strictly bilateral, one honest SQLite logical resource authority, A-first.
  Logical quota is not physical CPU/bandwidth or joint resource optimization.
- Candidate-2 has restricted local A acceptance, NOT Release or B qualification.
  Freeze accepted source, protocol, G1–G6, original runs and archives. Preserve
  failures. Use new independent directories for any separately approved work.
- Owner instructions outrank historical proposals. D4 (loss/reordering H bound)
  is PENDING. Recommendations are not approvals; no silent semantic repairs.
- No new protocol code/tests/simulation, large experiments, remote hosts,
  deployment, capture, fault injection, sudo, multiparty or physical controller
  expansion without explicit scoped Owner authorization. Backup authorization
  does not authorize research implementation. Stop at a decision gate.

## Sources and machines

- Accepted baseline: `outputs/rdinp-a1-candidate-2-20261008/`; authoritative
  captured source: `runs/20261008T122605Z-5d47e005/source/` under that directory.
- Owner acceptance supplement:
  `outputs/rdinp-a-local-acceptance-and-paper-review-20261009/A-OWNER-ACCEPTANCE.md`.
- Latest research alerts: `outputs/rdinp-paper-final-audit-20261009/`.
- Historical v30 lives under `outputs/6g-rdinp-v0.5-reliability-candidate/`;
  it is not the latest accepted A baseline. `work/acp_repo/` is a third-party
  Git checkout, not the RDINP repository. Do not repurpose its history/remote.
- Local machine: documents, static/offline review, and only explicitly authorized
  local validation. Servers/Windows experimental endpoints: B role only after
  separate host, endpoint, fault model and execution authorization.

## Scientific and backup discipline

- Separate abstract PROVEN, CONDITIONAL, TESTED_ONLY and UNRESOLVED. Local PASS,
  hashes and auditor checks do not prove universal correctness or real-network
  qualification. Distinguish Safety, successful Liveness, fail-closed and UNKNOWN.
- Keep sourceSnapshotId, runArtifactId, archiveId, deliveryId and future Git commit
  distinct. Historical HEAD=null stays null; never backfill fabricated history.
- Use apply_patch for edits. Never overwrite/delete immutable evidence to pass.
- Before Git staging inspect exact paths and secret/license/size reports.
  No blind `git add -A`, no force push, no public repository, no automatic remote
  creation/push before Owner confirms repository and scope. Default-deny ignore
  rules require explicit review for new files. Never print credential values.
- `docs/handoff/private-audit/`, original raw archives, credentials and third-party
  downloads remain local until separately reviewed; no deletion is implied.
