# Day46 strict analysis — replicated-resource deterministic deadline closure

## Question and preregistered decision rule

在有界无线时延、连续丢包、处理、时钟误差和单进程重启条件下，复制决定到双资源终态能否由同一个解析截止时间覆盖？预先规则要求144个Profile×4类模式转换×10场景共5760个样例全部满足精确预言机。

## Data and integrity

生成5760行且主键`(profileId, sourceProfileId, scenario)`为5760个。所有时间字段来自Profile公式，不读取墙钟。代表性签名证明线长3076字节，分片数严格等于`ceil(W/M)`。

## Main result

门禁通过5760/5760。认证截止上界范围为168–1170 ms。正常、协调器恢复和资源恢复三条路径逐Profile取最大值；主导路径计数为：{'resource recovery': 144}。

结果分布为{'COMMIT': 3456, 'REJECTED_NO_QUORUM': 576, 'REJECTED_TIME_BUDGET': 576, 'ASSUMPTION_BOUND_EXCEEDED': 576, 'PROOF_FRAGMENT_COUNT_MISMATCH': 576}。COMMIT仅用于界内原子完成；无法定人数与预算不足均在PREPARE前拒绝；B+1路径报告假设失效且不声明终态原子完成。

## Boundary interpretation

截止相等、少1毫秒、无法定人数、B+1和分片数不一致五个关键门禁均为576/576。相等使用闭区间语义；少1毫秒不允许通过“尽力而为”偷偷占用资源。

## Reliability and determinism

这里的确定性是条件保证：只要执行环境满足签署Profile中的上界，正常和规定的单故障路径在认证截止前收敛。B+1不是实验失败，而是前提不成立后的fail-closed分支。它保证不谎报完成，却不保证已经PREPARED的资源此时具有原子终态。

## Limitations

3076字节来自Day45一个代表性JWS证明，不覆盖所有证书字段增长与编码实现；重启上界是Profile输入，不是操作系统测得WCET；固定三副本、诚实密钥、单协调器或单资源崩溃，不覆盖拜占庭、多重并发故障、成员重配置与永久分区。

## Protocol consequence

新增`REPLICATED_RESOURCE_TIMING_PROFILE`和`REPLICATED_RESOURCE_TIMING_RESULT`，准入必须使用三路径最大值。实现必须区分`REJECTED_TIME_BUDGET`、`REJECTED_NO_QUORUM`、`PROOF_FRAGMENT_COUNT_MISMATCH`与`ASSUMPTION_BOUND_EXCEEDED`。
