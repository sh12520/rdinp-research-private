# V3-B0/v3b2 host integration candidate — status v2

Historical snapshot. A later actual host-runner localhost smoke found that the
384-byte chunk size described below does not fit the legal maximum-length
identity under the 1,000-byte wire ceiling, and that the receive-loop adapter
must pass unrelated oversized legacy control messages through. See
`host-integration-status-v3.md` for the current unfrozen prototype state. The
v8 plan and all prior evidence remain unchanged.

Status: local-only integration candidate; not frozen, not deployable, and not
authorized for a formal run. The original attempt-3 source and evidence are
unchanged. All host edits below are in `host-candidate/common/`.

## Work completed in the disposable clone

- Client replaces the single large finalize request with BEGIN, 25 SAMPLEs,
  COMMIT, and chunk GET phases over the existing UDP socket.
- Client drains late v3b2 ACKs inside the legacy response loop and records
  transfer ID, candidate ID, certificate length/chunk count, sample/evidence
  digests, lease/elapsed times, operation/datagram totals, per-phase elapsed
  times, collector/duplicate counters, and per-copy payload hashes. A
  background ACK conflict/source violation is now converted to a recorded
  fail-closed trial error rather than an uncaught exception or a control retry.
  A finalize failure record now distinguishes COMMIT not attempted, explicitly
  rejected, ACK-confirmed committed, and commit-outcome-unknown; it records the
  transfer ID, registered operation count, actual datagram counts, completed
  phase timings, and observed ABORT terminal state.
- Server dispatches v3b2 before the legacy version gate, registers each
  accepted B0 challenge/probe state with the issuer adapter, and leaves probe,
  lifecycle, trial-finish, and matrix-finish messages on the old path.
- Old `B0_FINALIZE_REQUEST` receives an explicit fail-closed rejection in the
  clone; the old one-datagram certificate construction/issuance body has now
  been physically removed. Static tests assert that the route contains only
  the rejection and one terminal `continue`.
- Server counts candidate/nonce issuance once, on the first successful
  v3b2 COMMIT transition, and binds its nonce/trial evidence to the transfer
  ID and finalize transcript digest.
- Seven static splice tests plus twenty localhost/software tests pass on the
  workstation. The loopback suite does not exercise the actual host runner,
  real clocks, capture, PMTU, or cross-host network behavior. A maximum-field
  SAMPLE request and maximum-size 384-byte certificate-chunk ACK both pass the
  full schema and fast closed-shape validators below the 1,000-byte application
  payload cap.
- The latest candidate run is 26/26 on local Python 3.13.9. Python 3.11 syntax
  compilation passes, but its full test run is unavailable because that
  interpreter lacks `jsonschema`; no dependency was installed. Linux Python
  3.12.4 remains an external compatibility gate.
- Modeled failure cases now cover all SAMPLE ACK copies lost (confirmed ABORTED
  before COMMIT), all COMMIT ACK copies lost (client outcome remains unknown;
  server reports COMMITTED_TOO_LATE / COMMITTED), post-commit local validation
  failure, and pre-expired deadline with zero sends. Deadline/response errors
  retain their precise active phase.

## Current workspace regression cross-check

The eight v3b2 core test modules in the current `outputs/` working tree also
pass: 69 tests, 0 failures. This is not a bit-exact replay of manifest v8:
the endpoint implementation/test hashes match that manifest, but the current
response-collector implementation and its test have newer hashes than v8.
Treat this as a current-workspace regression result, not as a claim that the
archived v8 bytes were rerun.

## Capacity correction discovered

The v8 logical-operation inventory is:

`12 * (27 + 171) + 3 * 2 = 2,382`

That covers twelve maximum-chunk successes and three BEGIN→ABORT trials. It
does not cover an additional ABORT after all 171 GET operations have already
registered collectors and certificate reassembly/local validation then fails.
Collectors are intentionally retained so late ACK copies can be classified.
At the worst point, the failure path needs operation 2,383. The disposable
candidate therefore uses:

`2,382 planned operations + 1 post-reassembly ABORT reserve = 2,383`

This is a proposed preregistration change. The frozen v8 plan remains
unchanged; do not use the v8 package with this source or claim the correction
was preregistered. A separately versioned plan/manifest must state 2,383 and
test the maximum-fill + one-abort boundary before a host run.

## Remaining gates

1. Revise the qualification plan and validator for the mixed success/abort
   matrix. The old V3-B0 summary invariant `candidateCount == trialCount` is
   not suitable if the new matrix includes planned abort trials.
2. Recompute and freeze all source/build hashes and update manifests,
   evidence schemas, PCAP formulas, and package tests. Current cloned plan
   intentionally still pins old source hashes, so `load_plan()` must reject
   it; the clone is not runnable as a formal package.
3. Test on Windows Python 3.13 and Linux Python 3.12.4; then check actual
   socket buffers, relay placement, capture process ownership and fragment
   policy, PMTU, bounded termination, and time/deadline margin.
4. Obtain human review and explicit coordination before any formal
   cross-host execution. No remote command or formal run was performed here.

