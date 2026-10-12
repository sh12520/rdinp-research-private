# Candidate-2 最小修复：独立路径审查与证据边界

审查对象只限 A-B01/A-B02。依据冻结运行 `runs/20261008T122605Z-5d47e005/source/` 的实际源码，不依赖旧报告的通过结论。此为另一路径的静态推导及保存结果复算，非独立人员认证、全程序形式证明或 B 资格。

sourceSnapshotId: `sha256:ac7e4de2cf4ff537ae38db1ad3df79863bac1b29274be741f2b59ca662288b0d`
runArtifactId: `sha256:a52bf8d6e10a6dc921455f09ff46b9ac503d82fd7df8aab6451206796b1181e6`

## 1. A-B01：从反例到可消费 winner 的边界

原反例：暂存响应写入正式内存/SQLite → post-store ClockError → 普通 REQUEST_FAILED → 后续时钟恢复 → 主循环读出残留 winner 并推进。Candidate-1 原源码与原验收失败报告保留，未修改。

新路径（initiator.py:34/60/88–121）：

1. 签名及关联验证完成；在同一 cv/RLock 内核对终态与已有证据。
2. 合法 RECEIPT 先单独持久保存 effectKnowledge；不是等待 phase winner 才认识效果。
3. 将响应选择写入私有 deepcopy draft；此时 self.state/self.winners/SQLite 均无该暂存选择。
4. post-draft upper sample 必须成功且 `< cutoff`；ClockError 丢弃 draft，持久记录 sticky fault 并通知主控制器。
5. 只有合法 upper 后才将 draft 写入客户端 SQLite；持久成功之后才设置正式 self.winners。
6. 主控制器在发送、等待退出及阶段推进前检查 sticky fault；其 ClockError 分支 fail-closed。后续正常 tick/旧 attempt/竞争响应不恢复控制流。

这里 post-store 是私有草稿存储后的上界验证，不把 SQLite 持久化、锁存和发布合成一个事件。PHASE_WINNER_LATCH 表示已验证的选择时点；PHASE_WINNER_PERSISTED 是后续持久化返回；主循环只能在二者完成后消费。持久化时钟成本计入 d_i 或末阶段 V，不能由一个 earlier latch timestamp 冒充完成持久化时刻。

分支审查：

| 中断/异常位置 | 可留存状态及控制结果 | 证据或限制 |
|---|---|---|
| 私有 draft 前/upper 失败 | 没有正式失败阶段 winner；合法 receipt 仍可保留；sticky failure | INTENT/COMMIT/确认三项单次 ClockError、抢占与并发 attempt；重开 SQLite |
| winner persist 抛出，未提交或实际已提交后才抛出 | 恢复 pre-winner 状态并写回 fault；不得进入下一阶段 | 单测试两个 fixture，均重新打开 SQLite，保留 COMMITTED |
| 私有 COMMIT draft 中 os._exit(25) | disk 已有 receipt、没有 COMMIT_INITIAL winner；只允许既有 offline recovery | 子进程返回 25 与 crash-client.sqlite；不等于断电资格 |
| 合法 winner 持久成功后、内存发布前崩溃 | disk winner 有合法 upper，非非法 ghost；重启不恢复常规 run | 静态路径，沿既有 recover_offline；不新增在线恢复 |
| cleanup persist 也永久失败或磁盘回滚/损坏 | 不保证 memory/disk 修复或按时发布；不得谎称已安全清除 | 现有 storage/scheduler 前提失效；未用有限测试证明此域 |

在健全持久化/串行器假设下，“非法草稿不可消费”的抽象路径推导成立；具体 Python/SQLite 路径为 TESTED_ONLY。不能将所有崩溃、存储故障情况提升为 PROVEN。原资源权威、端点和 Clock 实现未改动。

## 2. A-B02：不移动 start 的完整时间分段

`t0=startNs` 为初始 state 构造/持久化之前的不可变采样。`p0=INITIAL_READY.observedNs` 为首阶段 phase_start；I=p0−t0，包括初始持久化、start trace、进入首阶段串行器的耗时。不是重新采样 start。首阶段发现 I>I_budget 时，不发送任何请求，终态 ASSUMPTION_FAILURE/NO_COMMIT_SENT；不将此安全拒绝算为成功活性。I 等于预算可以入场，但每个 phase cutoff 和 publication 条件仍严格不等。

