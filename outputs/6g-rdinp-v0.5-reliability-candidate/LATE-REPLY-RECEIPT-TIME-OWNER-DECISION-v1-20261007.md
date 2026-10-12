# 晚到回复与截止线性化：收件时间合同待决卡 v1

2026-10-07。评审提案，非冻结/线上变更。
状态 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)不变。

## 当前证据缺口

[消息 Schema](negotiation-message.schema.json)只有发送方 createdAt（date-time），
没有客户端收件/验签/语义裁决的单调时间事件。发送方的签名时间不能证明
接收方已收件，跨主机时间不能直接相减。
[trace 审计](negotiation_terminal_trace.py)要求成功阶段
`startMs <= completedAtMs < startMs + phaseDeadlineMs`；
[四阶段条件证明](../rdinp-v05-four-stage-conditional-proof-v1-20260925.md)
把请求计划发送到响应经验证可裁决的完整成本纳入 C_i。
它们只检查合成声明，没有建立真实收件点或终态 latch 的事件来源。

[当前 timeout 审计](SIGNED-INTENT-TIMEOUT-EVIDENCE-v1-20261007.md)保守地
不支持最后阶段提供已送达但未选择的响应；Python 与 Node 仍拒绝此子集。
这不是证明实际协议中的晚回复非法，也不能将“晚到”改标为物理丢包，
或把它转换成 RESOURCE_REJECTED。COMMIT 可能生效时仍不能由超时推断无效果。

## 三种选择与互操作影响

| 选择 | 成功裁决的截止判定 | 所需补充 |
| --- | --- | --- |
| A：按原始收件点 | 原始 ingress 严格早于阶段截止，允许验证完成稍后 | 仍须验签后才动作；必须另规定验签和终态发布余量、截止后队列处理与 latch 次序，修订当前 completedAtMs/条件证明，不能将未验证内容当成功 |
| B：按验证且语义裁决完成点（推荐） | 已验签、身份/请求绑定和语义裁决全部完成，严格早于阶段截止；相等不算成功 | 最贴近当前 trace 和 C_i 定义；明确客户端单调事件点和截止/latch 串行化，保留 ingress 用来解释排队或晚到 |
| C：暂不支持晚回复证据 | 保持现有 timeout 子集，额外响应仅独立归档 | 最小当前变更，但没有关闭收件时间义务，不能作为最终协议的完整接口或可达性证明 |

建议负责人选择 B 作为下一版**规范候选**，并明确 timeout latch 后的有效
晚 INTENT/COMMIT 响应只增加恢复/诊断证据、不回滚已经发布的本机终态。
具体是否允许单独的有界恢复 API 和其资源效果，仍须与失效 INTENT、
lease/fencing、认证与恢复截止合同一起决定；本卡不新增消息、枚举或终态。
不建议仅为了使当前 timeout 测试可接受而选 C。

## 可复算边界证据

[有限算术检查](late-reply-receipt-time-boundary-probe-v1-20261007.json)
枚举同一理想化单调时域下 `0 <= ingress <= verified <= 4` 的 15 对时间，
固定 toy deadline=2。按 ingress 判定 9 对早于截止，按 verified 判定 3 对，
6 对结论不同；最小示例 ingress=1、verified=2，前者满足而后者不满足。
Python/Node 分别复算同样计数。此 0..4/2 仅构造反例，不是建议参数、
测量值、概率、统计样本或真实硬界；一般区别由
`ingress < deadline <= verified` 直接给出，不依赖有限枚举替代一般论证。

| 本机事件次序（仅在时间来源已证明时） | B 的候选解释 |
| --- | --- |
| ingress <= verified < deadline | 有资格进入成功裁决；还须响应选择、签名、幂等、阶段/预算与终态发布合同，不自动成功 |
| ingress < deadline <= verified | 网络收件可能及时，但验证/裁决未及时；不能按收件点回填 completedAtMs |
| deadline <= ingress <= verified | 晚收件；保留真实送达，不改写成 drop |
| 验证失败、遗漏事件、时钟重启或不确定区间跨越截止 | 不足以证明及时成功；不补造超界原因、权威拒绝或资源无效果 |

`verified` 在此专指已完成全部必要身份/签名/关联/语义裁决，而不是单纯
密码验签函数返回。原始 PCAP timestamp、应用收件、队列取出、裁决和
终态发布是不同事件。毫秒取整可能丢失严格边界；正式合同必须记录时钟
精度/区间和换算误差，不能假设整数 timestamp 自带资格。
物理到达与 deadline eligibility 分开计量；丢包界作用于实际消息流，
晚到数据报仍消耗发送/响应预算。

## 最小版本化证据接口提案（不修改现有接口）

先提供单独 receipt-observation sidecar，再由新 joined API 显式接收。
不得给原十二参数入口暗加可变对象/隐含时钟。拟议 sidecar 必须闭合字段，
绑定 exact plan/trace/caller-roster/raw-request/raw-response SHA256、
negotiation/operation/phase/attempt、接收者与 capture 事件身份；
重复同一 raw reply 的**不同收件事件**应分别编号，不能只按消息摘要去重。

每个本机阶段记录同一 clockDomain/bootIdentity/anchor、phase start、
已绑定的 deadline、原始 ingress、验证/裁决完成、latch、终态发布事件。
clock、捕获、完整性、认证与资格字段保持 false/OPEN，除非取得独立门禁。
不将 caller 自报“所有收件都完整”当证明；真实运行必须提供遗漏/重复/
重排、进程暂停/重启与可信捕获来源证据。不同时间域须另有已证明的桥，
服务器 reservation lease 不能直接混用客户端 phase 时刻。

共同 manifest 应绑定全部事件原始输入，不只绑定被选中的响应。
双方相同输出仍需外层从实际输入重建，避免两端共同漏事件/错选时间点。
仅消息签名不认证本机收件时刻；sidecar 签名也不证明其内容是真实测量。
响应 bytes 到 ingress/验证事件的绑定、有限本机算术一致性与真实时间资格
应分别输出，任何一层 valid 都不能替代下一层。

## 下一步门禁与停止点

负责人需确认 A/B/C，B 还需确认严格小于边界以及 latch 后仅追加诊断/
恢复证据、不改原本机终态的范围。选择前不扩展当前 timeout 接受域、
不修改生产 Schema/枚举、terminal trace 或资源账本。
批准后才版本化最小 closed sidecar、Python/Node 同输入参考检查和 joined
接口，并测试 cutoff-1/cutoff/cutoff+1、先收件后验证超时、缺事件、
重复到达、时钟重启、区间跨界、latch 后收到不同资源决定以及 COMMIT
已生效但回执晚到。将这些本地测试与真实时钟/捕获/host 资格严格分开。

当前 513 项回归 session 66259/PID 95076 仅覆盖启动时测试目录，
本卡及 toy arithmetic 不是新增已通过的 unittest 方法。
[旧候选报告](cross-runtime-signed-trace-resource-test-report-v3-20261007.json)
与原始证据全部保留；该分支停在待决项，回归观察和其他不依赖此决议的
本地工作可继续。无远端、端点/relay、正式实验、部署、sudo/namespace。
