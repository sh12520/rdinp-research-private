# RDINP V3-B0 负责人裁决表填写说明

状态：审阅辅助材料；未获负责人签署，不是协议冻结、发布清单或运行授权。

## 文件

- 裁决输入表：`outputs/rdinp-v3b0-owner-decision-intake-v1-20260924.json`
- 输入表 Schema：`outputs/rdinp-v3b0-owner-decision-intake-v1-20260924.schema.json`
- 权威议题说明：`outputs/rdinp-v3b0-freeze-decision-register-v1-20260924.md`
- 权威说明 SHA-256：`62f8a6d173fec67913e4a7f7eab50036bba96879a35e16abc84d6ef7f8a2b75e`

裁决表与 Schema 的 SHA-256 分别为：

- JSON：`1267469064847dc45868b6b86ad1dec8c1e1641f10c5a38e4b5aaa401fbb6244`
- Schema：`ce19afadf141c676fd75f5a3b84d69fd87277b0ee5d73d2200233b19c39e3fa1`

## 填写规则

1. 按决策登记表逐项阅读 D1–D11，再在 JSON 中填写对应选择、理由、记录人、UTC 时间和证据引用。选项含义以登记表为准；本表不重复定义或改变选项语义。
2. D7 是条件项：若 D1 的决定使统计资格路线适用，填写统计目标、置信度、声明数、独立样本单位与每项计划样本量；否则明确记为 `NOT_APPLICABLE`，并写明依据。不要把尚未选择 D1 的状态改成“已适用”。
3. D10 的 A/B/C 是可组合的批准身份/实现来源证明机制，按登记表允许组合；填写信任根、权限、撤销/轮换及来源证明策略。裸 SHA-256 只绑定内容，不证明身份或执行来源。
4. D11 的裁决轴互不替代：attempt 退役 A/B；接收后执行余量；L1/L2 终态线性化；RTO 退役、绝对 operation deadline、Rmax 各自的判定端点；服务端状态一致性；以及 FINISH 读与终态锁存关系。若选择接收处理余量方案，必须补全余量值与证据引用。
5. `equalCutoffPolicy` 与 `sameTimeWinnerRule` 当前作为 fail-closed 约束固定在表内，不是本表的可选批准项。若负责人不同意，先退回协议设计并版本化修改，不能直接改 JSON 值绕过审查。

## 裁决之后仍须完成的工作

此表的 Schema 即使通过，也只表示字段结构合法。它不验证签名、不认证填写人、不证明证据真实性，也不会把 `approved`、`protocolDecisionFrozen` 或 `formalHostRunAllowed` 变为真。裁决完成后仍须：

1. 复核记录人身份、时间、证据和正式批准来源；
2. 按决议更新接口、候选 profile、消息 Schema、状态机、计时模型和预注册计划；
3. 重新运行本地语义/Schema/回归检查并生成新的内容哈希；
4. 独立验证目标 Linux/Windows 版本、计时界、socket/capture/PCAP 与状态持久化证据；
5. 由研究负责人明确批准并协调两端后，才进入正式主机运行门禁。

在这些条件完成前，当前状态仍是 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`；不要运行正式矩阵或把候选结果写成资格结论。