令 L_i 为合法 upper 锁存，P_i 为阶段调度起点；C_i 包含 due→L_i（签名/调度、网络、验签、receipt 持久化、草稿检查），h_i=(K_i−1)R_i+C_i。d_i=L_i→P_(i+1)，含 winner 持久化及必要 write-ahead；末阶段 V=L_last→queue publication，含最后 winner 和 terminal 持久化。不再给末阶段加一遍 d_last。由 P0<=t0+I_budget 归纳，L_i−t0 <= I_budget+Σh_0..i+Σd_0..i−1。该上界必须严格小于有效 cutoff；末阶段再加 V 必须严格小于相应 deadline。归纳本身不资格化实际成本。

示例配置不提高原 deadline/cutoff/R/C/lease/tail；仅显式增加 I_budget=100 ms（未资格 fixture）。独立算术如下：

| 阶段 | K / H(ms) | 累计 latch 上界(ms) | 有效 cutoff(ms) | 严格余量(ms) |
|---|---|---|---|---|
| INTENT_INITIAL | 4 / 240 | 340 | 1000 | 660 |
| INTENT_REPLAY | 4 / 240 | 600 | 2000 | 1400 |
| COMMIT_INITIAL | 4 / 240 | 860 | 3000 | 2140 |
| COMMIT_REPLAY | 4 / 240 | 1120 | 4000 | 2880 |

拒绝分支总上界含 V 为 700 ms <2500 ms；成功分支为 1220 ms <5000 ms（另有配置中的 safety margin）。四个阶段分别把 cutoff 缩到含 I 的累计等号，Contract 均拒绝；未增大 deadline 刷绿。I=99,999,999/100,000,000 ns 的实际双端 fixture 完成；I=100,000,001/900,000,000 ns 在发送前拒绝。有限延迟是注入边界，不是存储 WCET。

保守 lease 可行性 S 也包含 I_budget（start-based anchor 本就早于 reservation，故是保守而非假定租约已从 start 消耗）。示例 guard bound 从 811,000,000 ns 变为 911,000,000 ns，仍严格小于 10,000,000,000 ns lease。Authority strict-tail 最终检查与 durable-before-expiry 承诺一字未变，实际尾段/时钟/存储上界仍 CONDITIONAL。RTO 非退役与 K/H 计数未变。

## 3. 同版独立复核与负证据

- `static-review-v3/STATIC-SCOPE-REVIEW.json`：36 项，25 个 baseline pin、原 39 方法 AST 未变、核心模块未变、时间与 winner 顺序检查；精确差异见同目录 patch。
- `reviews/full-v1.json`：52 项保存结果、343 条签名 raw、168 个 SQL 请求/arrival 对齐、9732 次一致性检查；hash-consistent private latch 等号变异被拒绝。
- `reviews/independent-repair-full-v2.json`：另一离线程序独立核对 27 个源码 pin、原归档/封套、原 39+新 13 的精确方法集合、故障 SQLite 状态/I 与四阶段累计算术；3491 次检查，非新增运行。ghost winner、超 I 仍发送两个 private state 控制均拒绝。该程序不 import 实现、测试或第一复核器。
- 新故障边界均未出现失败阶段 ghost winner/后续阶段发送；COMMIT/确认失败仍保存 COMMITTED。旧 deadline 等号、抢占、迟到回执、unknown 和 strict-tail 回归继续通过。
- 六条故意前提违例保留：两条 INITIAL_BUDGET、CLEANUP_DISPATCH、CLEANUP、STRICT_TAIL、TERMINAL_PUBLICATION。不能把这些视为真实时限合格。

复核工具失败也保留：静态检查 UTF-8 默认编码、substring 错把 phase_start 算作 start；独立归档复核 v1 错将 post-seal 报告要求等于 earlier leaf copy。后者改为验证原 immutable 外部 delivery 的报告 pins；原 frozen source/run/archive 与 delivery 均通过。失败工具源及结果保留，不伪装为协议失败或删除记录。

## 4. 范围结论与风险

A-B01/A-B02 在本地候选范围建议 CLOSED_FOR_RESUBMISSION，不代表 Owner 已关闭或签署。未发现需要更改 G1–G6/immutable start/strict-tail 的新反例；无授权外扩展。新增一次 receipt 持久化会消耗 C，winner 持久化消耗 d/V，真实部署必须重新满足相应上界；不能照抄旧运行域资格。初始预算成为 required schema 字段，且 revision/domain/Schema ID 升版，不向旧 DB/旧签名协议静默兼容。

具体保存结果有限；反复 stress、OS/网络/硬时限认证、生产授权、断电/介质故障均不由本轮通过。A 是否接受仍由 Owner 决定；BQualified=false，releaseApproved=false。
