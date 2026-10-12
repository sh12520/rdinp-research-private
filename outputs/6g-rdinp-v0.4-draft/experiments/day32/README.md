# Day32：模型—接口—实现精化映射

本阶段把Day31 TLA+性质映射到可观察的HTTP RPC、SQLite持久字段、错误码和自动化回归。重点不是声称完成形式化代码证明，而是暴露并关闭模型到实现之间可测试的语义缺口。

本轮修复了Day30 `/learn` 的证据缺口：学习者现在必须验证`acceptedBy`属于固定成员集合，并在线确认至少两个副本确实持久接受了同一证书；成功后将证书与`acceptedBy`在本地SQLite中持久化。

运行：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day32\Test-RefinementStudy.ps1'
```

一键回归包含8项Day32精化义务、10项Day29复制日志测试和7项Day30 RPC测试。完整Day30 36场景及接口一致性回归在最终门禁中另行执行。

当前`/learn`采用原型级在线核验，不是生产签名ACCEPT收据。真实无线环境应使用可离线验证、绑定`transactionId + ballot + certificateDigest + replicaSetDigest`的副本签名收据，避免TOCTOU和远端核验可用性耦合。
