---
type: results-report
date: 2026-09-11
experiment_line: selection-reservation
round: 1
purpose: profile-update-atomicity
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day41/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day41/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day41/research-question.md
linked_results:
  - 2026-09-11--feedback-aware-selection--r01--misadmission-audit.md
---

# Selection Reservation / Round 1 / Profile-Update Atomicity / 2026-09-11

## 1. Executive Summary

第41天把Day40发现的317个反馈诱发模式切换接入OFFER资源预留。每个Profile执行6种状态场景，共1,902次；1,902/1,902符合预注册判据，所有终态均至多有一个活动预留。

可行更新全部原子释放旧预留并建立新TENTATIVE预留；资源不足全部释放已失效旧预留、留下零活动预留并确定性拒绝。重复、陈旧、围栏错误和COMMIT后切换均产生规定结果且没有越权副作用。

## 2. Experiment Identity and Decision Context

Day40证明317次模式切换全部增加固定线长，因此时间可行的新模式不一定资源可行。本轮回答：Profile在途更新导致模式和预算变化时，协议如何同时避免旧模式继续运行、资源部分成功、重复计数和COMMIT后静默切换。

采用“有效新版本进入替换后，若新资源不足则释放旧预留并失败关闭”的语义。陈旧版本尚未获得更新资格，因此在释放前失败并保留旧预留。

## 3. Setup and Evaluation Protocol

输入为Day40全部317个`MODE_SWITCH` Profile。每个Profile建立旧模式预留，再分别运行：可行重选择、不可行重选择、幂等重放、陈旧版本、COMMIT后切换、错误fencing token提交。

每次选择同时占用`radio.tx`和`agent.buffer`，两个维度均取`nominalWireBytes`。参考实现使用SQLite `BEGIN IMMEDIATE`形成串行化事务；选择摘要绑定Profile标识/版本、模式、固定线长、修正最坏时延和截止时间。

## 4. Main Findings

- 可行重选择：317/317建立新TENTATIVE，旧预留标记释放；
- 资源不足：317/317返回`REJECTED_RESOURCE_INFEASIBLE`，最终零活动预留；
- 幂等重放：317/317返回同一回执，预留记录总数保持2且只计一次新额度；
- 陈旧版本：317/317返回`PROFILE_VERSION_NON_MONOTONIC`并保留旧TENTATIVE；
- COMMIT后切换：317/317返回`TERMINAL_TRANSPORT_MODE_CONFLICT`并保留旧COMMITTED；
- 错误围栏：317/317返回`TRANSPORT_RESERVATION_FENCED`并保留旧TENTATIVE。

全部1,902次执行通过，全部快照满足活动预留数不超过1。

## 5. Statistical Validation

本轮是317个既定Profile上的六场景完整执行，无随机抽样。每类317/317及总计1,902/1,902是精确有限域计数，不使用p值、置信区间或抽样效应量，也不能解释为现场成功概率。

结论由逐场景CSV、机器汇总、10项实验回归和3项新增接口/语义一致性测试交叉验证。总一致性门禁由69项增至72项。

## 6. Figure-by-Figure Interpretation

`figure-01-final-state.svg`显示只有资源不足场景结束于无活动预留，只有提交后切换保持COMMITTED，其余合法或被前置拒绝的路径保持一个TENTATIVE。这验证了不同失败点对应不同状态保留策略。

`figure-02-old-release.svg`显示可行、不可行和幂等三类有效新版本路径都会释放旧预留；陈旧、错误围栏和COMMIT后路径不触碰旧额度。

`figure-03-allocation-ratio.svg`显示除资源不足外，最终分配与对应有效目标之比均为1；资源不足为0。协议没有偷偷回退到已失效旧模式。

## 7. Failure Cases / Negative Results / Limitations

不可行重选择不会保留旧模式，这意味着协商可能失去原有暂定资源并需要重新发起；这是确定性保证优先于可用性的明确取舍。参考实现证明的是单SQLite账本事务，不是跨多个资源代理或基站的分布式原子提交。

资源量当前使用固定字节代理，尚未表达无线时频块占用时长、缓存驻留时间、编码吞吐和容量版本传播延迟。实验也未注入消息级丢失及截止时间线。

## 8. What Changed Our Belief

此前“模式切换需要重新预留资源”只是规范要求。本轮表明替换顺序本身决定安全语义：有效新Profile出现后，失败时回滚到旧模式会恢复一个已经违反新反馈合同的选择，因此应释放旧预留并确定性拒绝。

同时，Profile版本与fencing token承担不同职责：版本阻止乱序更新，围栏阻止失效持有者提交；两者不能互相替代。

## 9. Next Actions

Day42应构造完整PROPOSE→OFFER→COMMIT离散事件时间线，把本轮资源事务与`commitBy`、`reservationUntil`、有界消息时延和连续丢包组合。重点验证Profile更新与COMMIT同刻的优先级、重选择消息丢失后的截止前终止，以及两个资源代理下的组合原子性。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day41/Test-SelectionReservationStudy.ps1`
- 场景明细：`data/reservation-scenarios.csv`
- 公开向量：`data/representative-*.json`
- 机器汇总：`analysis-output/study-summary.json`
- 分析、统计与图：`analysis-output/analysis-report.md`、`stats-appendix.md`、`figures/`
- 参考实现：`reference/selection_reservation.py`
- 接口：`transport-reservation-request.schema.json`、`transport-commit-request.schema.json`、`transport-reservation-receipt.schema.json`、`transport-reservation.openapi.yaml`
- 规范：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第28节

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
