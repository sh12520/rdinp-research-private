# RDINP 第26天：安全处理纳入确定性时延界的有限域验证

## 结论先行

本阶段把发送端安全处理时间和规范化消息大小正式纳入 RDINP V0.4 草案。协议现在区分两个不能混用的时延界：

\[
H_X=B_XR_X+D_X+P_X+2\epsilon
\]

表示“消息已经签名并准备发送”到接收端处理完成；

\[
H_X^{secure}=S_X+B_XR_X+D_X+P_X+2\epsilon
\]

表示“发送端开始规范化/签名”到接收端处理完成。确定性准入、`commitBy` 到 `reservationUntil` 的剩余窗口，以及终态响应预留窗口，必须使用后者。

有限组合扫描覆盖 2,916 个 Profile 和 51,759 个用例，预定义验证失败数、deadline 越界数、假设外错误成功数均为 0。尤其是，在安全处理上界 \(S_X>0\) 的 1,944 个 Profile 中，如果错误地从签名开始却仍按旧 \(H_X\) 准入，1,944 个均被错误准入并在 guard 处超时；使用 \(H_X^{secure}\) 后该缺口消失。

## 本阶段回答的问题

研究问题是：安全签名不再视为“免费操作”后，协议如何保持截止时间内成功或确定性终止？

本阶段给出的机制答案包括：

1. Profile 固定方向相关的 \(S_{IR}\)、\(S_{RI}\) 和 \(M_{IR}\)、\(M_{RI}\)。
2. Profile 同时绑定 `securityProfileId`、签名格式、算法、密码计时证据和密钥解析模式。
3. OFFER 的签名覆盖域携带旧路径界和安全路径界的完整推导证据。
4. 确定性窗口用 \(H_X^{secure}\) 推导；旧 \(H_X\) 仅用于“签名完成后首次发送”的计时口径。
5. 消息超过 \(M_X\) 时，在规范化/签名前以 `MESSAGE_SIZE_LIMIT_EXCEEDED` 拒绝；安全或网络时间分量越界时，在已准入 guard 处安全终止，不声称成功。

## 实验设计

本实验是有限模型验证，不是随机仿真，也不进行抽样总体推断。

| 因子 | 水平 |
|---|---|
| 连续丢包上界 \(B\) | 0、1、2、3 |
| 重传间隔 \(R\) | 5、20、50 ms |
| 单向时延上界 \(D\) | 5、25、100 ms |
| 接收处理上界 \(P\) | 0、10、40 ms |
| 单端时钟偏差 \(\epsilon\) | 0、1、5 ms |
| 发送安全处理上界 \(S\) | 0、2、10 ms |
| 规范化消息大小上界 \(M\) | 1,024、4,096、16,384 B |

全因子组合得到 \(4\times3^6=2,916\) 个 Profile。每个 Profile 扫描零点、中点、最大点和各分量单独取最大值的域内用例，并验证 10 类边界行为：安全界恰好相等、短 1 ms、旧界准入、\(S+1\)、\(M\) 恰好相等、\(M+1\)、\(B+1\)、\(D+1\)、\(P+1\) 和 \(2\epsilon+1\)。

## 结果

| 指标 | 结果 |
|---|---:|
| Profile 数 | 2,916 |
| 总用例数 | 51,759 |
| 域内分量扫描用例 | 22,599 |
| 边界用例 | 29,160 |
| 验证失败 | 0 |
| deadline/guard 越界终态 | 0 |
| 假设外错误成功 | 0 |
| 理论安全界与扫描最大完成时间不一致 | 0 |
| 旧界导致的错误准入 | 1,944 |

边界分类结果如下：

- `secure-exact-bound` 和 `size-M-exact`：各 2,916/2,916 成功，说明等号边界是包含关系。
- `secure-short-by-1ms`：2,916/2,916 在发送前拒绝。
- `size-M-plus-1B`：2,916/2,916 在规范化前拒绝。
- `S+1`、`B+1`、`D+1`、`P+1`、`2ε+1`：各 2,916/2,916 在 guard 处终止，成功声明为 0。
- `legacy-H-guard`：当 \(S=0\) 时 972 个仍可成功；当 \(S>0\) 时 1,944 个域内执行均被旧公式错误准入并在 guard 处超时。

![安全界理论值与扫描最大完成时间](6g-rdinp-v0.4-draft/experiments/day26/analysis-output/figures/secure-bound-agreement.svg)

![旧路径界造成的错误准入](6g-rdinp-v0.4-draft/experiments/day26/analysis-output/figures/legacy-bound-false-admissions.svg)

![边界用例判定结果](6g-rdinp-v0.4-draft/experiments/day26/analysis-output/figures/boundary-verdicts.svg)

## 对协议设计的直接影响

默认示例 Profile 中，旧界为 \(H_{IR}=82\) ms、\(H_{RI}=99\) ms；当 \(S_{IR}=S_{RI}=2\) ms 时，新界为 84 ms 和 101 ms。因此：

\[
reservationUntil \ge commitBy + H_{IR}^{secure}
\]

\[
reservationUntil \le deadline - H_{RI}^{secure}
\]

参考实现已按这两个约束准入。OFFER 回执保留 `remainingPathBoundMs=82` 以表达签名完成后的路径界，同时新增 `secureRemainingPathBoundMs=84` 作为从签名开始计时的准入界，避免字段兼容性造成隐含语义变化。

## 证据等级与限制

本结果证明的是：在给定有限状态语义和所扫参数域内，实现与公式、边界判据一致。它不证明真实操作系统、密码库、密钥服务或无线链路具有这些最坏情况上界。

第25天得到的 P99 是经验测量，只能帮助选择候选 \(S_X\)，不能直接宣称为确定性 WCET。要把某个 Profile 标记为 `LOWER_LAYER_DETERMINISTIC`，仍需可审计的密码处理上界证据，以及预加载或独立有界的密钥解析路径。消息大小 \(M_X\) 也必须针对实际消息类型和扩展集合测量，而不是沿用示例常量。

Python参考状态机中的规范化函数只覆盖当前测试消息所用的JSON子集；正式实现计算`canonicalMessageBytes`时必须使用第25天安全模块所验证的RFC 8785实现或等价实现。该限制不影响本次有限整数模型的公式验证，但限制了当前Python代码作为通用JCS实现的用途。

## 决策与下一步

第26天门禁通过，可以进入多资源协商：把单一 `amount/capacity` 扩展为资源向量，并研究不同智能体持有部分资源时的原子预留、一致提交和死锁避免。安全处理界继续作为每条消息路径的固定准入项，不再单独作为待补功能。

复现入口：运行 `experiments/day26/run_secure_bound_study.py`；完整案例、汇总、图和哈希清单位于 `experiments/day26/`。
