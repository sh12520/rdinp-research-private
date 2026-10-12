# System model and identity contract

## Entities

- **Client agent**：提出资源意图，使用自己的 monotonic clock 调度重试和本地截止。
- **Linux kernel gateway**：执行精确的方向/operation/attempt 故障计划并生成 PCAP/计数证据。
- **Resource owner**：使用服务器本地 monotonic clock 管理租约和 SQLite durable ledger。
- **Clock qualifier**：产生与 run、plan、boot identity 和 challenge nonce 绑定的 V3-B0 证书。
- **Offline validator**：只读核验所有身份、状态、时序、计数和归档完整性。

## Two identity layers

Transport identity is unique per transmitted attempt:

```text
(studyRunId, trialId, operation, logicalRequestId, attempt, direction)
```

Semantic identity is stable across retransmissions:

```text
semanticDigest = H(logicalRequestId, operation, resourceEpoch,
                   resourceDemand, clockCertificateId,
                   clockCertificateSha256, leaseToken)
```

`attempt` and `sendMonotonicNs` are intentionally excluded from the semantic
digest. Otherwise a legitimate retransmission would look like an idempotency
conflict to the resource ledger.

## Clock use

Remote monotonic values are never compared directly. The resource owner uses
only its own monotonic clock to enforce lease expiry. The client computes a
conservative local commit cutoff from the certified offset interval and the
server-provided lease anchor.

The V3-B certificate must be bound to both boot identities. Restarting either
host invalidates the certificate.

## Evidence classes

1. `CROSS_HOST_APPLICATION_COMPOSITION` — end-to-end application semantics.
2. `LINUX_KERNEL_MIRROR_COMPOSITION` — exact kernel injection and PCAP.
3. `FORMAL_CLOCK_CERTIFICATE` — separately qualified time-bound input.

Only a validator that sees all three as valid, with matching common source and
plan identities, may emit a combined V3-B qualification. Evidence is not pooled
across classes.

