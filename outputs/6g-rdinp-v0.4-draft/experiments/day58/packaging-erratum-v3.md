# Day58 v3 packaging erratum

## Observed issue

The formal validation completed successfully and wrote `data/matrix-validation.json` with `valid=true`, but the original `validate-and-package.sh` then attempted to create:

```text
/home/apple/rdinp-day58-v3-protocol-result.tar.gz
```

That parent location was read-only in the active Codex execution environment, so `tar` failed after validation. The validator was not rerun. Packaging was recovered separately by creating the archive inside the writable project directory from the already frozen evidence and validation JSON.

## Scientific impact

The defect affects artifact placement, not protocol semantics or the validation result. The recovered archive has:

- path on the server: `/home/apple/rdinp-day58-v3-protocol/rdinp-day58-v3-protocol-result.tar.gz`;
- size: 27,235 bytes;
- SHA-256: `22f930e985021d05e07586d889a39b96ce6bbf4d13cd24e74c305efea5f96eac`;
- entries: 292.

No trial, matrix or validator was rerun during recovery, and no original evidence or validation record was modified.

## Required correction for future packages

Future `validate-and-package.sh` versions SHOULD default the result path to a writable location under the project root, for example:

```bash
RESULT_ARCHIVE="${RESULT_ARCHIVE:-${PROJECT_ROOT}/rdinp-day58-v3-protocol-result.tar.gz}"
```

The preflight gate SHOULD check that the archive parent is writable before invoking the validator. Validation and packaging SHOULD be separate, idempotent phases so a packaging-only failure never requires recomputing or overwriting validation evidence. The executed v3 package remains frozen; this erratum records the correction instead of silently altering the already-run artifact.
