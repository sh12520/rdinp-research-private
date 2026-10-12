# Day53 verification question — real UDP datagram boundary

## Question

在当前主机无法运行Linux网络命名空间和`tc netem`的条件下，把每次协议尝试编码为一个真实UDP数据报，并由独立用户态转发器逐数据报丢弃请求或响应，能否继续保持Profile的B/B+1尝试上限、客户端不虚报完成和服务端资源幂等安全？

## Fixed matrix

`B ∈ {0,1,2}`、`D ∈ {2,5} ms`、`R ∈ {4,8} ms`、`dropPhase ∈ {REQUEST,RESPONSE}`、`contractCase ∈ {IN_BOUND,B_PLUS_ONE}`，每格顺序重复3次，共48格、144次。

## Decision rule

- 界内前B个数据报被丢弃，第B+1次必须取得业务响应；
- 越界B+1个数据报被丢弃，客户端必须停止并报告`ASSUMPTION_BOUND_EXCEEDED`；
- 请求丢失保持零Bundle，响应丢失最多保留一个幂等TENTATIVE Bundle；
- 用户态代理事件必须逐次证明数据报的接收、转发、丢弃或交付；
- 每个请求和响应负载必须不超过1400字节，避免在常见1500字节MTU下由应用主动制造IP分片假设。

## Evidence boundary

UDP套接字证明数据经过真实操作系统数据报接口，用户态代理能按数据报观测和丢弃；但没有内核队列事件、IP层抓包或无线帧记录。该结果不得称为`tc netem`、内核分组损伤、跨主机网络或6G无线验证。
