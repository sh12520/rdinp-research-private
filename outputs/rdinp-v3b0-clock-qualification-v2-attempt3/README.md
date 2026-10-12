# RDINP V3-B0 可组合时钟实现资格认证

包修订：`qualification-v2`。本修订修复普通用户 wrapper 对 root tcpdump 进程进行存活检查时的权限误判；实验设计、场景数量和声明边界不变，但 instrument build 与资格计划摘要因此重新冻结。

本包把已经冻结的 V3-B0 时钟证书设计推进到一次真实的 Windows–Ubuntu 跨主机资格运行。它只验证一组精确源码构建在声明的时延、时间戳误差和漂移假设下，是否能产生可组合的有界时钟区间。

资格运行自身只能产生 `QUALIFICATION_CANDIDATE_BOUNDED_OFFSET_INTERVAL`。候选证书始终携带：

- `formalQualification=false`；
- `qualificationCandidate=true`；
- 全零 `qualificationReportSha256`。

只有客户端、服务器、中继、PCAP 和生命周期证据全部通过联合验证后，才会生成实现资格报告。该报告只允许相同 issuer/verifier build 在后续新会话中签发新鲜的 10 秒正式证书；资格运行中的候选证书不得被改名或复用。

## 冻结实验量

- 3 个跨主机候选证书；
- 每证书 25 个样本，共 75 个；
- 每个往返最多 9 次尝试；
- 12 个真实生命周期观测：`ISSUE`、`MID`、`PRE_EXPIRY`、`POST_EXPIRY`；
- 离线语义模型 66 例：预期 9 接受、57 拒绝；
- 旧 Clock V2 形状必须拒绝；
- 外部 UDP 端口 46071，Ubuntu 回环后端 46072；
- tcpdump 只捕获跨主机端口 46071。

## 当前授权边界

本包授权一次“时钟实现资格运行”，但不授权 V3-B 资源组合实验。只有联合结果包含 `formalNetworkQualification=true`、`errors=[]`，并且资格报告 sidecar 与本地构建重新计算值一致，后续 V3-B 才能进入逐 trial 的自动化“新发证 → 双端消费 → 至少剩余 8 秒 → 资源协商”。

详细操作见 `RUNBOOK.md`，消息与状态定义见 `PROTOCOL-SPEC.md`。
