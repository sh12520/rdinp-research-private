# V0.5 未确认 COMMIT 的发送计数与 attempt 身份

状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。仅修正本地候选 trace↔消息↔发起端 egress 字节审计；不改变生产 Schema、消息枚举或真实网络资格。

`messageAttempt` 是一基的逻辑 attempt 序号；终态 trace 的 `requestAttemptsSent` 是该阶段实际请求数据报条目数。同一 attempt 按完全相同的已签名字节再次发送仍消耗一条数据报预算。因此，在未收到回执的 `COMMIT_INITIAL` 或 `COMMIT_REPLAY` 中，`requestAttemptsSent` 可以大于最后请求的 `messageAttempt`，不能强制相等。

修订后的裸 trace↔消息审计仅要求最后请求的 `messageAttempt <= requestAttemptsSent`，并继续核对阶段、空回执、决定摘要和原请求身份。裸审计没有完整 egress 历史，不能自行证明发送条目数；只有联合审计拿到调用方提供的逐条原字节历史时，才要求 `requestAttemptsSent` 精确等于历史条目数，并要求未确认 COMMIT 的消息对选中最后一条 egress 字节。逐条历史还检查同 attempt 原字节不变、attempt 连续且不超过阶段预算、额外发送也不超过数据报预算。

修订前，`Bq=Br=2` 的示例中，未确认 COMMIT attempt 1 的原字节发送两次、trace 记录两条数据报，尽管未超过九条阶段预算，仍被错误拒绝为 `phases[2] is not bound to its outstanding COMMIT request`；重放 COMMIT 同样如此。新增正例覆盖两个未确认分支，负例覆盖伪造的第三条计数及把较早 attempt 伪称最后未确认发送。单独填写的 trace、调用方提供的历史及摘要都不认证捕获来源、完整性、签名、真实发送/到达、截止时间或资源效果。

本地复验：聚焦 trace 绑定 12/12，V0.5 Python 候选全套 174/174，Node 签名/紧凑承载 13/13；D7 v3 七字段身份链的现有 Python/Node 套件 21/21（本修订未改 D7 文件）。逐项命令、哈希与失败前证据见 [`pending-commit-egress-count-test-report-v1-20260928.json`](pending-commit-egress-count-test-report-v1-20260928.json)。这只闭合一个本地重试记账矛盾；四阶段真实 `C/Δ/V` 硬界、租约效果、D1–D11 决策和正式跨主机资格仍未取得。
