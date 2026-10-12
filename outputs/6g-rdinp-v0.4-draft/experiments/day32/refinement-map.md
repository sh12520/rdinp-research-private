# TLA+—接口—持久状态—测试精化映射

## 动作映射

| TLA+动作/概念 | 实现入口 | 持久状态 | 成功观测 | 失败关闭 | 精化测试 | 覆盖状态 |
|---|---|---|---|---|---|---|
| `Init` | `create_transaction`、`ReplicaNode.__init__` | `distributed_transactions`；三个副本空表 | 固定参与者、epoch和截止时间被钉住 | `DISTRIBUTED_PROFILE_UNAVAILABLE` | 既有接口/日志测试 | 部分：未映射TLA初始状态逐字段等价 |
| `OldPromise` | `POST /promise` | `promises.promised_ballot` | 返回`promised=true`和最高accepted | `COORDINATOR_EPOCH_FENCED` | R04 | 已覆盖 |
| `OldChoose` | `select_candidate` | 无，协调者易失内存 | 无accepted时选择请求证书 | 证书摘要错误即拒绝 | R07 | 部分：选择本身非持久 |
| `OldAccept` | `POST /accept` | `promises`与`accepted_values`同一SQLite事务 | `accepted=true` | epoch冲突/证书无效 | R04、R07 | 已覆盖 |
| `OldLearn` | `POST /learn` | `learned_values`与`learn_evidence`同一SQLite事务 | `learned=true` | `DECISION_CERTIFICATE_INVALID` | R05、R06 | 已覆盖，采用在线状态核验而非签名收据 |
| `Cutoff` | `decisionBy`比较、协调者进程退出、恢复调用 | 原事务的`decision_by`、崩溃前副本状态 | 恢复者重新执行`begin_epoch` | cutoff前不得推定ABORT | 既有C53—C56 | 部分：故障检测器不在实现中 |
| `RecoveryPromise` | `begin_epoch`：`GET /max-ballot`后`POST /promise` | 更高`promised_ballot` | 至少两个promise | `DECISION_LOG_QUORUM_UNAVAILABLE`/fenced | R03、R08 | 已覆盖 |
| `RecoveryChoose` | `select_candidate(lease, requested)` | `lease.inherited`为易失内存 | 继承最高accepted证书 | 同一最高ballot冲突即拒绝 | R03 | 已覆盖单事务固定成员情形 |
| `RecoveryAccept` | `accept_one`/`POST /accept` | `accepted_values` | 两个匹配ACCEPT | fenced/invalid | R04、R07 | 已覆盖 |
| `RecoveryLearn` | `learn_one`/`POST /learn` | `learned_values`、`learn_evidence` | 固定成员真实quorum被核验并保存 | forged/unmatched evidence被拒绝 | R05、R06 | 已覆盖原型级在线核验 |
| `RecoveryApply` | `apply_certificate` | `prepare_votes.state` | COMMITTED或ABORTED | 证书/事务不匹配即拒绝 | 既有分布式提交测试 | 部分：尚未纳入多进程参与者 |

## 不变量映射

| TLA+性质 | 实现机制 | 对应测试 | 剩余证明义务 |
|---|---|---|---|
| `SingleDecision` | 2-of-3 quorum交集、同ballot冲突拒绝、learned冲突拒绝 | Day29/30故障矩阵 | 尚无代码级精化证明和拜占庭模型 |
| `CommitValidity` | `DistributedDecisionLog.decide`只在全部PREPARED时生成COMMIT | R01 | 复制层信任决定权威的认证证书；需正式信任模型 |
| `ParticipantAgreement` | 唯一证书和`apply_certificate`相反状态拒绝 | 既有Day28测试 | 多进程参与者应用尚未端到端建模 |
| `QuorumEvidence` | `/learn`核验固定成员当前accepted状态并持久化`acceptedBy` | R05、R06 | 生产环境应改用可离线验证的签名ACCEPT收据 |
| `LearnOnlyChosen` | 只有核验两份匹配ACCEPT后才能LEARN | R05、R06 | 在线核验存在可用性和TOCTOU边界 |
| `CarryForward` | promise返回accepted；按最高ballot继承 | R03 | 动态成员和并发重配置未覆盖 |
| `NoUnilateralAbort` | terminal guard只写`RECOVERY_REQUIRED` | R02 | 参与者独立进程实现待验证 |
| `EpochFencing` | durable promise；低ballot ACCEPT返回409 | R04 | ballot成员重配置规则未覆盖 |
| `EventuallyTerminal` | quorum可用时恢复重试 | Day31模型、Day30场景 | 现实时间公平性、无线时延和故障检测WCET待验证 |

## 关键差异说明

该表是可执行的精化证据索引，不是形式化 refinement proof。TLA+的阶段动作是原子的，而HTTP调用、SQLite事务和进程调度不是同一原子步；本轮通过持久化点和失败关闭测试缩小语义差距，但没有证明所有实现轨迹都可由TLA+轨迹模拟。
