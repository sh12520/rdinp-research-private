# 历史证据独立复核 / 2026-10-08

## 结论和复核范围

`evidence-review-v2.json`：PASS_WITH_EXPLICIT_SCOPE_LIMITS。只处理现存文件；新 validator 使用 Python 标准库，不 import 原协议/fixture/审计器，不启动子进程。没有运行原程序、单测或仿真实验。

| 对象 | 独立复核结果 | 不支持的推论 |
|---|---|---|
| 7 tests | 保存的 summary 7/0/0/0、exit=0；terminal 的7个 ok 名称与 hash 匹配 runner 的7个方法一致 | 未认证父进程 exit、测试实际执行或28.6秒真实性；不是新增7项测试 |
| 106 calls | 318组 stdin/stdout/stderr Base64/bytes/SHA一致，ordinal=1..106；66 comparison、22 pin-negative、10 CLI-negative(exit2)、8 API-negative(exit0) | 进程记录不是可信执行证明；Node 二进制/build 未留认证锚 |
| 66 comparisons | stdout JSON 与保存 nodeResult一致；共同 verdict字段重比；19完整成功输出与保存 pythonResult逐结构规范化比较一致；47拒绝结论一致 | 不是从源码重执行得到结果；拒绝诊断措辞不要求相同 |
| 19成功投影 | 从五份原始输入独立重建 request/arrival/response事件索引、wire SHA、时间因果、严格阶段截止与 selected receive/completion、全局身份；与保存 joins全部相符 | 不复算完整业务审计器、验签、latch、资源持久效果；accepted≠假设成立 |
| 47拒绝 | 每项至少有一个独立输入违规见证：解析/摘要/形状/类型/身份/时间/声明资源算术等 | 不宣称复算原审计器全部拒绝逻辑或证明所有非法输入均拒绝 |
| 历史Python引用 | 48普通保存输入、external SHA及pythonResult与历史Python run逐项相同 | Python结果是保存的参考值，未认证其执行过程；剩余18是当轮额外对照 |
| 283 Node source pins | 当前读取字节与当轮before/after pins全部一致 | 哈希一致不证明实际执行使用了这些代码 |
| 旧代际来源 | 发现3个logical path的旧SHA不同；各有现存、SHA匹配历史snapshot | 不能从当前路径推断旧代际；不能合并旧新run计数 |

同 tick 仅证明给定算术顺序可成立；C超界、非R节奏、先到未选响应仍可被结构审计接受。所有21个资格字段继续 false。

## 保留的首次失败及修订

`evidence-review-v1.json` 总体 FAILED：递归依赖审查把3个旧代际源码（before/after各出现一次，共6条差异）与当前路径比较，不接受静默替换。初版另有2条拒绝在投影子集外。保存 `audit_saved_evidence_source_v1.py.txt`，不覆盖失败结果。

随后只修订新离线 checker：增加历史快照定位与严格总截止/声明资源算术检查。第二次审查为 v2；不是重跑原运行或刷新历史测试。

旧代际对应：

- phase-flow-link旧实现 dd986ccb… → `../rdinp-v05-phase-flow-link-candidate-v1/source-snapshots/phase_flow_link_v1-before-dependency-pins.py`。
- 同轮旧测试 e1241199… → 同目录 `test_phase_flow_link_v1-before-dependency-pins.py`。
- commit-tail旧测试 fc9c506a… → `../rdinp-v05-commit-lease-tail-audit-candidate-v1/source-snapshots/test_commit_tail_v1-before-db-capture.py`。

完整SHA、logical path、run path与匹配snapshot列表保存在 v2 的 resolvedHistoricalGenerations。6条记录对应3种源码代际，不能计成6份独立证据。

## 可复核 / 不可复核 / 缺失

- 可复核：上述原始bytes、来源版本、保存结果相等和独立投影/违规见证。v2检查2145项是审查断言数，不是科学样本或协议测试数。
- 当前不可独立认证：真实Node/Python执行、父进程退出、运行时间、共享时钟来源、签名信任、资源效果及真实网络。不能通过更多哈希解除这些边界。
- 对所检查的283 pins及递归3种旧源码未发现缺失；不等于仓库所有历史实验完整。运行时可执行文件/build认证、父进程外部日志、真实latch/SQLite连接并不在该证据里。
- 无Git HEAD，记录null。复核输入284个不同路径（含原run及历史快照）；其摘要固定在v2 allInputsSha256。validator自身SHA单列。

结论仅纳入本目录补充索引，不修改v30，不关闭A1–A7整体，不改变B资格。

## 第二项实质复核：已有SQLite尾段负证据

audit_saved_sqlite.py只用标准库读取已有local-run-v2-20261008.json；在私有内存deserialize其8份已保存SQLite bytes，query_only下读取，无原库连接/协议方法/fixture导入/子进程。saved-sqlite-review-v1.json为165项文件审查断言通过，8份快照/5种时间见证/4个strict durable尾段反例均保留。

独立核对数据库SHA、完整性、CONFIRMED、容量加总、恰一个COMMIT_APPLIED journal、保存summary/audit/重放体相等，以及受限ASCII整数前像的decisionDigest/receiptDigest。不是一般JCS测试或验签，不能认证实际重开过程、effect线性化/clock/tail hard bound。8个request_attempts快照均没有INTENT_REPLAY、却已有COMMIT_INITIAL/REPLAY；这与库不强制四阶段的静态边界相容，不是新执行CE17。

初版Node离线checker的文本快照保留，但v1结果未记录checker自身摘要；不能以事后文本快照认证v1实际执行源。v2和SQLite review均记录自身source SHA；此限制在归档中保留，不补造过去的hash字段。
