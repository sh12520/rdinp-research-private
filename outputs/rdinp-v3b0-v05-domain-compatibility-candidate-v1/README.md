# B0 与 V0.5 操作域兼容性预检 v1

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。只读候选审计，不是协议适配器、登记迁移或实验资格结论。

当前 B0 inventory 的 12 个 operation family / 24 个 wire messageType，与 V0.5 四阶段的 INTENT/COMMIT 消息族零直接匹配。四阶段只有两种 request/response 类型对；INITIAL/REPLAY 必须另有 phase identity，不能仅用消息类型区分。

## 接口与证据

[Python](domain_compatibility_v1.py) 的 `audit_domain_inputs_bytes` 接收六个必填参数：inventory、phase plan、raw event Schema 的完整原始 bytes，以及各自外部 SHA256。输入必须同时匹配固定当前代际 pins；调用者自己改名再重算 SHA 不能批准新代际。

[独立 Node](domain_compatibility_node_v1.js) stdin 为对应六个闭合 Base64/SHA256 字段，验证严格 JSON、规范 Base64、大小、外部 digest 和固定来源代际。Node 不调用 Python；预检的完整规范 JSON bytes 在测试中比较。

[源审计](domain-audit-v1-20261008.json) `sourceAuditValid=true` 只表示预检完成。`directJoinSupported=false`，所有批准/冻结/跨主机/完整协议资格字段仍 false。CLI exit 0 也不能解释为已连接。

## 实际本地验证

[10 项测试](test_domain_compatibility_v1.py)：外部 digest/类型/闭合传输/来源代际/布局漂移/parser pin 拒绝，原 B0 正对照，以及 V0.5 名称的实际语义拒绝。最终 [完整记录 v2](local-run-v2-20261008.json) 为 10 tests / 6.083371 s / exit 0；failure/error/skip 均 0，193 个历史与本次来源 pins 前后相同。

记录 23 个实际顶层 Node 调用：17 个预检（1 个完成但不兼容、16 个拒绝），5 个原 block CLI（1 个 B0 正对照、4 个改名拒绝），1 个真实 parser pin 漂移负控。保留命令、cwd、stdin/stdout/stderr 的完整 Base64、SHA、exit 和耗时。它们不是 23 个科学样本。

四个阶段名称负例仅有两组不同 raw 输入字节；当前 raw 不含 phase context，INITIAL/REPLAY 的相同类型对产生相同输入。不得声称覆盖四种独立阶段执行或真正签名消息连接。本次没有重新运行签名/资源完整套件或正式实验；历史套件计数不合并。

[初次 observer checkpoint](local-run-checkpoint-v1-20261008.json) 保留 10 / 6.140786 s 的 digest-only 观察；没有完整流或前后 hash 采样。[终端截断记录](capture-limitation-v1-20261008.json) 保留随后一次输出上限事件，无法验证其完整结果；不是失败被删除，也不计为最终完整证据。

后续复核从本目录运行 `D:\Anaconda3\python.exe -B run_local_conformance_v1.py --evidence-output <新的版本化文件名>`。入口以 exclusive create 保存完整生成证据，已有文件报错，不覆盖。仅运行这套有限本地 unit。

## 为何不能强接

现有 closed raw 的 operationClassId 是 B0 12 类枚举；messageType 却是 nullable string，不是 family admission gate。重新构造的规范 raw 可以通过身份/结构审计，但实际 Python/Node block reducer 拒绝未登记类型族，`missingEvidence=false`，不产生 block。把 PROBE 标成 INTENT 不会形成无损互操作。

closed raw 也拒绝新增 phaseId、negotiationId、phasePlanSha256、requestWireSha256、requestJcsSha256；未支持新操作类。现有 raw→block→evaluation 身份链只在其 B0 域内成立。

已签名 V0.5 response 绑定完整 signed request 的 JCS SHA，raw reducer 将 requestPayloadSha256 与 payloadSha256 相等连接。尚未闭合该旧字段的确切编码/哈希合同；不能把 JCS digest 自动等同实际 wire bytes digest。JSON 布局变化尤其要求明确区分。这是源合同审阅，不是本次密码学验证。

见 [负责人选择卡](OWNER-DOMAIN-DECISION-v1-20261008.md)。正向四阶段→raw 连接分支停在待决项；生产 Schema/枚举和旧证据不改。D1–D11、真实 D/Rmax、资格门禁与 [V0.4 单向证据勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md) 均未因此关闭；完整目标未完成。
