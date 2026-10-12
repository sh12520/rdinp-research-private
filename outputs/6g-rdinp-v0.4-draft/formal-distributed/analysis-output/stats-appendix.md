# 形式验证数值附录

## 分析单位与方法

分析单位是 TLC 可达状态，不是独立随机试验。正向配置采用广度优先完整状态空间模型检查；负向安全配置在首个不变量反例处停止；负向活性配置在完整状态空间上检查时序性质。由于不存在抽样、随机种子重复或总体参数估计，本阶段不计算均值、标准差、置信区间、p 值或效应量；为这些数据使用推断统计会制造虚假精度。

## 精确结果

| 配置 | 类别 | 检查目标 | 生成状态 | 不同状态 | 深度 | 结果 | 状态空间完整 |
|---|---|---|---:|---:|---:|---|---|
| safe-all-prepared | 正向 | 11个不变量 + 终止 | 2,245 | 924 | 15 | 无错误 | 是 |
| safe-participant-no | 正向 | 11个不变量 + 终止 | 2,321 | 952 | 15 | 无错误 | 是 |
| safe-one-replica-down | 正向 | 11个不变量 + 终止 | 107 | 77 | 12 | 无错误 | 是 |
| unsafe-carry-forward | 负向安全 | CarryForward | 251 | 180 | 8 | 捕获反例 | 否，首个反例停止 |
| unsafe-commit-validity | 负向安全 | CommitValidity | 82 | 70 | 6 | 捕获反例 | 否，首个反例停止 |
| unsafe-local-timeout-abort | 负向安全 | NoUnilateralAbort | 16 | 13 | 3 | 捕获反例 | 否，首个反例停止 |
| unsafe-stale-epoch-accept | 负向安全 | EpochFencing | 137 | 103 | 7 | 捕获反例 | 否，首个反例停止 |
| no-quorum-liveness-boundary | 负向活性 | EventuallyTerminal | 4 | 4 | — | 捕获时序反例 | 是 |

## 性质定义

- `SingleDecision`：`chosen` 至多包含一个决定。
- `CommitValidity`：只有 `AllPrepared = TRUE` 才允许选择 COMMIT。
- `ParticipantAgreement`：不存在参与者一方 COMMITTED、另一方 ABORTED。
- `QuorumEvidence`：每个 chosen 值至少有两个不同副本证据。
- `LearnOnlyChosen`：副本只能学习 chosen 值。
- `CarryForward`：恢复提案存在时必须继承可见 accepted 值，且缺陷历史标志保持假。
- `NoUnilateralAbort`：PREPARED 参与者不得因本地超时自行 ABORT。
- `EpochFencing`：获得新 epoch promise 后不得发生旧 ballot 接受。
- `PhaseTickConsistent` 与 `BoundedRecoveryCompletion`：恢复阶段和 0—5 逻辑计数一致，DONE 时参与者全部终止。
- `EventuallyTerminal`：所有参与者最终进入 COMMITTED 或 ABORTED。

## 可比性与边界

状态数只描述给定配置的状态空间规模，不是吞吐量、时延或可靠性指标。尤其不能把“反例在较少状态内出现”解释为缺陷概率更高，因为 TLC 在发现反例后停止。模型检查所用 fingerprint 碰撞概率估计由 TLC 日志提供，但本报告不把它当作协议故障概率。
