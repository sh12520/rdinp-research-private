# 同输入签名—trace/loss—资源证据：独立运行时测试设计 v1

2026-10-07。测试设计，不是实现或获批冻结。SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED。
以[Python 联合入口](SIGNED-TRACE-RESOURCE-EVIDENCE-CANDIDATE-v1-20261007.md)为
当前可调用参考；已有 Node 签名交换与已知终态归档审计分别保留其覆盖范围。
不能把 Node 临时签名者作为 Node 已独立执行整个资源组合的证据。

## 必须先统一不可变输入，不能拼两个时刻的成功位

独立运行时比较至少需绑定同一份 plan/trace/roster 原 bytes、调用方期望双方/
协商身份、选中 pair、全部 request occurrence、全部 arrival/reply occurrence
及逐次 drop 标签。仅比较 valid 或签名数量不足：每条摘要、attempt、方向、
稳定体与角色/key tuple 的完整对应关系都要进入比较。

Python 新入口先冻结私有容器图，防止验签之后 caller 改写列表使 manifest
换成未验真的消息/标签；这不认证复制期间的 caller 状态，更不认证实际抓包。
独立 Node 组合需要同样明确输入 image 的边界，不依赖可变 caller 结果对象。

资源比较有额外陷阱：先在源 SQLite 取得 A 快照并审核，再用既有 exporter
取得 B 快照，然后把两个成功位相加，不能证明双方审计的是同一资源版本。
源可能在两次快照之间改变，即使 A/B 各自内部一致。测试设计要求下列之一：

- 从一个只读事务捕获完整 allowlisted projection，随后两运行时只消费这个
  不可变 export；或
- 从同一输入 export 建立本地只读/临时重放视图，双方结果绑定同一 projection
  和 auditNowServerNs，再比较其 manifest。

这只是候选本地审计结构，不替负责人选择真实服务器一致性/终态 latch 政策。
SQLite SQL 不得来自输入；不能执行输入脚本、接入真实控制器或访问源主机。
全局相邻 negotiation/容量约束不能只靠本 negotiation 的投影摘要复算。
旧 sourceManifest 含摘要但不含完整投影；不能单靠摘要称 Node 已复核所有行。

## 对照矩阵与应比较的输出

| 输入/故障组 | 本地期待 | 不得据此升级 |
| --- | --- | --- |
| 两阶段 REJECT、四阶段 COMMIT；四种 JWS/COSE 请求/响应组合 | 精确 caller 绑定、所有原 wire、有限 trace/loss、资源投影均一致时双方通过 | 生产身份、真实终态或发布资格 |
| 非选中 reply 坏签名，业务体仍与账本一致 | 签名层失败，外层无候选/manifest | 不能用资源层通过降级 |
| 签名/trace/loss 通过，但遗漏已到达非选中 durable attempt | 资源关联失败 | 不能用签名层通过降级 |
| dropped 请求坏签名 | 仍失败；dropped 不是免检条件 | 不能把自填 dropped 当实际丢包 |
| 相同请求/回复重复 occurrence | 全 occurrence 计费；逻辑 attempt 行与资源效果不重复 | 实际数据报次数、nonce 重发策略 |
| request/response 有限 burst 超界但证据内部关联正确 | valid 与 finite bound 结论分别比较 | 未来 D/Rmax/丢包硬界 |
| 缺客户端 COMMIT 回执，服务器生成回执标记 lost | 保持候选 null/UNKNOWN；不选择服务器回执 | 实际未提交或按时终态 |
| 两阶段签名决定冲突 | 保留恢复候选，known candidate=false | 不能转为 RESOURCE_REJECTED |
| 验签后 caller 原列表被改写 | 私有 image/manifest 不变；对改写后的新调用重新验证 | 不称 caller 输入原子快照或可信捕获 |
| 审核期间并发 writer 改源行 | 同一次 projection 审计保持原版本；下一次新 export 可拒绝 | 不称审核后源状态不变 |
| pin、Schema、role/key tuple、expected IDs、manifest/raw bytes 漂移 | 对应层拒绝，不偷用某运行时较宽接受集 | 全输入形式等价 |

已知分支需完整比較每阶段所给/未关联数、精确选中对匹配数、所有 pair 原 wire
摘要/attempt、绑定 key/SPKI 摘要、trace 数值结论、两方向有限界、资源投影
摘要与已知分支 manifest。恢复分支应明确没有资源 projection，不要求已知
终态归档 v1 在其不支持范围内接受；需另有版本化闭合恢复 export。

双方资格 false 字段必须存在且为严格 bool false，包括来源、trust/key ownership/
撤销/nonce、实际发送/到达、独立时钟/lease/效果、knownTerminal/host/publication。
Node 若只审计 projection 行，应继续声明 SQLite replayEquivalent=false；
双方 local valid 不能被称为全输入形式等价。失败输出仅保留嵌套诊断，外层
candidate=null，不能由一边通过放行资源效果。

## 证据记录和实施门槛

每次保留精确命令、运行时版本、原文件 pin、正负例计数、旧失败和新修复。
对照用例不是独立统计 block；结果不累加为 D7 独立试验数或成功概率证明。
临时公钥/签名向量可复算，私钥不落盘、不输出；无远端/正式矩阵/部署/sudo。
需要新线上消息、真实时钟/恢复窗口/Schema 冻结或远端证据时停止该分支，
交负责人决定；本设计不填 D1–D11，不宣称这些测试已全部实现。
