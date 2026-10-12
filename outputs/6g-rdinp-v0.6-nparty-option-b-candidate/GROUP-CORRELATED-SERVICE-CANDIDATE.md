# Coordinator 出站登记与回复配对门禁（隔离候选）

状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本文件不批准方案 B 或新线上版本，也不修改生产 Schema/枚举。

原有 `GroupAuthorityService` 能校验并持久记录单条 `GROUP_VOTE` / `GROUP_ACK`，但入口本身不查询对应的出站请求。因此单条合法回复不等于“该 attempt 是协调者请求过的”。离线的 `group_exchange_pair.py` 能校验调用方给定的两份字节，却不能证明请求已被计划发送。新增 `group_correlated_service.py` 将这个关联条件放到候选入站路径：

1. `register_before_send(request_raw)` 在本地 SQLite 与 group journal 同库登记出站 `GROUP_PREPARE` 或 `GROUP_DECISION` 的原始字节。检查精确计划字节摘要、固定成员/资源/epoch、每成员每波 attempt 上限和连续首次 ordinal；DECISION 还必须等于已持久决定摘要。同一 attempt 再登记只能逐字节相同，且每次登记都占用一次发送预算。
2. `receive_vote(response_raw, authenticated_principal, received_ms)` 与 `receive_ack(response_raw, authenticated_principal)` 先查同组、同成员、同波、同 ordinal 的已登记请求，再运行封闭 Schema、内容绑定和请求—回复配对审计；只有通过后才委托原单权威 journal 写入。调用方提供的已认证主体必须等于回复成员。
3. 进程级重开后登记仍可查询。登记先于调用方发送，但“已登记”**不代表**报文实际从网卡发送、被成员接收，亦不代表成员回复已经验签或落盘。发送失败也会保守消耗登记预算；调用方不可将未登记的额外重发藏在同一 attempt 下。

这是一个**可选候选包装层**。旧 `GroupAuthorityService` 仍可直接接收未配对回复，底层 `GroupJournal` 也可直接写入；本工作没有把所有写入路径强制路由到新门禁。因此它不是已经封闭的部署入口，更不能据此宣称请求发送流的丢包界已满足。若日后批准并实现线上方案，须消除旁路或明确权威 API 封装，规定调用方实际 egress 与登记的原子/崩溃恢复合同，外部完成认证、签名、独立端点、时钟及真实网络资格。

本地验证见 `group-correlated-service-test-report-v1-20260927.json`：覆盖三成员两波闭环、未登记回复失败、重开后配对、同 attempt 字节变化、重复登记耗尽预算、ordinal 不连续、未经授权主体及决定前 DECISION 登记。随后新增的[成员 outbox ↔ 登记入口贯通测试记录](group-correlated-service-test-report-v2-20260927.json)让三名成员各自的 SQLite outbox 生成实际候选回复字节，协调者登记并接收这些字节，双方进程级重开后再做新 attempt；这只证明候选组件在本机可拼接。测试调用方仍**自行声明** `signature_verified=True` 与 `authenticated_principal`，并未执行密码学认证。合成测试不构成目标主机持久性或跨主机资格。
