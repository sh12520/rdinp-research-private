# Day58 research question — kernel B/B+1 boundary

在Day57已验证的三命名空间、双向5 ms固定时延和可审计抓包环境中，使用内核`iptables connbytes`精确丢弃请求或响应方向的前N个数据报时，绝对调度UDP客户端能否满足以下条件保证：

1. 实际连续失败不超过Profile上界`B`时，最多发送`B+1`次，并在认证响应守卫内接受唯一匹配响应；
2. 实际连续失败达到`B+1`时，客户端停止发送并输出`ASSUMPTION_BOUND_EXCEEDED`，不得虚报业务完成；
3. 应用尝试、pcap、iptables规则计数和conntrack方向计数能够由同一`transmissionId`与五元组关联；
4. 本地发送、接收或守卫分发超过候选执行上界时，必须单独输出`LOCAL_SCHEDULER_OVERRUN`，不得归因于无线链路或协议语义。

Day58只检验UDP传输边界和观测链，不检验资源预留幂等、签名处理WCET、真实6G PHY/MAC或跨主机时钟同步。
