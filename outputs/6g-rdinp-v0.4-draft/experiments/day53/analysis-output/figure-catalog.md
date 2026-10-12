# Figure catalog

## Figure 1 — UDP contract outcomes

- 文件：`figures/figure-01-udp-contract-outcomes.svg`
- 目的：分别核对请求/响应和界内/越界语义。
- 数据：四组各36次；无误差条。
- 观察：四组均36/36通过。
- 含义：复杂的响应已处理但数据报丢失路径没有被总计掩盖，应整体加入回归。

## Figure 2 — UDP attempts

- 文件：`figures/figure-02-udp-attempts.svg`
- 目的：检查真实UDP客户端是否严格执行B+1上限。
- 数据：每个B与契约组合24次均值；所有单次值完全一致。
- 观察：B=0/1/2分别严格为1/2/3次。
- 含义：数据报边界没有引入额外重试或提前停止。

## Figure 3 — datagram size ceiling

- 文件：`figures/figure-03-datagram-size-ceiling.svg`
- 目的：确认负载没有超过1400字节研究上限。
- 数据：两条业务路径的最大观测请求/响应数据报；灰底为1400字节门槛。
- 观察：全局最大927字节。
- 含义：当前结果适用于单应用数据报语义；分片传输仍需单独实验。
