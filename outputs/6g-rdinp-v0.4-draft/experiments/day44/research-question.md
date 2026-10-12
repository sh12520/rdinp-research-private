# Day44研究问题：协商决定能否与两个独立资源终态保持原子对应？

## 主问题

当协商协调器、`radio.tx`资源代理和`agent.buffer`资源代理分别运行在独立进程、拥有独立SQLite账本并通过真实RPC交互时，协调器或任一资源代理在PREPARE、决定持久化、决定广播和回执窗口崩溃，是否会造成部分提交、冲突决定或永久遗留PREPARED？

## 可证伪假设

- H1：协调器只有在全部参与者持久化PREPARED后才能持久化COMMIT；任一资源拒绝必须形成全局ABORT。
- H2：决定日志前崩溃不能从两个PREPARED推断历史COMMIT，保护截止后必须以持久ABORT收敛。
- H3：决定日志后崩溃或中途广播崩溃只能重放同一决定证书，最终两个资源均与协调决定一致。
- H4：资源代理在PREPARE或COMMIT持久化后崩溃，恢复查询和幂等重放不会形成第二个资源副作用。
- H5：PREPARE前的COMMIT证书和被篡改的决定证书必须被拒绝，且不改变资源终态。

## 方法

从Day40四类模式转换各取一个真实Profile，与10类故障完全交叉，并在3个全新进程工作区重复，形成120次三进程localhost JSON/HTTP执行。每次执行同时检查协调决定、两个资源终态、容量安全、bundle摘要和参与者集合摘要。

## 判定门禁

终态只能是以下两种之一：

- `coordinator=COMMIT ∧ radio.tx=COMMITTED ∧ agent.buffer=COMMITTED`；
- `coordinator=ABORT ∧ radio.tx=ABORTED ∧ agent.buffer=ABORTED`。

终态检查时不得存在PREPARED，不得超容量，两个资源必须绑定同一`bundleDigest`、`participantSetDigest`和`decisionCertificateDigest`。

## 边界

本轮证明的是固定故障矩阵下的本机功能原子性与持久恢复，不是2PC无阻塞性证明，也不覆盖跨主机网络分区、拜占庭参与者、复制决定日志同时失效或真实无线WCET。
