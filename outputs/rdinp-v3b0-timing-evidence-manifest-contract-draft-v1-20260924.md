# RDINP V3-B0 原始计时证据清单契约（候选草案）

状态：本地候选契约、JSON Schema 与合成字节校验器；不是生产协议变更，不含真实主机计时数据，不授予任何主机/网络资格。

## 1. 目的与边界

该清单把一组已停止写入的原始证据固定为可复核的文件集合：每个文件记录相对路径、语义角色、字节数、SHA-256，以及可选的 `trialId`。清单自身的精确字节摘要由资格报告的 `bindings.evidenceManifestSha256` 外部绑定。校验器只回答“此目录中的文件是否与这份已绑定清单逐字节一致”；不解析消息语义、不重建跨端身份、不计算 D/Rmax、不验证时钟或网络，也不产生 qualification。

固定入口为证据根目录下的 `evidence-manifest.json`。该文件不列入自身 `files`，报告与验证输出也不应放在证据根目录中。完成采集后先停止所有写入者，再生成清单；验证期间根目录须保持静止。

## 2. 清单结构与规范化

候选闭合 Draft 2020-12 Schema：`outputs/rdinp-v3b0-timing-evidence-manifest.schema.json`。

根对象固定包含：

- `manifestVersion`、`study`、`protocolVersion`：固定研究与协议身份；
- `studyRunId`、`attemptOrdinal`：一次主机运行及其预注册尝试序号；
- `createdAtUtc`：规范 UTC `Z` 时间；
- `sourceBindings`：原始包、预注册、时序 profile、profile schema、操作目录的 SHA-256；
- `files`：非空文件数组；每项含 `path`、`role`、`bytes`、`sha256`，以及可选 `trialId`。

清单精确字节采用 UTF-8（无 BOM）、JSON 对象键按 Unicode 字典序排序、无多余空白、UTF-8 原字符（不转义非 ASCII）、末尾恰有一个 LF。重复 JSON 键、NaN/Infinity、非规范字节表示、非 UTC `Z` 时间及额外字段均拒绝。`files` 按 `path` 字典序排列。

`path` 使用可移植的相对 POSIX 路径：禁止绝对路径、反斜杠、冒号、空/`.`/`..` 分量、控制字符、非 NFC 名称、Windows 保留设备名，以及末尾空格/点。以大小写折叠后路径冲突也拒绝，清单自身的大小写变体也不能列出，避免 Linux 上看似不同、移到 Windows 后相互覆盖。证据根中的每个普通文件（清单本身除外）必须且只能列一次；不允许符号链接、Windows reparse point 或特殊文件。空目录不作为文件证据计数。

当前 `role` 枚举覆盖 client/server/relay event log、PCAP、capture summary、host clock/environment、run summary、certificate、protocol trace 与 `other_raw_evidence`。枚举需要在实际 runner 产物核验后再冻结。

## 3. 校验算法与调用方式

候选独立校验器：`outputs/verify_rdinp_v3b0_timing_evidence_manifest.py`。调用方必须从外部报告/可信登记处传入预期的清单 SHA-256；校验器先对 `evidence-manifest.json` 原始字节求摘要，再严格解析清单，随后对目录内普通文件集合做精确比对，并流式复算每项字节数与 SHA-256。文件哈希前后 stat 摘要发生变化时拒绝。

示例（只有获得正式报告绑定的真实摘要后才用于真实证据；下例不构成实验指令）：

```powershell
python .\verify_rdinp_v3b0_timing_evidence_manifest.py `
  --root <evidence-root> `
  --expected-manifest-sha256 <report.bindings.evidenceManifestSha256>
```

输出显式包含 `verificationScope=BYTE_IDENTITY_ONLY_NO_PROTOCOL_SEMANTICS_NO_TIMING_QUALIFICATION` 与 `hostEvidenceQualified=false`。manifest `valid=true` 只代表文件完整性核对通过。

## 4. 合成测试与可复现结果

`outputs/test_rdinp_v3b0_timing_evidence_manifest.py` 的测试只创建临时合成文件。快照 `outputs/rdinp-v3b0-clock-qualification-v3-evidence-manifest-check-v3-20260924.json`：15 项中 14 项通过、1 项因当前 Windows 环境不能创建符号链接而跳过，0 failures、0 errors、`hostEvidenceQualified=false`。重复运行生成的v4快照与v3逐字节相同。覆盖 closed schema、正确字节绑定、负载篡改、缺失/未列文件、路径穿越/绝对/反斜杠路径、大小写冲突、清单自身及大小写变体、自定义属性、重复键、错误外部摘要、非规范 JSON 和无效日历时间。

该跳过意味着符号链接拒绝路径尚未在此 Windows 账户/环境实测；实现会在能创建链接的平台上扫描并拒绝链接/reparse point，后续仍需在有相应权限的平台补跑。当前合成快照 SHA-256 为 `aa26898b0e211dba6740b6da709b0e4d41b18212652f4b18498f1149c4d79945`；Schema SHA-256 `8344dee4529f2cac92638b48e7f72637140a574bd795a3ecfa4c9a692120ba9e`；校验器 SHA-256 `82726e048a43dca129f02cc6b81a01d611c9c8ad5997b8e86e2af25066fdcc13`；测试源 SHA-256 `15df46680d062dfe588cbdc2998eb3e7586931cbcffd4467bdf0fa90f6f033cc`。

## 5. 仍未关闭的资格门禁

1. manifest 的每个 role/path 模式还未同真实 Linux/Windows runner 的完整产物做 dry-run 对接；不能据此推断覆盖了所有必要事件。
2. manifest 校验还不检查 JSONL 语义、事件链、时钟锚点、client/server join、PCAP 全分片/截断、relay 多重集、trial 成功/失败、PID/boot/namespace 清理，或 profile/plan 运行期绑定。
3. 真实统计声明的 `p`、family-wise `c`、`M`、独立 block/session、runtime strata、固定 N、排除/失败规则仍须用户/研究负责人预注册；不能从样本最大值推成确定性上界。
4. 资格报告 verifier 仍需把本清单字节校验、逐记录语义 oracle、精确统计区间、失败状态和报告资格状态串成闭合流程；外部平台硬界仍要独立审查。
5. Windows 当前测试跳过了 symlink 创建；需补上可支持符号链接的环境覆盖，并考虑对抗性并发写入/本机存储可信边界。

因此目前可说“本地 manifest 结构与合成文件字节核验已实现”，不可说“主机时钟资格验证完成”或“确定性 6G 协商协议已经证明”。
