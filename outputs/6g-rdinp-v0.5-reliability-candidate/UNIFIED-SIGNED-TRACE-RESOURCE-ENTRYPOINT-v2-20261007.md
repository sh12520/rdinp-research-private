# 自动签名/trace/loss/资源证据联合入口 v2

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
这是本地协议参考审计接口，不是 HTTP 服务/资源执行 API；不冻结 wire
Schema、枚举或 D1–D11。保留[旧入口](UNIFIED-SIGNED-TRACE-RESOURCE-ENTRYPOINT-v1-20261007.md)、
[独立超时审计](SIGNED-INTENT-TIMEOUT-CROSS-RUNTIME-v1-20261007.md)和全部原始证据。

## 三分支共同入口

[Python V2 实现](cross_runtime_signed_trace_resource_v2.py)保持同名函数
`audit_cross_runtime_signed_trace_resource_bytes`，十二个必需参数：原始 plan
bytes、trace bytes、selected pairs、request histories、request loss labels、
arrival/response mappings、response loss labels、caller public-key bindings
bytes、expected negotiation ID、expected initiator ID、expected responder ID、
resource archive bytes 或显式 `None`。拒绝 live ledger 或隐含省略资源参数。

| trace 分支 | 第十二参数 | 本地证据与输出 |
| --- | --- | --- |
| RESOURCE_COMMITTED / RESOURCE_REJECTED | 同一不可变资源归档 bytes | 委托 pinned V1 双运行时同归档检查；Python SQLite replay，Node projection，不升级真实远端资格 |
| RECOVERY_REQUIRED | None | 委托 pinned V1 恢复检查，不用后来资源快照升级 UNKNOWN |
| ASSUMPTION_BOUND_EXCEEDED | None | 自动执行 Python 和独立 Node INTENT 超时 join，比较同输入证据，不派生 known candidate |

仅在完整接受后设置 `selectedEvidenceBranch` 为 KNOWN_RESOURCE、
RECOVERY_REQUIRED 或 INTENT_TIMEOUT。失败顶层不暴露已知 candidate、manifest
或 agreed evidence；子诊断可能保留局部成立的事实，但不能当外层接受。
已知资源分支将完整投影一次性发布，缺字段时不留下部分写入的 candidate。

## 超时自动交集

超时调用 [closed Node byte runner](signed_intent_timeout_node_runner_v1.js)：
仅 stdin JSON 及精确字段，无路径、ledger、资源归档或端点参数。contract
为 `RDINP-SIGNED-INTENT-TIMEOUT-RUNNER-V1-CANDIDATE`；canonical base64 wrapper，
duplicate-key/Unicode/integer JSON 门禁和严格 boolean 标签保留。stdin
116 MiB、stdout post-capture 16 MiB、单次 Node 30 秒均是本地工具容量，
不是协议时限/硬界或进程内存隔离。去除 NODE_OPTIONS，shell=False；缺
Node、进程失败/超时、无效输出或 exit/valid 不一致均拒绝，无单端 fallback。

入口先验证 46 项依赖 pin，并取有界原生输入私有副本；各子门禁与外层
证明复算使用同一副本，不在调用子门禁之后重捕获原始可变容器。这不是
并发调用者的原子快照。最后无提供送达回复的 INTENT 初始/replay 子集
沿用原候选限制，晚到送达回复仍需要版本化收件时间合同。

接受必须满足双方完整 signed exchange/history/prefix/trace 子门禁。
双方 30 项资格必须明确 false，嵌套存在的同名资格也不能升高；不同子
接受 scope、资源已知态、SQLite 等价、自报真实超时原因均拒绝。
比较共同顶层字段、全部 signed exchange 投影，以及每阶段明确共有 loss
投影。双方返回相同 manifest 并不足够：外层从实际私有 caller graph 重建
domain/raw SHA256/身份/全部发送与回复/标签并重算 digest，拒绝“两端共同
指向别的输入”的结果。有限 loss 投影和汇总同样由实际标签/计数再算，
拒绝双方共同错误计数或共同伪造 finite-bound 汇总。

已知/恢复分支也在 V2 复算 actual-input manifest，再原子发布旧入口的
证据投影；旧 V1 的 same-archive/known/recovery 合同不修改。V2 不发明
另一套资源 ledger、cleaner、terminal latch 或 HTTP 协商实现。

## 科学结论不升级

所有路径保留资源 UNKNOWN、30 项资格 false、`actualTimeoutCauseEstablished`
及 `fullInputFormalEquivalenceProof` false。超时 successful join 仅说明本组
提供记录与现有 trace 标签一致，`timeoutCrossRuntimeAgreementVerified` 是
本次合成输入上的一致性，不是未来适用条件或全输入形式化证明。
短有限流和空回复流可满足有限 loss 界，却不证明规定调度已执行、及时
生成回复、真实时钟/捕获来源或实际超界原因。资源 snapshot/projection
的内部一致性不能替代信任根、原始 host、时钟桥和原子资源效果证据。

## 验证与范围

[新增专项](tests/test_cross_runtime_signed_trace_resource_v2.py)覆盖三分支、
四种签名组合、不可变归档、pending COMMIT、禁止资源升级/缺归档、子
门禁缺失/抬高、同一伪造 manifest/finite projection、可变 caller 私有
图、缺 Node/坏退出码/输出/超时、46 个 pin 漂移和 closed runner 负例。
其中 NODE_OPTIONS/序列化探针使用一个 mocked Node 接受结果，不算
独立运行时验证；所有 mock 合同控制不是独立科学样本。

开发验证曾有一处测试方法范围错误：修改后输入拒绝断言被放到正常输入
的 runner 测试末尾，修复为原 mutation 测试内并保留同一断言。该失败
必须进入[报告](cross-runtime-signed-trace-resource-test-report-v3-20261007.json)，
不是删负例或放宽协议条件。最终专项结果以实际终态为准。

前置[502 项全量报告](signed-intent-timeout-cross-runtime-test-report-v2-20261007.json)
在 V2/runner/新增测试之前启动，完整日志已核实，但不覆盖本轮新文件。
V2 联合专项不代替新版全目录回归；两份报告独立记录范围和进程，不合并
冒称一次完整通过。后续继续未知晚回复时间合同、失效 INTENT、资源
清理/恢复与多方义务，依赖负责人选择/真实资格的分支停止并请求输入。

[完整目标](../rdinp-final-goal-v1-20260924.md)不变。D1–D11 和实际 D/Rmax、
D7 执行器身份链、正式跨主机资格未关闭；没有生产 Schema/枚举变更、
负责人冻结、远端/端点/relay/正式实验/部署/sudo/namespace 或测试私钥落盘。
