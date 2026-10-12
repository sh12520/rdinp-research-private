# RDINP V3-B0 Owner Intake v2 — Read-only completeness auditor

Status: local review helper only. It does not modify the intake and cannot approve, freeze, or authorize a run.

## Run

From `outputs/` with the local Anaconda Python environment containing `jsonschema`:

```powershell
python -B .\audit_rdinp_v3b0_owner_decision_intake_v2.py
```

The default blank form is expected to print `schemaValid: true`, `completeForIndependentReview: false`, and return exit code 1. This means the form is structurally valid but the choices/metadata are still incomplete; it is not a schema or test failure. The current blank form reports 81 semantic completeness errors. Pass `--input PATH --schema PATH` to inspect a different file without changing it.

Exit code 0 means only that the record is structurally valid and complete enough for independent review. The tool always reports `approved=false`, `protocolDecisionFrozen=false`, and `formalHostRunAllowed=false`; an owner decision, identity check, evidence review, specification synchronization, and separate run authorization are still required.

## Cross-field checks

- D1=A requires the D3 hard-bound route A; D1=B requires the D3 measured/statistical route B.
- D1=A makes D7 `NOT_APPLICABLE`; D1=B/C makes D7 `APPLICABLE` with its target probability, confidence, claim count, independent-unit definition, retry coverage, and block count.
- If D7 applies and D8=A claims the full A=9 worst path, each statistical block must include at least 8 retry transitions.
- D3=A must include both dispatch-lag and successful-completion bounds; D11 L2 under D1=A additionally requires the semantic-to-latch reserve bound.
- Every D11 semantic axis needs a rationale and evidence reference. Selecting `C_RECEIVE_PLUS_EXECUTION_RESERVE` requires a positive reserve and its dedicated evidence reference; selecting `NO_ADDITIONAL_RESERVE` requires both reserve fields to remain null.
- UTC timestamps are parsed as real `YYYY-MM-DDTHH:MM:SSZ` values; the pinned decision-register file is SHA-256 checked.

The test module uses a synthetic completed fixture solely to verify checker behavior. It is not an owner selection or evidence of a qualified runtime bound.
