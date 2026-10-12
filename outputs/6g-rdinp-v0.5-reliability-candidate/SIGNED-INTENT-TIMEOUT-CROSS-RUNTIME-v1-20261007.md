# INTENT 超时双运行时同输入候选 v1

2026-10-07。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
本候选新增[独立 Node 实现](signed_intent_timeout_evidence_node_v1.js)和
[同输入对照](tests/test_signed_intent_timeout_cross_runtime_v1.py)，保留
[Python 子集接口](SIGNED-INTENT-TIMEOUT-EVIDENCE-v1-20261007.md)及原始证据。
不改变 wire Schema、消息类型、状态机终态枚举或线上超时/晚回复策略。

## 相同输入与实际覆盖

Node `auditSignedIntentTimeoutEvidence` 与 Python 相同十一项必需输入；
Node 使用 Buffer/数组，Python 使用 bytes/原生 list 或 tuple。两者接受
1/2 个 INTENT 阶段，最后 selected reply 缺失且该阶段无提供送达的回复。
Node 独立执行 JS 签名/消息/历史门禁、JS plan/trace 算术与多重集/连续丢包
审计，不调用 Python、SQLite 或资源执行器。公钥和损失/时间记录由调用者
提供；不是实际抓包或可信资源证据。

测试给双方提供相同原始 plan/trace/message/bindings 字节、全部有序请求
发送记录、到达回复映射与严格 boolean loss 标签。对接受输入比较：
共同顶层结论、原始 wire/domain manifest 与 JCS SHA256、有限 Q/S 界结果、
精确请求到达/回复数量、所有回复 wire 摘要、全部 signed exchange 审计。
Python 单阶段诊断包含额外 scope 数据，Node 不伪造其完整字段；只比较明确
共有投影，不把这种比较称为所有实现细节或全输入空间形式化等价。

Node 依赖 13 个 source pin，先复制原始 Buffer 和有界数组再执行子门禁；
84 MiB 私有字节总量/2 MiB 每 wire/128 KiB roster、每阶段 289 个条目为
本地工具容量，不是协议运行域参数。仍沿用子门禁更小的历史/到达字节限制。
这种私有副本不保证并发调用者的原子快照，也不保证恶意 JS proxy/getter 的
行为；对照域是普通原生输入。Python/Node 的语言原生错误类型不必相同。

## 正负例与证据边界

覆盖 JWS/COSE 四种 Q/S 组合、初始/replay、请求丢失/生成回复丢失、之前
REJECT、非 selected 请求/回复、重排、多重集/标签错位、错误 expected IDs
和公钥表、已丢请求坏签名、trace digest/attempt/result/count 错位、截止
时间边界、资源/终态错误升级、有限丢包界 true/false、空回复流的空真。
额外测试逐项 Node 13 个依赖漂移、8 个原生形状/类型错误、两端容量限制，
以及子门禁后修改原始调用者 Buffer/标签：本次仍只审计私有旧输入，下一次
使用被修改输入则拒绝。

严格 JSON 测试覆盖重复键、非法 UTF-8、浮点数、跨运行时安全整数越界和
孤立 surrogate。内容相同但 trace raw 布局不同仍接受，但生成不同原始
wire 摘要和 manifest，不能用逻辑 JSON 相同抹去原始编码差异。

两端均保持 30 项资格 false、资源 UNKNOWN、known candidate 空且不派生、
无资源 snapshot/co-record/执行许可。`actualTimeoutCauseEstablished=false`：
短有限序列、空真 loss bound 或声明的 trace 截止时间不证明真实适用条件
满足/违反；实际及时回复/完整发送调度/可信时间、D/Rmax 和未来界仍未验证。
单端 `nodeIndependentTimeoutJoinVerified` 仍 false；仅对照测试证明这组
输入上的双运行时一致，不在单端自报字段中伪装已完成跨端验证。

之前已签名决策与最终丢失回复可反映未知远端状态，不能从所给记录推导
本机已确认跨端一致拒绝或资源清理。最终提供送达但没有 selected reply 的
输入需要有收件时间合同，目前仅标本候选不支持，不判定真实协议非法。

## 报告与下一步

见[版本化报告](signed-intent-timeout-cross-runtime-test-report-v1-20261007.json)。
之前 487 项回归发生在新增超时模块之前；Python 原有 7 项专项另存，不能
把旧全量结果升级为当前全部目录覆盖。新对照组数是合成单元输入，不是
独立科学样本；Node 子进程工具超时不等于协议硬截止时间。

下一步为新的自动联合入口版本接入此超时分支，比较同一调用者输入 manifest，
严格拒绝单端失败/缺字段/资格抬高/结果分歧，并完整复验已知资源和恢复分支，
保持旧入口版本不变。晚到送达回复分支仍需版本化时间合同/负责人决定，
不得凭无时间记录的现有输入补出真实 D、Rmax 或新的线上终态。

[完整目标](../rdinp-final-goal-v1-20260924.md)仍未完成；D1–D11、D7 实际
无损身份链执行器、清理与多方协议、真实运行域及正式主机资格开放。
没有 owner 冻结/正式运行授权，没有访问远端或启动端点、relay、正式实验、
部署、sudo、namespace，没有输出/持久化测试私钥。
