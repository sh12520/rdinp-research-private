# V3 正式时钟资格：设计输入与通过门禁

## 1. 目标

V3 不再只回答“能否完成一次校准”，而要回答：在明确的连续丢包、交付时延、时间戳误差和相对漂移假设下，跨主机时钟映射能否在固定消息预算和截止时间内形成可验证、可过期、失败关闭的偏移证书？

## 2. 必须修复的证书语义

证书至少增加：

- `issuedAtClientMonotonicNs`；
- `expiresAtClientMonotonicNs`；
- `referenceClientUnixNs` 与 `referenceClientMonotonicNs` 的成对锚点；
- `calibrationCompletedClientMonotonicNs`；
- `sampleAgeAtIssueNs`；
- `boundAtIssueNs` 与 `boundAtExpiryNs`；
- `boundPropagationFormulaId`；
- 客户端和服务器时钟源/同步状态及采集方法；
- 全部原始样本摘要或其规范化哈希。

偏移上界必须按证书年龄传播，而不是只存一个脱离时间锚点的固定裕量：

```text
absoluteBound(t) = max(abs(L), abs(U))
                 + relativeDriftRate * (t - referenceTime)
```

当 `t` 超过显式到期单调时刻、同步状态不可得、时钟回拨或单调时钟连续性无法确认时，消费者必须拒绝证书。

## 3. V3-A：真实跨主机受控丢包矩阵

建议用用户态 UDP relay 产生可审计的精确丢包账本，保持客户端和服务器仍在不同主机。每个条件至少重复 3 次：

| 条件 | 预期 |
|---|---|
| 无丢包 | 每个样本 attempt 1 成功 |
| REQUEST 前 1 次丢包 | attempt 2 成功 |
| RESPONSE 前 1 次丢包 | attempt 2 成功 |
| REQUEST 前 2 次丢包 | attempt 3 成功 |
| RESPONSE 前 2 次丢包 | attempt 3 成功 |
| `B=2` 双向组合最坏合法轨迹 | attempt 9 成功 |
| 请求全部 9 次丢失 | 截止时间前确定性失败 |
| 响应全部 9 次丢失 | 截止时间前确定性失败 |

最坏合法轨迹必须由账本证明：请求在 3、6、9 次尝试送达，前两个生成的响应被丢弃，第 9 次响应送达。这样才真正覆盖 `(B+1)^2=9` 的边界，而不只是覆盖 attempt 3。

## 4. V3-B：时间资格矩阵

- 至少 3 个相互独立的自然链路运行窗口；
- 每次 25 个样本并保留两端时钟上下文；
- 客户端不得处于 `Leap Indicator=3/Stratum=0/Free-running`；
- 服务器同步状态不可采集时应失败关闭；
- 记录每个样本完成时刻、证书签发时刻和过期时刻；
- 在签发、有效期中点、到期前和到期后执行证书消费测试；
- 人为模拟壁钟跳变，验证协议只依赖单调截止时间并拒绝失效映射。

## 5. 强制证据

每个试验必须产生：客户端 JSONL、服务器 JSONL、relay 丢包/转发 JSONL、运行元数据、时钟上下文、证书、验证结果和源文件哈希。跨层主键固定为：

```text
(studyId, trialId, probeId, sequence, attempt, direction)
```

验证器必须逐条证明计划事件、relay 决策、服务器接收/响应和客户端终态一致。只看汇总计数不得通过。

## 6. 通过条件

- 所有合法 `B<=2` 条件按预期尝试号成功；
- attempt 9 最坏合法轨迹至少 3/3 成功；
- 两个超界条件均在预注册截止时间前失败关闭；
- 任何试验不得超过 9 次探测尝试；
- 两端退出码、终态和跨层身份完全一致；
- 证书的签发/到期锚点和漂移传播由验证器重算一致；
- 时钟源不合格或状态缺失时，资格结果必须为 false；
- 原始证据完整、不可覆盖，验证错误为空；
- 只有全部门禁通过，才可将 `formalQualification` 置为 true。

## 7. 与意图协商协议的连接

V3 通过后，输出不是“全局时间已同步”，而是一张有条件、可过期的本地时钟映射证书。RDINP 协商层用它把对端资源租约和协商截止时间转换为本地单调时间；证书过期、假设超界或时间状态异常时，必须在本地截止时间前进入 `CLOCK_BOUND_UNAVAILABLE` 或等价的确定性拒绝终态。

