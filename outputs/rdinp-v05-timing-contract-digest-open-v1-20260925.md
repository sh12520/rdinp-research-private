# V0.5 待决：`timingContractDigest` 的前像与校验责任

状态：未决接口语义，不是新增运行授权或 Schema 冻结。

## 事实与风险

`INTENT_REQUEST.body.timingContractDigest` 在[消息 Schema](6g-rdinp-v0.5-reliability-candidate/negotiation-message.schema.json)中是必填 64 位十六进制摘要；旧 V0.4 样例和本地 V0.5 fixtures 使用占位值。现有[消息对审计](6g-rdinp-v0.5-reliability-candidate/negotiation_message.py)将它作为签名请求的一部分参与请求关联，但**没有定义或复算其前像**；[参考资源账本](6g-rdinp-v0.5-reliability-candidate/resource_ledger.py)也只将它纳入稳定业务指纹，未将它与 `phasePlanSha256`、Profile 或独立时间合同核对。目录全文检索只见 Schema、CBOR 键映射与 fixtures，没有规范化前像规则。签名一个任意摘要并不能证明双方同意了相同的 `C_i/R_i/Δ_i/终态发布界`。

现有 `phasePlanSha256` 已绑定阶段计划**原始字节**，因此该缺口不意味着所有计时字段都未绑定；它意味着 `timingContractDigest` 目前没有额外的可验证语义，不能当成独立资格证据。若生产实现对其赋予不同含义，会形成静默互操作分歧或错误的确定性保证。

## 可供负责人选择的修订方向

| 方案 | 合同 | 影响 |
| --- | --- | --- |
| A：移除冗余字段 | 仅以已验证的 `phasePlanSha256` 和受信 Profile 摘要绑定全部时间参数 | 最小语义面，但改变消息 Schema/签名对象，旧消息不互通；需证明 Profile 已覆盖全部计时前提 |
| B：赋予独立前像（建议评审） | 版本化 `timingContractDigest = SHA-256(domain ∥ canonical_timing_contract_bytes)`；写明具体字段、规范化/字节规则、签署者和信任来源，并在资源效果前独立复算 | 可将阶段参数以外的 `V_R/V_C`、跨主机转换与签名 WCET 纳入合同；需新 Schema/测试向量/双端实现、来源批准，不能用占位摘要 |
| C：保留形状但声明无语义 | 将其视为应用标签，不用于资格判定 | 可保兼容，却容易被读者误认为已绑定时间界，必须改名或显著降级描述 |

建议先评审 B；若不能取得真实硬界，则即使前像正确也只能作为**参数一致性**证明，不得宣称该运行域已具确定性资格。未经选择，不修改生产 Schema/枚举，也不把现有测试的 `valid=true` 当作时间合同认证。
