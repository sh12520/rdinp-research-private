# V0.5 提交租约尾段审计 v1

2026-10-08，隔离本地候选。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不修订原账本、生产 Schema/枚举、D11 终态、恢复阶段、D7 登记或已声明计划参数。

## 本次实际发现

原 [资源账本](../6g-rdinp-v0.5-reliability-candidate/resource_ledger.py) 在 handle_commit 的资源转换前复查租约；已有负例覆盖从首次时间读取到复查之间跨越到期点，正确返回 COMMIT_NOT_APPLIED。
该检查并未覆盖 **最终复查→状态写入→事务持久提交完成** 的完整尾段。

[七项新 unit](test_commit_tail_v1.py) 使用原账本与原 fixture，真实临时 SQLite 事务、数据库重开和原 COMMIT_REPLAY；仅通过包装器推进受控假时钟，不修改原 SQL、状态转换或租约检查。真实存储路径不等于真实耗时测量、断电证明、外部控制器或网络实验。

[最终运行 v2](local-run-v2-20261008.json) 为 7 tests / 0.754314 s / exit 0；failure/error/skip 均 0。192 个历史与本次源码 pins 前后相同。保存 8 条受控 SQLite 路径观察，其中只有 5 种不同 timing witness bytes；重复正控不算独立证据或科学样本。四个反例均在真实重开后仍为 CONFIRMED，原语义回执重放不变、COMMIT_APPLIED 效果恰一次。每条另存完整序列化 SQLite bytes/SHA、回执/重放/账本/事件/不变量审计，供独立核验，不仅保存布尔摘要。

[初次运行 v1](local-run-v1-20261008.json) 的 7 / 0.518004 s 记录也保留；仅缺新增的数据库及完整状态快照，不能混同 v2。唯一改变的本次 test 源保存在 [SHA 匹配原运行的快照](source-snapshots/test_commit_tail_v1-before-db-capture.py)，旧协议源不变；两个运行计数不合并。

| 注入位置 | 最终复查相对到期 | 状态写入返回 | 持久提交返回 | 严格到期性质 |
| --- | --- | --- | --- | --- |
| 无尾段推进，正控 | -10 ns | -10 ns | -10 ns | 此观察符合，不证明 WCET |
| 写入前推进 1 ns | -1 ns | 0 ns | 0 ns | 等于边界，不满足严格早于 |
| 写入前推进 2 ns | -1 ns | +1 ns | +1 ns | 状态写入已过边界 |
| 持久提交内推进 1 ns | -1 ns | -1 ns | 0 ns | 状态写入早于，但持久完成不早于 |
| 持久提交内推进 2 ns | -1 ns | -1 ns | +1 ns | 状态写入早于，但持久完成迟到 |

ns 是受控向量单位，不是声称测得 SQLite 的 1 ns 执行时间。原资源 inspect_invariants 在这些 CONFIRMED 路径可 valid=true，但 hostTimingQualified=false；状态/摘要自洽检查没有承诺核验每条历史提交的线性化截止时间。该结果明确了已记录的 OPEN 尾段义务，不把它称为已获资格实现的漏洞。

## 四输入审计接口

[audit_commit_tail_bytes](commit_tail_audit_v1.py) 必填 phase plan bytes、observation bytes 和两项外部 SHA256。当前 phase plan 固定原始代际 SHA；observation 使用闭合的合成服务器本机时域字段，safe integer、顺序、上下文和通过的 final check 均须核对。

`observationAuditValid=true` 只表示观察输入及算术自洽。状态写入与持久提交的 strict-before-expiry 分类分开；迟到/相等返回反例分类而非删除记录。全协议/真实时域/资源租约资格/冻结/实验许可永远 false。

同一服务器本机时域下，若最终检查 t_r 与租约到期 t_e 已有可信绑定，要把检查提升为持久完成保证，尚需完整尾段硬界 T_commit：

`t_r + T_commit < t_e`，且实际权威线性化/持久完成被该界覆盖。

观察到一次 `t_done - t_r` 不产生 T_commit，观察最大值也不是硬界。外部资源控制器的效果与 SQLite 若不能共同原子化，须另给线性化/持久性/恢复或补偿合同，不能挪用此表。此必要义务没有选定线上安全策略；不自动添加新守卫、拒绝码、撤销已提交效果或冻结时间参数。

## 与其它截止时间的区别

[原资源合同](../6g-rdinp-v0.5-reliability-candidate/RESOURCE-LEDGER-CONTRACT.md) 的 lease anchor 为持久预约前的保守服务器采样，当前例子 lease 2100 ms、客户端 terminal 2000 ms、cleanup G=50 ms。[释放 sidecar](../rdinp-v05-lease-expiry-scheduler-candidate-v1.md) 的 J+X<=G 只约束未提交预约的到期后清理；不能约束此前 COMMIT 尾段或释放 CONFIRMED 资源。

本次无跨主机时钟转换或客户端截止比较，不能把 server expiry 与 client terminal 的绝对时刻相减。本地迟到 COMMIT_REPLAY 稳定读取仅是账本恢复证据，不意味着四阶段按时交付或新恢复消息已经获批。

在本目录运行 `D:\Anaconda3\python.exe -B run_local_tail_audit_v1.py --evidence-output <新的版本化文件名>` 仅执行本次七项 finite unit；入口独占新建生成证据，不覆盖旧记录，不发现或重跑历史完整套件。
前轮 [B0↔V0.5 独立域选择](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md) 仍待负责人决定。完整目标、D1–D11、真实 D/Rmax、硬时延与正式跨主机资格均未完成。
