# V0.5 单操作阶段三流：Node 独立关联实现 v1

2026-10-08，隔离的本地候选。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不修改原协议、生产 Schema/枚举或 D7 registry；不开展网络或端点实验。

## 接口与独立性

[auditPhaseFlowBytes](phase_flow_node_v1.js) 接收四个必填参数：plan Buffer、flow Buffer、外部 plan SHA256、外部 flow SHA256。代际、闭合字段、规范 Base64、128 KiB 单消息/16 MiB 源、非空流/289 条输入防护，与 [Python 三流候选](../rdinp-v05-phase-flow-link-candidate-v1/README.md) 的记录合同相同。这些上限不是获批 MTU、时域或实际网络规模。

Node 自行实现 attempt 顺序/稳定请求/同 attempt 原 bytes/新 attempt 的 messageId、nonce、signature value 去重，以及 pair 的角色反转、阶段/身份/attempt/JCS 请求摘要/稳定响应摘要绑定和三流索引/bytes/实际条数预算。Node 进程不启动或调用 Python。它复用三项已存在且固定 SHA 的 Node 工具：严格整数 JSON/JCS、完整固定消息 Schema 检查、阶段 plan 算术检查。不是全部算法从零实现，也不是密码学或签名验证。

Python 与 Node 的成功结果共用旧输出合同。输出中的 `messageAuditorSha256` 和 `auditorDependencySha256` 明确是共同的、只读保留的 **Python 合同参考 pins**，不能被读成 Node 实际执行 Python 的证明。实际运行的 Node 源及三个 Node 依赖在独立源码/记录中绑定；八项依赖在加载前和每次调用时检查。来源 hash 不是执行认证，`executionAuthenticated=false`。

CLI 标准输入为闭合的 `planBase64/flowBase64/expectedPlanSha256/expectedFlowSha256` 对象。输入封装无法解析或 Base64 非规范时，exit 2、stdout 空、stderr 给出错误；可解析的协议审计拒绝为 exit 0 的 `flowAuditValid=false` JSON，不能把进程 exit 0 当作协议通过。

## 实际验证结果

[保存运行](local-run-v1-20261008.json)：6 项有限本地 unit，10.389493 s，exit 0，failure/error/skip 均 0；203 项历史与本次来源 pins 前后相同。69 次实际 Node 子进程调用均保存完整 stdin/stdout/stderr bytes、Base64/SHA、命令、cwd、exit；61 次 exit 0、8 次封装拒绝 exit 2。

- 27 个旧普通字节向量：7 个成功、20 个拒绝，保持旧 bytes/SHA/Python 结果不变。旧记录中的 5 个 Python 文件读入漂移负控不是普通字节输入，不能直接拿它们的原 false 结果要求 Node 拒绝相同合法 bytes；原控制证据保留不变。
- 新增 4 个成功向量：响应 egress 重排、同 attempt 两条实际 egress、请求/响应 pretty JSON 原样贯穿各流。共 11 个成功结果，完整排序 JSON bytes 比较相同，包括操作 scope、每个事件的 wire SHA、索引、预算和资格字段。
- 共 42 个拒绝结果比较一致，新增身份/phase/attempt/请求 JCS/稳定 decision、receipt 摘要/消息 ID、nonce/attempt 缺口、回退、重用、同 attempt bytes 改动/来源 hash、未审阅 plan 自重算 hash 负例。仅比较拒绝决定、固定状态/版本及 13 项 false 门禁；**报错文本不要求一致**。
- 8 项依赖分别在私有 Node 进程中受控改动读入 bytes，均 fail closed；未修改实际历史文件。另 8 个 CLI 封装错误均明确 exit 2。

这不是所有 JSON 输入的语言等价证明。Node 的整数拼写/标量 Unicode 限制更严格；只报告上述有限向量的对照，不把数字精度或解析器边界差异藏在“跨实现完全一致”之下。不得把 69 个进程或重复向量当作 69 个科学独立样本。

## 仍未建立的性质

成功只说明调用方提供的单操作、单阶段三流记录自洽。它没有捕获来源或完整性、真实 ingress/egress、有效验签、可信时钟、C/D/Rmax 硬界或资源 oracle。13 项相应门禁恒 false；四种 phase 的结构正例也不是一次完整四阶段协商。

实际到达/实际发送条目逐项计费，不能按 distinct attempt 折叠。arrivalCount<=A 保留旧候选限制，没有另选网络复制/放大模型。重复到达各需独立 response egress 条目；不存在捕获记录不能证明响应真实发出且及时。

[报告](test-report-v1-20261008.json)绑定实际结果；[保存证据只读复核器](validate_saved_node_flow_v1.py)检查完整进程 bytes、所有成功输出、拒绝门禁及历史 pins，不重跑旧 unit 套件或 Node 进程。运行新 unit 时须使用新的 `--evidence-output` 文件名；runner 独占创建，禁止覆盖。

首次只读复核器按标签匹配旧向量，遇到两份同名 `malformed-initiatorEgress` 负例而失败（exit 1）；这是复核器关联缺陷，不是协议 unit 失败。现改以 `(label, flowSha256)` 定位再比较完整 bytes。[修复记录](validator-repair-v1-20261008.json)保留失败工具记录、原复核器完整 Base64/SHA，未覆盖失败证据、未重跑 Node unit。

[V0.4 单方向勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)仍有效；[V0.5→D7 操作域选择卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)仍待负责人，正向新登记分支未推进。D1–D11、真实跨主机资格与完整交付目标均未完成。
