# 已知终态同源对账 v3：一个数据库读快照

日期：2026-10-06。状态：`LOCAL_REVIEW_CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

## 已复现的跨读取缺口

v1 的不变量检查和正文/请求/事件读取分别开启事务，v2 又在后续事务读取事件顺序。它们依赖已知终态数据不变的局部前提。当另一连接在这些读取之间提交更新，审计可能把不同数据库版本混在同一个结果中。

修订前用临时 WAL 数据库复现：在 v1 检查通过后，第二个连接提交删除 `COMMIT_APPLIED`；v2 的后续顺序读取看到删除后的数据，因此不能给出一个一致旧视图的结论。该单项回归在 v2 上退出码 1。这里复现的是证据读取一致性缺口，不证明线上协议状态被合法改写，也不把日志编辑视为真实资源效果。

## v3 本地接口

新增 `known_terminal_ledger_binding_v3.audit_known_terminal_ledger_binding(plan_raw, trace_raw, pairs, ledger)`。它要求当前参考账本为文件数据库且源连接没有活动事务，打开该文件的独立 `mode=ro`、`query_only` 连接，开启一次读事务，并通过首个 metadata 查询固定数据库视图。视图的 Profile、计划摘要、响应方和租约配置须与输入账本一致。

已有 v1/v2 审计在一个内部只读账本视图上运行，嵌套事务改为 savepoint，保留外围读事务直到不变量、正文/回执、选中请求、资源事件详情和事件顺序全部检查结束。参考账本构造函数不在证据视图上运行；不进行初始化、迁移或资源状态转换。源时钟仅采样一次作为本地不变量的评估时刻，仍无真实时钟资格。

活动源事务返回结构化失败，且不提交或回滚调用方的未提交数据；关闭连接、不可用文件及 SQLite 错误也返回失败。源连接与数据保持不变。v1/v2 代码、说明和历史报告保留原字节。

## 可主张性质与限制

`snapshotReadEstablished=true` 表示检查已在一个数据库读事务内建立视图；只有完整对账通过才输出 `atomicSnapshotBindingVerified=true`。并发提交之后返回的结论可描述更新前的一致视图，不能解释为返回时数据库的最新状态。结果不标记快照为持久认证证据。

`snapshotSourceAuthenticated`、`serverClockQualified`、`traceToServerTimeBridgeVerified`、`eventTimestampIsEffectLinearization`、`resourceEffectsIndependentlyVerified`、`hostEvidenceQualified`、`fullProtocolQualified` 均为 false。读快照不解决日志来源、防篡改、外部资源控制器效果、真实截止或跨主机时钟映射；仍拒绝以事后账本升级未知 COMMIT 终态。

本接口是离线本地审计。连接的锁等待设置不是协议参数，也不是快照获取的硬时延界。它不增加线上消息类型、生产 Schema 或协议终态，不替代 D1–D11 的负责人选择。

## 验证与后续

v3 定向 **18/18**，V0.5 全套 **234/234** 通过。定向套件复用 v1/v2 的十四项约束，并新增并发提交视图、源活动事务保留、已关闭连接失败及源账本不变四项检查。并发用例确认同一次 v3 检查仍能读取完整的旧事件序列，而之后的新检查会看到删除后的数据。测试只使用本地临时数据库、合成消息和假时钟。

详见 `known-terminal-ledger-co-record-test-report-v3-20261006.json`。下一步应把这个快照视图与完整四阶段发送/响应证据共同绑定，并定义持久证据导出的身份与来源合同。涉及真实资源效果线性化、独立来源认证或时钟硬界的分支仍须提供证据并接受负责人决策。
