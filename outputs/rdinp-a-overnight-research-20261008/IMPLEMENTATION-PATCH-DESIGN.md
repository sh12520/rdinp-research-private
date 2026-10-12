# 隔离实现补丁设计与未来验收（未执行）

这是设计而非已适用diff；不写入正式实现，不生成可运行协议/仿真，不启动下列测试。依赖Owner批准G1–G6并另行解除指定本地实现/验证冻结。位置以现有函数为锚；新端点尚不存在，不能编造完成的行号。

## 最小修改集（依赖序）

1. **单版合同**：总规范/state/error/wire/schema/API及Profile、timing前像同版。以新candidate revision标识，保留原0.5 bytes；准确区分业务状态、HTTP problem、本地确认/效果知识。将datagram单位收敛逻辑消息。新增事件属于trace新代际，不回填旧记录。
2. **共享配置与信任入口**：封闭plan/policy/timing/trust依赖DAG；验证已批准revision、raw SHA、角色/kid/主体/资源范围，再准入。禁止接受调用者任意key构成授权；可复用ES256库但不能只设置审计flag。
3. **ResourceLedger隔离新代际**：
   - _check_request_attempt增加raw SHA持久字段，原JCS SHA同时保留；无隐式旧库迁移。
   - handle_intent/handle_commit同事务检查processed-phase prerequisite，仅限制首次效果，不限制既存稳定读回；同attempt改变内容回滚全部效果。
   - handle_commit最终check增加完整tail guard（若G5选strict），safe整数/ns/boot/单调检查；异常commit读回恢复，不返回猜测NOT_APPLIED。
   - expire_due在可停止、有来源的周期任务调用；只处理tentative。记录实际dispatch/持久release时点，不能以audit INSERT采样替代commit完成。
4. **新responder**：实际固定HTTP路由，字节上限/唯一解码/解析/验证/授权→权威事务→持久结果→签名关联回复。每有效到达包括幂等重复都回复；egress失败保留结果，不静默吞请求或假未生效。不增加B网络资格开关。
5. **新initiator**：冻结绝对deadline/完整身份和原始已签名发送bytes；RTO只安排发送，新attempt新ID/nonce；verify在锁外，latch单串行器内再次读时间；发COMMIT前持久commitPossible与请求键；timeout/冲突/首次成功回执丢第二确认分别保留准确证据。重启不重置deadline或盲换业务键。
6. **事件/证据**：本地各role/boot/clock域内ordinal+时点；签名raw、JCS、selected response、verify/latch、SQL事务关联、durable return/publish分开。只在相同操作真实保存，不从expected值制造observed值。已有shared时间线保留，不假装新bridge。
7. **验收与封装**：固定同版sourceSnapshot→批准后的小规模本地运行→runArtifact→独立保存审查→A gate人工验收→新release封套；旧513/Node/SQLite计数分别保留。

## 补丁伪差异

~~~text
old: timer expiry retires attempt
new candidate: timer expiry schedules next registered send only
old: selected receive == completed field
new candidate: separate receive/verify/latch/persist/publish; strict latch cutoff
old: phase family validates route but missing-row REPLAY may create state
new candidate: same-transaction first-effect phase prerequisites
old: final_check < expiry
new candidate (strict choice): final_check + complete_tail + margin < expiry
old: JSON/JCS attempt identity only
new candidate: JCS identity AND independent cached raw wire identity
old: exception/timeout used as effect failure shorthand
new candidate: durable write-ahead possibility; authoritative evidence or UNKNOWN
~~~

## 最小未来验收设计

| ID / claim | 输入/执行设计（待授权） | 验收，含负例 | 依赖 |
|---|---|---|---|
| V1 固定合同 | 正反前像向量、额外字段/类型/plan代际/循环依赖 | 双端同digest；不同policy/预算/role必拒；签名不替代资格 | G3/G6,A1 |
| V2 非退役/latch | R<C无loss；verify及时latch等于deadline；并发timeout/winner | CE1不因RTO误退役；等号拒；恰一终态ordinal；保存迟到证据 | G1,A4 |
| V3 失败发布 | dispatch/persist/publish合成成本界内与界外 | 界内按合同终止，界外不假报硬截止；不把新向量算资格 | G1,A4 |
| V4 重放身份 | sameattempt相同raw；JSON排版改变；新attempt复用nonce | 合法每到达一回复；改变raw/JCS冲突无新效果；预算含全部发送 | G6,A2/A3 |
| V5 四阶段前置 | 空DB REPLAY、RESERVED COMMIT_REPLAY、正常四阶段、旧INITIAL晚到 | 首次越阶段无效果；合法旧结果可稳定回复；服务端处理≠客户端已收 | G6,A2 |
| V6 过期/重启 | 未提交expiry、boot变化、CONFIRMED后重开及INTENT replay | tentative不复活；CONFIRMED回执保留；410不是权威reject | G2/G5 |
| V7 unknown/crash | write-ahead前/后crash、发送前/后crash、commit已持久响应丢 | 不产生commitPossible假阴性；不换键第二次提交；首回执已收时效果知识保留 | G4,A4 |
| V8 资源竞争/尾段 | 并发reserve、admin降Q、check到durable跨expiry/等号 | U<=P而非强求U<=Q；strict guard正确；未知commit不猜失败 | G5,A3 |
| V9 cleanup | 无后续请求、周期dispatch延迟/重启 | tentative一次释放且可对账J/X；confirmed不释放；无界停机不承诺期限 | G5,A3 |
| V10 同次证据 | 已签raw→真实入站/验证/事务/回执/客户端latch/publish | 独立重建身份/事件/SQL效果；篡改/缺字段/混clock/混run拒绝；known/unknown三分支 | A2–A5 |
| V11 最终验收 | 单版MUST清单与所有负例/失败/运行来源 | A1–A7逐条实证，无未处理已知反例；B gates仍false | A1–A6 |

这些是未来local conformance设计，不是批准计划、执行结果、正式实验矩阵或科学样本方案。旧测试可以作为回归素材，但必须另获运行授权；本轮一项也未启动。

## 风险与工作量（仅规划，不是交付承诺）

最高失败风险是时间预算完整性与unknown/异常commit，常见需修订合同；endpoint路径比再增审计器工程量大。批准后预计合同/配置2–4工作日，双端/客户端持久/资源机制5–10日，同次证据及验收3–6日，约10–20工作日部分重叠；按一名熟悉代码的实现者估计，非本轮计时或保证。真实参数不满足条件可能只允许收窄条件，不靠反复实验刷通过。
