# RDINP V3-B0 D7 source-stratum identity v3 candidate

Status: **local synthetic candidate only**. V2 remains unchanged and available for comparison. This v3 candidate applies the user-confirmed drafting recommendation to preserve the schedule's source `stratumId` as an identity field through registry → plan → evaluation.

The full identity key is:

`(claimId, operationClassId, stratumId, runtimeStratumId, faultStratumId, claimMetric, independentBlockId)`.

Unlike v2, v3 permits distinct source `stratumId` values to refer to the same runtime/fault pair. They remain distinguishable downstream by the source ID. This is a candidate semantic policy, not a research-owner decision. Before production adoption, the owner must confirm that `stratumId` is stable and semantically meaningful, decide whether each such row is a separate statistical claim, then recompute M/N and approve the complete schedule.

`d7_identity_chain_v3.py` strictly parses exact UTF-8 JSON bytes, checks the source schedule pin and closed v3 schemas, expands every declared block to a seven-field plan key, creates explicit `MISSING_EVIDENCE` evaluations, and audits exact identity multisets plus adjacent byte hashes. It does not decide statistical independence, p/c/M/N, timing validity, approval, or host qualification. Both `approved` and `formalHostRunAllowed` are structurally fixed false.

Run the local synthetic tests from this directory:

```powershell
python -m unittest discover -s . -q
```

The recorded local run is `test-report-v1-20260926.json`. Any PASS means only that this isolated synthetic identity contract behaved as specified. It does not validate a production schema, builder, ledger, aggregator, live endpoint, or network run.

## 2026-09-26 source-shape gate correction

Review found that v3 previously accepted a source schedule with an extra unregistered field if the registry's SHA-256 pin was recomputed. Exact byte pinning proves **which** bytes were used, not that those bytes satisfy the source schedule contract. The Python candidate auditor now validates the parsed source against the existing `../rdinp-v3b0-statistical-claim-schedule-v1-20260924.schema.json` before projecting identity. The synthetic fixture now has the complete source shape; tests mutate an extra root field, a stratum field type, and approval state while recomputing the source pin, and all must reject. The original source Schema is read-only and unchanged.

The independent Node verifier still checks only bytes/identity, not the Draft 2020-12 source Schema. Results explicitly expose `sourceScheduleSchemaValidated`: Python `true`, Node `false`; both report `sourceInputBytesVerified=false` because the intake/inventory/math source files named inside the schedule are not checked here. A Node identity PASS must not be used alone as a source-schema or source-provenance PASS. The new local result is [`test-report-v2-20260926.json`](test-report-v2-20260926.json); D7 approval, p/c/M/N, block independence, actual builder/ledger/aggregator integration and host qualification remain open.

## 2026-09-26 optional source-byte gate

The candidate Python builder/auditors now accept an optional `source_inputs_raw` mapping of the **exact three schedule-declared paths to caller-supplied bytes**. The independent Node verifier accepts the equivalent `sourceInputsBase64` object in its input payload. If supplied, each rejects missing or extra paths and any non-canonical/non-byte or SHA-256-mismatched content, and reports `sourceInputBytesVerified=true` only after all three exact-byte comparisons pass. If omitted, the flag remains false. Neither verifier opens paths named by the schedule or modifies original inputs. The Python checker still validates the closed source Schema; Node still reports `sourceScheduleSchemaValidated=false`.

This is byte consistency with the schedule's hash claims, not provenance/authenticity, source semantic validation by Node, research-owner approval, block independence, statistical qualification, or a production release gate. The existing blank source schedule's three hashes currently match the three local files it names, but its D7 claim/stratum choices remain open. The 17 synthetic tests and file hashes are recorded in [`test-report-v3-20260926.json`](test-report-v3-20260926.json); v1/v2 results remain untouched.

## 2026-09-27 optional preregistration byte pin restored

Review against the v2 candidate found a regression in the isolated v3 chain: its registry retained `sourcePreregistrationSha256`, but the v3 checker did not compare that field with any supplied preregistration bytes. Python `audit_schedule_registry`, `audit_identity_chain` and `build_identity_chain` now accept optional `preregistration_raw`; Node accepts optional canonical `preregistrationBase64`. When provided, the exact SHA-256 must equal the registry field or the check fails. When omitted, `preregistrationBytesVerified=false`; identity compatibility alone does not imply source-byte compatibility. The new 19-test Python/Node local result and hashes are in [`test-report-v4-20260927.json`](test-report-v4-20260927.json). No file named by the registry is opened automatically; byte agreement does not validate preregistration semantics, provenance, approval or real-host qualification.

## 2026-09-27 Node source-shape parity gate

The independent Node verifier previously returned an identity PASS for a rehashed source schedule containing an unknown root/source-input/claim field, a wrong stratum field type, or `approved=true`. The frozen source byte hash authenticates which bytes were used, not whether they satisfy the source schedule Schema. A new local negative test reproduced that gap even after repinning every adjacent registry → plan → evaluation hash.

Node now reads the existing source schedule Schema by a pinned SHA-256 and validates the parsed schedule before any identity projection. Its deliberately restricted validator fails closed on unsupported Schema keywords and implements only the keywords used by this pinned file (`$ref`, `anyOf`, object/array/string/null types, `const`, `enum`, required/closed properties, array items, length/pattern/minimum/uniqueness constraints). A successful Node check now reports `sourceScheduleSchemaValidated=true`; this is **not a general Draft 2020-12 implementation** and does not validate the other candidate schemas. Seven rehashed source-shape mutations are rejected; the local Python/Node suite passes 20/20. The new result and hashes are in [`test-report-v5-20260927.json`](test-report-v5-20260927.json); v1–v4 are retained. Source-input byte verification remains optional, provenance and preregistration semantics remain unverified, and D7 is neither owner-approved nor host-qualified.

## 2026-09-28 downstream Schema gates

The next parity review found that Node still returned identity PASS after the adjacent byte hashes were recomputed for a registry claim with an invalid retry-transition count, a plan key with an extra field, or an evaluation entry with a non-candidate result. Python's closed-schema auditor rejected all three. Node now validates all four exact SHA-256-pinned candidate Schemas (source schedule, registry, plan, evaluation) before checking the seven-field identity multisets. The same deliberately restricted local validator now covers the additional fixed-schema keywords for integers, numeric limits, maximum string length, `allOf`, and `if`/`then`; unsupported keywords fail closed. The conditional registry case `minimumRetryTransitions=0` for a joint D/Rmax claim is an explicit negative.

A successful Node result reports `allPinnedSchemasValidated=true` and the four per-layer flags true. Failure reports all gate flags false conservatively; they are not partial-progress diagnostics. This is still **not a general Draft 2020-12 engine**, an approval, a production aggregator, or a qualification run. The Python/Node local suite passes 21/21; hashes and the reproduced pre-fix false positives are recorded in [`test-report-v6-20260928.json`](test-report-v6-20260928.json). Previous reports remain unchanged.
