# 第32天研究问题锁定

## 主问题

Day31 TLA+模型中的关键安全动作和不变量，能否逐项映射到当前RPC、SQLite持久状态、错误码与可执行测试，并在真实进程边界上阻止对应的错误轨迹？

## 验证假设

若实现满足以下精化义务，则Day31的四条关键反例在参考实现中均应被阻止：

1. `RecoveryChoose/CarryForward`：promise quorum返回任一accepted值时，新协调者不得选择相反值；
2. `CommitValidity`：存在NO票时，决定权威不得生成COMMIT证书；
3. `NoUnilateralAbort`：PREPARED参与者到达terminal guard只能进入`RECOVERY_REQUIRED`；
4. `EpochFencing`：更高ballot获得promise后，旧ballot的ACCEPT必须被拒绝；
5. `QuorumEvidence`：LEARN必须核验固定成员中至少两个真实、匹配且持久的ACCEPT，并持久化证据。

## 判定门槛

- 8项实现级精化测试全部通过；
- 伪造副本名、未真实ACCEPT、篡改证书和无quorum路径全部失败关闭；
- Day29复制日志、Day30真实RPC/36场景和V0.4接口一致性回归不退化；
- 每个映射都明确“已覆盖、部分覆盖或未覆盖”，不得把测试等同于机器检查过的代码精化证明。
