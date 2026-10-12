# Day52 verification question — bounded logical loss versus assumption breach

## Question

在真实HTTP进程边界上，由独立反向代理施加单向时延，并分别丢弃请求或响应时，客户端能否在连续失败不超过Profile预算`B`时于最多`B+1`次尝试内获得一致结果；当连续失败达到`B+1`时，能否不虚报完成并明确输出`ASSUMPTION_BOUND_EXCEEDED`？

## Fixed matrix

固定完全交叉：`B ∈ {0,1,2}`、`D ∈ {2,5} ms`、`R ∈ {4,8} ms`、`dropPhase ∈ {REQUEST,RESPONSE}`、`contractCase ∈ {IN_BOUND,B_PLUS_ONE}`，每格顺序重复5次，共240次。

## Semantic oracle

- `IN_BOUND`：前`B`次失败，第`B+1`次必须成功；
- `B_PLUS_ONE`：连续`B+1`次失败后必须报告`ASSUMPTION_BOUND_EXCEEDED`，不得报告业务完成；
- 请求丢失不得产生Bundle副作用；
- 响应丢失允许服务端已持久化一个TENTATIVE Bundle，但相同幂等键重试不得创建第二个Bundle或重复占用资源；
- 代理事件必须证明指定阶段和次数的故障实际发生。

## Timing boundary

Profile公式提供待验证的解析上界；本机墙钟只用于诊断。本实验代理按一次完整HTTP尝试进行应用层逻辑丢失，不能称为IP分组丢包、无线突发信道、网络命名空间/netem或硬实时WCET验证。

## Scope boundary

`/__proxy/*`、`X-RDINP-Transmission-ID`和`X-RDINP-Attempt`只属于回环研究夹具，不得进入生产OpenAPI、消息注册表或签名scope。动态智能体发现、TLS、跨主机路由、真实无线信道和操作系统实时调度不在本轮范围。
