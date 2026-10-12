# Day58 v3 research question

在双向5 ms固定转发时延、连续丢包上界`B∈{0,1,2}`和显式本地调度界条件下，使用已经独立校准的初始连续丢包注入器时，绝对时刻重传机制能否满足：

1. 实际连续失败不超过`B`时，恰好在第`B+1`次尝试接受匹配响应并输出`RESPONSE_ACCEPTED`；
2. 实际连续失败达到`B+1`时，最多发送`B+1`次，并在截止时间前输出`ASSUMPTION_BOUND_EXCEEDED`；
3. 不得在终态或响应守卫之后继续发送，不得把本地调度超界解释为链路故障；
4. 应用事件、iptables DROP计数、五元组和PCAP逐attempt副本能够由同一`transmissionId`与`idempotencyKey`关联；
5. 36组试验能否全部满足预注册语义、时限和精确证据门禁。

本研究仍不检验资源预留接口、签名验证WCET、动态智能体发现、跨主机时钟同步或真实6G PHY/MAC。

