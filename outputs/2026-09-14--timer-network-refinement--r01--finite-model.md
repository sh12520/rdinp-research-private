---
type: results-report
date: 2026-09-14
experiment_line: timer-network-refinement
round: 1
purpose: finite-model
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day56/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day56/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day56/research-question.md
linked_results:
  - 2026-09-14--absolute-retry-scheduler--r01--persistent-socket.md
---

# Timer Network Refinement / Round 1 / Finite Model / 2026-09-14

## 1. Executive Summary

第56天完成定时器—网络组合形式细化。Day55发现的本地事件循环缺口被拆成`JSend`、`JRecv`、`JGuard`，候选截止更新为：

```text
B·R + JSend + S + JRecv + JGuard
```

4个正向TLC配置全部通过，完整探索1,192个生成状态、650个不同状态；3个错误版本分别产生6/7/7状态反例。216个公式Profile的432个等号/少1边界全部通过。有限形式门禁通过，但实际确定性仍等待平台WCET证书和内核网络证据。

## 2. Experiment Identity and Decision Context

Day54选择绝对重传时刻表，Day55证实它能消除未登记的逐尝试等待，却在普通Windows/Node环境观察到46.515 ms发送抖动和76.850 ms守卫分发延迟。

本轮目标是回答条件性问题：如果本地执行环境能够提供有限上界，怎样修改公式和事件优先级，才能重新得到B+1发送上限、资源一致性和截止前终止？

## 3. Setup and Evaluation Protocol

TLA+模型显式表示绝对计时器释放、多个待分发发送、连续丢失、响应到socket、响应回调、迟到旧attempt响应、最终守卫与终态去重。

正向配置覆盖B=0/1/2、最后一次成功、B+1全部丢失、响应恰好到守卫、`JSend>R`的重叠释放。负向配置每次只引入一个缺陷。另对216个公式组合执行截止等号和少1两个边界。

## 4. Main Findings

| 验证对象 | 结果 |
|---|---:|
| 正向TLC配置 | 4/4 |
| 正向生成/不同状态 | 1,192 / 650 |
| 指定负向反例 | 3/3 |
| 反例轨迹长度 | 6 / 7 / 7 |
| 公式参数组合 | 216 |
| 等号/少1边界 | 432/432 |
| 实现—TLA动作映射 | 9项 |

三个本地项具有独立必要性：省略JSend影响144/216个组合，省略JRecv影响144/216，省略JGuard影响108/216；沿用旧`B·R+S`会低估204/216个非零本地开销组合。

## 5. Statistical Validation

TLC配置和公式向量是预定义有限集合，不是随机样本，因此不执行显著性检验、效应量或置信区间。正向状态数来自完整有限搜索；负向状态数只统计首个反例前的搜索，不能用于比较模型性能。

432/432表示所选参数域的全部边界满足预言机，不表示对任意整数参数的归纳证明。形式结论始终以合同上界真实成立为前提。

## 6. Figure-by-Figure Interpretation

`figure-01-positive-state-spaces.svg`显示重叠释放窗口拥有最大的状态空间，仍通过全部性质。这支持模型没有隐含“回调严格串行”的假设。

`figure-02-negative-controls.svg`显示三个变体均命中指定不变量，说明反例具有机制指向性，而不是任意模型崩溃。

`figure-03-formula-ablation.svg`展示删除各本地项影响的有限Profile数。它改变了版本决策：三个J不能继续作为实现细节隐式为零。

## 7. Failure Cases / Negative Results / Limitations

模型首次运行时，`BoundedTermination`把“时钟刚到截止、同刻守卫动作尚待执行”的离散中间状态误判为违反；同时守卫只让位于响应回调，没有让位于同刻网络交付。修复后，将截止状态解释为必须存在立即可执行的终止/响应动作，并让网络交付与响应分发共同优先于守卫。

该修复说明抽象层次本身需要审计。最终模型仍不包含真实线程优先级、内核socket队列、CPU抢占、垃圾回收或无线MAC调度，也没有证明实际J值是多少。

## 8. What Changed Our Belief

Day55后可能选择给旧公式增加一个笼统安全裕量。形式化表明，更合适的结构是区分响应守卫和终态截止：JRecv决定响应接受窗口，JGuard只决定无响应终态何时发布；把二者混为总裕量会模糊闭区间含义。

此外，`JSend>R`并不必然破坏协议，只会产生多个待分发发送。只要尝试上限、逻辑幂等和响应去重保持，模型仍安全。因此协议应约束结果，不应假设某种事件循环实现顺序。

## 9. Next Actions

Day57准备Linux网络命名空间或具备`NET_ADMIN`的等价环境，固定client/router/server拓扑、MTU、qdisc和时钟，建立可关联的应用日志、`tc -s qdisc`计数与pcap。

同时确定执行环境合同的证据来源：实时Linux调度/WCET分析、平台证书或可验证的部署Profile。没有可认证J值时，只允许best-effort协商，不允许确定性准入。

## 10. Artifact and Reproducibility Index

- 形式模型与配置：`6g-rdinp-v0.4-draft/experiments/day56/RDINP_AbsoluteTimer*`
- 完整TLC日志：`6g-rdinp-v0.4-draft/experiments/day56/data/tlc-logs/`
- 公式与版本决策：`6g-rdinp-v0.4-draft/experiments/day56/timer-refinement-decision.md`
- 候选执行合同：`6g-rdinp-v0.4-draft/experiments/day56/timer-execution-contract.schema.json`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day56/analysis-output/analysis-report.md`
- 一键复现：`6g-rdinp-v0.4-draft/experiments/day56/Test-TimerFormal.ps1`
- 全局一致性：`6g-rdinp-v0.4-draft/conformance/test_timer_refinement_conformance.py`

当前仓库未绑定Obsidian知识库，因此报告保存在本地`outputs`目录，没有执行Obsidian回写。
