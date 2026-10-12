# Day59 v2 parent-directory permission erratum

## Observed issue

The privileged matrix completed 12/12 trials and returned ownership of `data/kernel-resource-semantics` to the invoking ordinary user. On first deployment the parent `data/` directory did not exist, so root created it with owner `root:root` and mode 755. The ordinary-user validator could read every raw evidence file but could not create its sibling output `data/resource-validation.json`.

The first validation attempt therefore stopped with:

```text
PermissionError: [Errno 13] Permission denied: 'data/resource-validation.json'
```

No validation file or result archive was created, and no raw evidence was changed. The matrix was not rerun. Recovery changed only the owner of `data/` to `apple:apple`, after which the read-only validator and packaging step completed successfully.

## Scientific impact

This was an artifact-placement permission defect, not a protocol, resource-ledger, capture or semantic failure. The validated result remained 12/12 trials and 144/144 PCAP records.

## Source correction

The post-run source now creates `${PROJECT_ROOT}/data` explicitly, assigns that parent to the invoking ordinary user, and reasserts the parent ownership on both success and fail-closed cleanup paths. The executed v2 archive remains identified by its original SHA-256; this source correction is labeled `day59-resource-semantics-v2-postrun-permission-fix` and was not used to rerun the matrix.
