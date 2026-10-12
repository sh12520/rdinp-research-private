# D7 四层本地回归入口 v1

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
[完整目标](../rdinp-final-goal-v1-20260924.md)不缩小；不是协议冻结、实验授权或发布 manifest。

## 实际可执行的入口

在本目录运行：

```powershell
D:\Anaconda3\python.exe -B run_regression_v1.py
```

[入口](run_regression_v1.py)固定执行四个独立 Python 子进程，依次核验：

| 层 | 固定套件 | 本轮实际结果 |
| --- | --- | --- |
| 原始账本身份 | [raw](../rdinp-v3b0-d7-ledger-identity-candidate-v1/README.md) | 11 项 / 12.458953 s |
| 原始账本→完整 block | [block](../rdinp-v3b0-d7-identity-block-candidate-v1/README.md) | 13 项 / 10.243499 s |
| 独立 Node raw→block | [Node](../rdinp-v3b0-d7-identity-node-candidate-v1/README.md) | 17 项 / 52.508198 s |
| 原始输入→七字段完整评价 | [evaluation](../rdinp-v3b0-d7-identity-evaluation-candidate-v1/README.md) | 21 项 / 57.127246 s |

每层 exit 0，无 failure/error/skip；入口外层 135.666677 s。
[本轮原始子进程字节及完整诊断](local-run-v1-20261008.json)保留 stdout/stderr
的完整 Base64/SHA、实际退出码、命令/cwd 和子层摘要。
完整过程由实际工具 session 89369 观测到终态 exit 0；没有在 live 期间重启。
时间是本次软件回归耗时，不是协议 D/Rmax/处理成本硬界。

[固定来源清单](source-manifest-v1-20261008.json)含 188 个去重源码/Schema/历史报告摘要，
清单本身在入口中固定 byte pin；再捕获入口、控制测试和清单自身，共 191 个 run pins。
执行前、每层前后、最终阶段逐次核验。清单固定的是当前候选版本，
**不是**统计 M/N/独立单位或生产参数冻结。自采样 SHA 和一致字节不构成执行认证。

没有跨工作区 discovery、命令参数注入、跳过层、自动修复、失败重试或历史成功结果替代。
坏输入、缺 Node、失败/跳过/错误计数、源码漂移、输出合同不符即停止；
当前已观察的原字节保留，未执行的后续层标 NOT_RUN，不伪造 exit 码。
`--fixed-child raw|block` 只供两个固定 Python 套件的独立子进程使用，
不能替代完整入口。套件可能创建本地临时 fixture/SQLite 文件；不是端点或实验重跑。
进程观察超时不等于终态；外部观察者必须继续等同一 handle，不能因此重启。

Node 层实际顶层 journal 91 条：89 次 raw CLI、2 次 inline；23 个 valid block，
22 个全字节独立比较，18 PASS/5 FAIL，66 个拒绝，含 4 个 typed missing。
两次 inline 分别是九项 pin 负控、十三项解析/Schema 检查。
评价层 journal 46 条：45 次 raw CLI、1 次六项 pin 负控；
19 次实际 Node valid、26 次拒绝，3 次评价含未配完整 bundle。
19 包含四次“Node 实际返回成功后，再损坏给 Python”的负控，
不代表 19 次 Python 发布成功；嵌套上下文 Node 进程不计入顶层 journal。
计数按记录重新计算，并与固定 fixture 观察覆盖对照，防止汇总错误或一致性漏记。

四层测试计数**不能合成一个协议测试总数**，也不与历史 513/22/executor10 相加。
这些历史套件仅核验 pins，本轮没有重跑它们；旧运行、Schema 和失败证据原样保留。

## 入口自身的负控及开发证据

[14 项控制测试](test_regression_v1.py)：7.994 s / exit 0 / OK。
调用替身明确为 CONTROL_NOT_EVIDENCE，纵使四个模拟结果全部通过，valid 仍为 false；
公有入口只绑定实际 subprocess.run。覆盖 manifest/source drift、运行中漂移、
缺 Node、真实 nonzero、失败/skip/布尔冒充计数、资格提升、坏 JSON/UTF-8/重复键/
nonfinite、spawn 失败、Node journal/汇总/一致性漏记、路径逃逸及禁止跳过选项。
不会把读入的历史 Node journal 当成本轮实际运行证据；实际四层结果另行取得。

首轮 14 项 / 8.375 s / exit 1 / 一项 error：负例错误删除了第一条 inline 记录，
再按 CLI 读取 valid。修复为选择第一条实际 CLI；原 coverage 断言保持不变。
[失败记录及两份完整源快照](development-failure-v1-20261008.json)保留，
没有修改协议实现或放宽验证条件。

## 四阶段证明桥接审计

[证明边界对照](PROOF-BRIDGE-v1-20261008.md)、
[只读算术/结构检查器](audit_proof_bridge_v1.py)、
[实际审计结果](proof-bridge-audit-v1-20261008.json)核验 16 个 source pins。
它比较已存在的两套合成合同，明确列出八项未闭合义务；不创建新线上字段。
[五项边界检查测试](test_proof_bridge_v1.py)：0.190 s / exit 0 / OK；
即使算术 valid，fullProtocolQualified/protocolProofComplete 仍 false。
它们独立于四层回归和 14 项入口控制，不合并计数。

`sourcePlanSha256` 在 D7 block 中指 D7 七字段计划，不是 V0.5 phase-plan；
42 字段 raw 不要求 V0.5 phaseId，11 字段 block source bindings 也没有
V0.5 phasePlanSha256。单操作指标 PASS 不能经单位换算升级为四阶段时限、
资源可行性、原子终态或真实主机资格。

[负责人记录](../rdinp-v3b0-owner-decision-intake-v2-20260924.json)仍三项 false。
D1–D11、旧 Profile/Schema 常量冲突、R2+L2、真实 D/Rmax/时钟/信任/capture/
资源/多方/跨主机资格不变；[V0.4 Day60 勘误](../rdinp-v04-bidirectional-retry-erratum-v1-20260924.md)有效。
无生产 Schema/枚举迁移、远端、正式实验/矩阵、部署、sudo/namespace。

下一步：独立候选的 V0.5 phase-plan/签名消息与 D7 raw 身份来源连接，
先设计明确的源字节/时间端点合同和负例，不能把 claimMetric 表当作四阶段证明。
涉及线上终态、latch、科学参数或运行域放行的分支仍停在负责人决策；全目标 active。
