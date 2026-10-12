# RDINP Profile 生命周期 TLA+ 模型

本目录把 V0.4 草案中的 Profile 安装、在线更新、协商版本固定、撤销、漂移告警和提交不可逆规则写成可穷尽检查的状态机。

## 文件

- `RDINP_ProfileLifecycle.tla`：状态、动作、监测变量和 10 项不变量。
- `RDINP_ProfileLifecycle.cfg`：安全实现的正向模型。
- `RDINP_ProfileLifecycle_unsafe_*.cfg`：四个故意破坏规则的负向对照。
- `Run-ProfileLifecycleTLC.ps1`：运行单个配置。
- `Test-ProfileLifecycleFormal.ps1`：运行完整回归并核对 TLC 退出码和目标不变量。

## 规范到模型的映射

| 协议规则 | 关键动作/变量 | 验证不变量 |
|---|---|---|
| 新 Profile 只影响新协商 | `UpdateProfile`、`pinnedVersion` | `PinnedProfileImmutable` |
| 撤销后禁止新准入 | `RevokeProfile`、`admissionOpen` | `NoAdmissionAfterRevocation` |
| 版本与控制序列单调 | `headVersion`、`lastControlSeq` | `HeadVersionNeverRegresses` |
| 提交后不释放已持久化资源 | `Commit`、`commitPersisted` | `CommitIsIrreversible` |
| 紧急撤销转恢复、不回滚提交 | `EMERGENCY`、`RECOVERY` | `CommitIsIrreversible`、`ResourceStateConsistent` |
| 漂移告警不直接改变授权 | `DriftAlert`、`driftSeen` | `DriftAlertHasNoDirectAuthority` |
| 资源不能超卖 | `tentative`、`committed` | `NoOverselling` |

## 运行

```powershell
pwsh -NoProfile -File .\Test-ProfileLifecycleFormal.ps1
```

回归判定不是“所有配置都退出 0”：正向模型应通过；四个负向模型应由各自指定的不变量产生反例并以 TLC 退出码 12 结束。
