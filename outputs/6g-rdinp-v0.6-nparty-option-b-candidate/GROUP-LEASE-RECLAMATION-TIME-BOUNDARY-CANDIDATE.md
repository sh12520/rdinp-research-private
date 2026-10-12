# 共享资源租约回收后的时间倒退门禁（隔离候选）

状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本修订只作用于 V0.6 方案 B 的本地 SQLite 参考 journal，不修改生产 Schema、消息枚举或正式资格结论。

## 反例与修正

原 `GroupJournal.expire_due(100)` 会把租约截止为 100 的已提交 group 标为 `EXPIRED`。随后 `finalize(other, 20)` 查询当前 `lifecycle='COMMITTED'` 的占用，已回收的 group 不再被计入，即使在时间 20 它本应仍占用资源。于是调用方倒退 `now_ms` 可在过去的时间坐标上再次提交资源；`snapshot(20)` 同样可能给出失真的占用。新增的负例先证实该路径未失败关闭。

候选修正不添加新的数据库列：在已有写事务内，从持久 `EXPIRED` group 的 `lease_deadline_ms` 取最大值作为**已回收租约边界**。`finalize`、`expire_due` 与 `snapshot` 若收到早于该边界的时间参数，则在任何新决定或资源视图产生前拒绝。恰在边界的时间允许继续，因为旧租约在该时刻已终止。进程级重开后，该边界仍由持久 group 行导出。

这只关闭“已回收租约被倒退查询隐去”的具体缺口，**不是**全局单调时钟或完整历史快照实现。调用方仍须从可信同一时钟域提供非倒退事件时间；其它过去时刻的快照可能无法还原当时的历史决策状态。正式系统需要定义时间来源、恢复后时钟连续性和历史查询语义，并以目标环境证据验证。该修正也不证明 SQLite 在断电后的目标持久性。详见[本地测试报告](group-lease-reclamation-boundary-test-report-v1-20260927.json)。
