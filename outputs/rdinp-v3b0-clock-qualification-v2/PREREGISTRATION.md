# V3-B0 实现资格预注册

## 冻结场景

| 场景 | sequence 13 请求丢弃 attempt | 响应丢弃 attempt | 成功 attempt | 重复 |
|---|---:|---:|---:|---:|
| NO_LOSS | 无 | 无 | 1 | 1 |
| RESPONSE_DROP_2 | 无 | 1,2 | 3 | 1 |
| B2_COMPOSED_WORST | 1,2,4,5,7,8 | 3,6 | 9 | 1 |

其他 sequence 均在 attempt 1 成功。精确总计为：客户端请求 85、请求丢弃 6、服务器请求/响应 79、响应丢弃 4、客户端成功样本 75。

## 生命周期观测

每张候选证书在客户端签发单调锚的目标年龄进行：

- 0 ms：时间有效，若构建已资格化则可组合；
- 1,000 ms：时间有效，若构建已资格化则可组合；
- 9,200 ms：尚未过期，但剩余不足 8 秒，不可组合；
- 10,200 ms：过期，不可组合。

预期分布：`COMPOSABLE=6`、`LIVE_BUT_NOT_COMPOSABLE=3`、`EXPIRED=3`。

## 运行选择

最多允许三个从头开始的新鲜 attempt。确认性结果选择“第一个同时通过全部 eligibility 与 instrument-fidelity gates 的完整 attempt”。失败 attempt 必须单独归档；不得清理后在同一目录静默重跑。

## 资格门禁

- manifest、计划、build 和 attempt identity；
- Windows 与 Ubuntu 物理环境不同；
- 3 个新鲜 challenge，nonce 一次烧录；
- 75/75 样本和精确 attempt 多重集；
- attempt 9 合法最坏轨迹；
- 150 个采样期 wall/monotonic 连续性检查；
- relay 精确计数与跨层 payload SHA 连续性；
- PCAP 与 relay 外部 ingress/egress payload 多重集完全一致；
- tcpdump `captured=received` 且 `dropped=0`；
- 3 个候选均非正式；
- 12/12 生命周期观测；
- 66/66 离线模型符合 9/57 分布；
- 旧 V2 证书拒绝；
- 资格报告仅在 `errors=[]` 后生成。
