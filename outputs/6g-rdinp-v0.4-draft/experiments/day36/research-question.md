# Day36研究问题：证明传输与恢复截止时间合成

## SMART问题

在顺序停止等待ARQ、每片成功往返时延有界、连续丢片数有界和处理WCET由Profile给出的条件下，能否从证明线长确定性计算LEARN证明交付及完整恢复上界，并在6,912个有限Profile中做到截止时间等号全部接受、少1 ms全部拒绝、出现第`B_frag+1`次连续丢片时全部报告假设越界？

## 机制与公式

```text
F = ceil(proofWireBytes / fragmentPayloadBytes)
T_one_fragment = B_frag × retryInterval + successfulFragmentRTT + 2ε
T_proof = encode + F × T_one_fragment + reassembly + verify + persist
T_recovery = otherRecoveryPhases + T_proof
```

顺序停止等待意味着下一片只在当前片成功ACK后发送。`successfulFragmentRTT`包含最终成功尝试的数据与ACK路径；前`B_frag`次失败只计重传等待，不重复加入成功RTT。证明在完整重组后只验签一次。

## 有限域

```text
proofWireBytes          = {829, 1669, 3511}
fragmentPayloadBytes    = {256, 512, 1024}
B_frag                 = {0, 1, 2}
retryIntervalMs         = {4, 8}
successfulFragmentRTT  = {2, 5}
encodeMs               = {1, 2}
reassemblyMs           = {1, 3}
verifyMs               = {1, 2}
persistMs              = {1, 3}
clockErrorMs           = {0, 1}
otherRecoveryPhasesMs  = {20, 50}
```

共`3×3×3×2^8 = 6,912`个Profile。

## 预注册oracle

- `remainingDeadlineMs == T_recovery`：接受且`slackMs=0`；
- `remainingDeadlineMs == T_recovery-1`：返回`DEADLINE_BUDGET_INSUFFICIENT`；
- 声明`proofFragments`与线长计算不一致：返回`PROOF_TIMING_PROFILE_INVALID`；
- 实际连续丢片为`B_frag+1`：返回`ASSUMPTION_BOUND_EXCEEDED`，不得据此推断决定；
- 任一时间分量增加时，计算上界不得下降。

## 声明边界

本轮证明的是公式实现与有限域边界的一致性，不是现实无线WCET证明。所有原始时间界是假设输入，尚未由5G/6G调度、TSN、硬件密码模块或真实设备认证。
