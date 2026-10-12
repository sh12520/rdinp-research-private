# 资格报告与正式发证激活

实现资格报告固定绑定：

`(profileId, qualificationReportSha256, issuerBuildSha256, verifierBuildSha256)`。

加载器必须同时：

1. 校验报告 sidecar；
2. 拒绝 `formalNetworkQualification != true` 或非空 `errors`；
3. 重算本地 issuer/verifier build；
4. 核对资格计划和目标 V3-B 计划；
5. 核对 attempt ordinal 与 raw-evidence/analysis 摘要；
6. 仅返回已批准报告摘要，不修改候选证书。

激活后，相同构建必须为每个真实 V3-B trial 执行新 challenge、新 25 样本、新双端签发锚和新 evidence digest，再产生 `FORMALLY_QUALIFIED_BOUNDED_OFFSET_INTERVAL`。正式证书不得复用资格运行的 nonce、boot、trialId 或样本。
