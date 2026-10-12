# `timingContractDigest` B 方案：独立候选前像

状态：**未获负责人选择；非 V0.5 线上规范、非已资格的时间界**。本目录不改变现有消息 Schema/枚举或资源账本。若负责人选择[方案 B](../../rdinp-v05-timing-contract-digest-open-v1-20260925.md)，仍需按正式版本更新双端、信任根、计划/Profile 来源和资格门禁。

拟议摘要：

```text
timingContractDigest = SHA-256(
  ASCII("6G-RDINP:TIMING-CONTRACT-B:0.5-CANDIDATE") || 0x00 ||
  UTF8(JCS(integer-only, closed TimingContract))
)
```

`phasePlanSha256` 必须独立等于**确切计划原始 UTF-8 字节**的 SHA-256；计划必须通过既有四阶段结构和算术校验。`compositionProfileDigest` 只能与调用者提供的预期摘要比较；候选没有建立该预期摘要的可信来源。终态发布预算为 `V_R/V_C` 的提议值，检查 `G_0+Δ_0+G_1+V_R<T_R` 与 `ΣG_i+ΣΔ_i+V_C<T_C`。严格不等式仅证明参数内部余量；输入预算没有实测硬界来源，跨主机换算、签名 WCET、资源事务线性化和发行方仍是开放项。

可复算测试向量：既有 `examples/b2-four-phase-shared-clock-candidate.json` 原始字节的计划摘要为 `c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb`；取 Profile 摘要为 64 个 `a`、`V_R=20 ms`、`V_C=40 ms` 以及 Schema 中其余常量，得到 `timingContractDigest=a4f319ed696f8ae94cc73bd64afc2f5f208f34ec26cd69f2e0b9626c12077713`。数值是**合成向量**，不提供任何真实上界。

`audit(..., message=...)` 可比较 INTENT 请求的三个摘要字段，但**不是现有线上接收路径的一部分**；即使 `valid=true`，返回的 `qualified` 恒为 `false`。错误摘要、改动后的计划原始字节、不同 Profile、超出余量的预算均失败关闭。正式接入前必须明确是否把合同/原始计划随签名消息交付、如何定位受信 Profile、如何抗重放与降级，以及接收方何时在资源事务之前复算；不可用这份候选替代这些协议决定。
