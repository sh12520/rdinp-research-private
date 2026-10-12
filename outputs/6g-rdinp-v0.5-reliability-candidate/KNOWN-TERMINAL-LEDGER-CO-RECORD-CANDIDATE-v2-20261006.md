# 已知终态的轨迹—账本同源对账 v2：资源事件因果顺序

日期：2026-10-06。状态：`LOCAL_REVIEW_CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

## 已复现的缺口

v1 校验器检查选中请求、持久决策/回执、资源行、效果事件数量及详情，却没有使用 `audit.seq` 和 `audit.at_ns` 检查预约与提交的因果顺序。隔离数据库负例保留原始消息和正文不变，只交换 `RESERVATION_CREATED` 与 `COMMIT_APPLIED` 的正序号，v1 仍返回 `valid=true`。提交日志时刻回退、拒绝时刻为负数、提交时刻超过跨运行时安全整数上界也被接受；四项修订前负例均失败。

## 版本化修订

新增 `known_terminal_ledger_binding_v2.py`，先运行 v1 的全部绑定检查，再读取相应协商的资源效果日志。提交分支要求事件序列为 `RESERVATION_CREATED → COMMIT_APPLIED`；拒绝分支要求单个 `RESOURCE_REJECTED`。资源事件序号须为 `1..9007199254740991` 的整数，服务器纳秒时间须为 `0..9007199254740991` 的整数；按事件序号读取时，本协商的资源事件时间不得回退。相同服务器时间允许存在，以序号区分先后。

v1 代码、测试、说明和 2026-09-28 报告保留原字节。v2 以新模块和新报告表达加强的检查，未改变线上 Schema、枚举或终态。v1 所谓“同源一致”仅覆盖其原有数量/正文范围，不能据它主张事件顺序已检查。

## 时间含义与证明边界

资源账本的 `_event()` 取记录日志时的服务器时钟；该读数不能直接等同于资源 SQL 状态转换瞬间，也没有与客户端 `terminalAtMs` 建立有资格的时钟转换。因此 v2 只检查服务器日志内部的顺序与表示范围，不从 `COMMIT_APPLIED.at_ns` 推导提交发生在租约截止前。专门的边界用例允许日志记录时刻等于租约截止，且要求所有真实时限资格标志仍为 false。

通过结果新增 `localEffectOrderConsistent=true`；`serverClockQualified`、`traceToServerTimeBridgeVerified`、`eventTimestampIsEffectLinearization`、`resourceEffectsIndependentlyVerified`、`hostEvidenceQualified` 和 `fullProtocolQualified` 保持 false。外部资源控制器、日志来源、防篡改、真实处理硬界和跨端时钟桥接仍需要独立证据。未知 COMMIT 效果继续由 v1 的范围门禁拒绝，不能根据事后账本升级按时终态。

v2 沿用 v1 对已知终态不可变行的局部前提；v1 检查与 v2 顺序读取不是一个经过认证的跨组件快照。此限制需在未来证据导出接口中解决，不能靠本地 PASS 消除。

## 本地验证与后续门禁

新增测试模块继承 v1 的八项回归，并添加六项事件顺序/时间表示与时限解释边界检查。V0.5 全套本地 Python discovery **216/216** 通过，退出码 0；详见 `known-terminal-ledger-co-record-test-report-v2-20261006.json`。这是可变本地 SQLite、合成消息和假时钟下的检查，不能作为真实无线实验样本数。

后续应明确资源效果线性化与日志时刻的关系，形成可审阅的候选证据导出合同。若该合同要求改变 D11 的提交/终态线性化端点或引入真实处理预算，应回到负责人选择与证据门禁；本修订不冻结这些参数。
