# V0.6 固定成员双波请求—回复接口（隔离候选）

状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。此合同不选择 HTTP/UDP 承载、生产认证方式或线上错误枚举，也不表示方案 B 已获研究负责人批准。

在已认证、已固定成员与单资源权威的前提下，协调者对成员 `j` 的两个抽象操作为：

| 操作 | 请求 → 唯一可计入响应 | 响应必须证明的局部事实 | 不得推断 |
| --- | --- | --- | --- |
| `ExchangePrepare(j, attempt)` | `GROUP_PREPARE → GROUP_VOTE` | 反向角色、同一 `groupId/intentId/memberSetDigest/planSha256`、同一 `attemptOrdinal`，投票绑定资源向量摘要与 epoch | 单票 ACCEPT 不等于共同 COMMIT；传输错误或无响应不等于 REJECT |
| `ExchangeDecision(j, attempt)` | `GROUP_DECISION → GROUP_ACK` | 上述身份/attempt 对应，ACK 的 `decisionDigest` 精确绑定请求中的持久权威决定 | 单个 ACK 不等于全员已观察；无 ACK 不得回滚已持久 COMMIT |

`attemptOrdinal` 对**每名成员、每一波**从 1 开始，最大值从精确原始字节 SHA-256 绑定的计划中取得。各请求、响应都要先通过闭合消息 Schema 与跨字段检查；只验证各自消息不够，必须再做同一请求—回复配对。不同成员或不同 attempt 的回复不可抵扣当前请求的成功往返。相同 attempt 的重放语义由成员 outbox 和权威 journal 负责；本配对器不代替冲突锁存或持久性审计。

[`group_exchange_pair.py`](group_exchange_pair.py) 是该合同的纯本地审计接口：调用方提供计划、请求和回复的原始 UTF-8 JSON 字节，以及预先固定的 group/intent/成员/权威/epoch/资源上下文。它拒绝重复 JSON key、错误波次、方向、成员、attempt、计划原字节 pin、决定摘要与 Schema 异常，返回输入字节 SHA-256 和 `pairCorrelated`。输入列表的来源、完整性和顺序、实际发包/收包、外部认证、成员落盘及物理资源效果都**没有**在此验证；这些布尔值始终为 `false`。一个 `pairCorrelated=true` 只能供候选接口内部对账，不能计为真实链路成功样本。

正式双端接口仍须定义并核验：外部认证上下文如何与发送者绑定；在事务落盘后如何原子保存最终签名回复字节并对每个到达请求发出；协调者如何以真实 egress/ingress 证据把回复关联到已发送请求；无回复、冲突、已持久 COMMIT 后失联和迟到决定的错误语义；跨主机时钟与每名成员的截止换算。HTTP 4xx/5xx 或本机异常都不是权威 ABORT/REJECT。当前未选择生产 transport/security profile，故没有可部署的 OpenAPI/UDP 绑定。

本地验证命令（候选目录中）：`D:\Anaconda3\python.exe -B -m unittest discover -s tests -q`。两个合法波次、单条合法但未发送的 attempt、错误成员、错误决定摘要、错误计划 pin、重复 key 与额外字段的正反例均包含在测试中；结果见 [`group-exchange-pair-test-report-v1-20260927.json`](group-exchange-pair-test-report-v1-20260927.json)。
