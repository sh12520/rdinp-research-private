# V0.5 候选：三流事件索引与双向 loss 连接 v1

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。仅本地、调用者提供的有限记录自洽性；不是端点实现、丢包捕获、确定性证明或资格评审。旧 Schema、枚举、接口和原始证据不变。

## 接口与闭合输入合同

`audit_indexed_flow_loss_bytes(plan_raw, flow_raw, loss_raw, expected_plan_sha256, expected_flow_sha256, expected_loss_sha256)`：六个必需参数，前三个为原始 bytes，后三个为其外部 SHA-256。固定既有候选 plan generation；不把重新序列化的等价 plan 自动认作已审阅版本。

`flow_raw` 使用既有两/四阶段 negotiation-flow 合同。`loss_raw` 为 UTF-8 JSON；拒绝重复键、非有限数值、附加/缺失字段。新输入没有修改线上消息 Schema，闭合验证直接由候选适配器执行。

根对象恰有五字段：

- `recordVersion` 固定 `RDINP-V05-INDEXED-FLOW-LOSS-V1-CANDIDATE`。
- `qualificationStatus` 固定 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
- `sourcePhasePlanSha256` 等于外部固定 plan SHA。
- `negotiationFlowSha256` 等于外部完整 flow bytes SHA。
- `phases` 与 flow 完整阶段数及顺序相同；每行恰有 `phaseId`, `requestDropped`, `responseDropped`。

每个 requestDropped 位对应该阶段 initiatorEgress 的同序发送事件；每个 responseDropped 位对应 responderEgress 的同序发送事件，**不是 arrivalResponseMappings 的同序行**。仅接受严格 JSON boolean，每条发送恰一位。计划、flow、loss 输入分别限制 16 MiB、64 MiB、1 MiB，属于解析防护，不是获批 MTU、运行时 WCET 或网络硬界。

## 连接与适用范围

先真正委托固定 Python negotiation-flow 审计；再要求每个请求发送索引恰有 0 次到达（dropped=true）或 1 次到达（false）。相同原始 bytes 的其他发送不能替代这一发送索引。沿用旧双向 loss 的**无网络复制** profile；三流 shape 单独接受的复制 arrival 不能自动进入此 profile。

按 responderEgress 顺序构造旧 helper 的 request/response pairs，调用原 `audit_bidirectional_exchange_loss_bytes`，保留其完整结果。输出每个请求发送、arrival、响应发送的索引关系、原 bytes SHA 和 loss 位；所选响应必须在其确切 `selectedResponseEgressIndex` 上报告送达。不得以“相同响应 bytes 在其他位置送达过”替代。

`indexedFlowLossAuditValid=true` 仅表示这些有限调用者记录连接自洽。`requestLossBoundsHeldInGivenTrace` / `responseLossBoundsHeldInGivenTrace` 分别保留本段观测是否满足 B；三次连续 loss 在 B=2 候选下可以是**有效记录但界不成立**。这不是未来 loss 界资格，也没有证明 deadline、terminal knowledge、资源效果或实际网络送达。

仍只覆盖结构完整的两阶段拒绝或四阶段提交输入；不替换旧 pending COMMIT / RECOVERY_REQUIRED 接口。没有 trace 时间戳或 SQLite ledger 连接，没有身份签名验证、独立 Node 适配器对照、跨主机验证或 capture completeness。所有 19 项资格字段保持 false。

## 证据与有限覆盖

[实际新单元运行](local-run-v1-20261008.json)：8 unit / 2.615635 s / exit 0，failure/error/skip 为 0；41 记录，8 接受、33 拒绝，其中 8 为私有文件读入漂移控制。257 来源 pins 前后相同。24 次原组合审计、31 次原双向 loss 审计调用的完整输入 bytes 和输出归档；未运行旧单元套件或任何实验。

覆盖两种完整分支、相同 attempt bytes 的多次发送、单方向两个初始丢包、请求/响应三次连续丢包超界、两个分支响应发送重排的所选事件、严格位类型/长度、阶段顺序、外部摘要和闭合形状。重排用例使用相同响应 bytes，但事件索引不同；**尚未比较不同 response bytes 的重排和独立 Node 新适配器实现**，不声称 exhaustive coverage。

两个反例中的旧 helper `valid=true` 已实际调用并保存；请求反例的旧结构组合审计也通过。旧 helper 的 multiset 合同本来没有这些事件索引，不能把局部通过误报为旧实现违反它的合同。响应反例同时复算 bytes membership 为 true，但**没有调用旧 trace loss API**，只证明 membership 无法标识所选具体发送。

复核脚本只重算上述保存的候选记录和实际 helper 输出、校验来源与既有证据，不启动 Node、端点或旧套件。初次复核字段误读（historicalReports，而历史清单实际为 historyReports）导致 exit 1；[失败源码完整 bytes、SHA 与修复记录](validator-repair-v1-20261008.json)保留，修正后不重跑新单元或旧实验。历史报告、既有索引 v27 和之前全部版本保留。下一步可做不同响应 bytes 的重排与独立跨运行时适配器对照，再连接 trace/resource；D7 新域桥接仍需负责人决定，D1–D11 / D/Rmax/C / 正式跨主机资格未取得。
