---
type: results-report
date: 2026-09-14
experiment_line: absolute-retry-scheduler
round: 1
purpose: persistent-socket
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day55/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day55/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day55/research-question.md
linked_results:
  - 2026-09-14--retry-timer-semantics--r01--candidate-decision.md
---

# Absolute Retry Scheduler / Round 1 / Persistent Socket / 2026-09-14

## 1. Executive Summary

第55天完成了真实UDP绝对重传调度器：每次协商使用一个持久socket，从同一`t0`注册`B+1`个发送时刻和最终守卫，不再使用“80 ms检测后再等待R”的隐含定时器。

176次执行的安全断言全部通过，但精确墙钟结局只有168/176。最大观测发送回调抖动46.515 ms，最大最终守卫分发延迟76.850 ms。因此结论不是候选已经闭环，而是：`semanticSafetyGate=PASS`，`deterministicTimingGate=BLOCKED_LOCAL_SCHEDULER_BOUND`。

## 2. Experiment Identity and Decision Context

Day54在三个方案中选择`ABSOLUTE_RETRY_SCHEDULE`，理想发送为`t0+iR`，最终守卫为`t0+B·R+S`。Day55的任务是把离散边界语义落实到真实socket和进程边界，验证持久接收、任意尝试响应、取消和截止前终止。

该实现验证同时承担证伪任务：若普通用户态调度器不能按认证时刻执行，就不能将理想模型直接提升为6G确定性协议保证。

## 3. Setup and Evaluation Protocol

执行链为Node.js UDP客户端→Python UDP丢失/时延代理→Python UDP/HTTP网关→Day51 HTTP/SQLite后端。

- 核心网格144次：3个B、2个R、2个D、请求/响应、界内/B+1、3次重复。
- 早响应取消20次：第1次响应在第2次发送后返回，验证取消第3次发送。
- 截止少1毫秒12次：验证首次发送前拒绝。

逐执行记录计划/实际发送时刻、抖动、响应attempt、终态、取消数、代理事件与资源状态。20 ms仅为研究诊断阈值，不是认证WCET。

## 4. Main Findings

| 证据 | 结果 |
|---|---:|
| 资源与尝试上限安全 | 176/176 |
| 绝对计划且无隐含逐尝试等待 | 176/176 |
| 守卫后发送 | 0 |
| 截止少1零发送拒绝 | 12/12 |
| attempt 1响应取消未来重传 | 20/20 |
| 核心精确墙钟结局 | 136/144 |
| 全部精确墙钟结局 | 168/176 |
| 发送抖动≤20 ms | 170/176 |
| 守卫分发≤20 ms | 71/76 |

界内72次中，68次按时接受响应；3次代理已交付响应但客户端事件循环先处理守卫，1次报告本地调度超期。B+1的72次中，68次按计划关断，4次报告本地调度超期。所有失败均保持资源状态安全。

## 5. Statistical Validation

执行顺序和故障计划固定，条件异质，操作系统负载没有随机化或控制，因此不做总体推断，不报告p值或效应量。报告中位数、经验P95、最大值和逐执行断言。

46.515 ms与76.850 ms是反例证人：它们足以否证“本地分发误差为0”，但不能作为本地调度上界。要获得确定性保证，需要可认证的WCET或形式化平台合同，而不是对本轮样本取最大值。

## 6. Figure-by-Figure Interpretation

`figure-01-outcome-compliance.svg`将四类执行分开：取消与预准入全通过，界内和B+1核心组各68/72。它防止总安全率掩盖时间结局缺口。

`figure-02-dispatch-jitter.svg`把发送和守卫最大分发抖动与20 ms诊断线并列。两者都越线，说明问题不仅是网络响应，还包括本地定时事件。

`figure-03-terminal-outcomes.svg`保留`LOCAL_SCHEDULER_OVERRUN`独立类别。它不允许把本地运行时超期误写成无线连续丢失超过B。

## 7. Failure Cases / Negative Results / Limitations

首次运行157/176，19次失败来自Windows UDP端口不可达触发的`ConnectionResetError`，导致共享代理接收循环退出。修复后该故障消失。第二轮暴露早响应向量间隔不充分和在途请求未排空造成的跨试验干扰；最终增加因果排空并调整取消向量。审计文件保留两轮失败与修复。

最终8个墙钟失败不是夹具串扰：资源状态均正确，但用户态计时器/消息回调缺少确定上界。本轮是localhost用户态UDP，不是`tc netem`、内核队列实验、跨主机网络、无线帧测试或硬实时认证。

## 8. What Changed Our Belief

Day54的判断是绝对调度可能无需新字段闭合`B·R+S`。Day55验证了结构优势：没有未登记Tdetect、旧attempt响应可接受、未来重传可取消。然而真实执行否证了“结构闭合即可推出墙钟闭合”。

现在应把确定性合同拆成两层：无线/业务上界与本地执行上界。后者至少包括发送释放、接收分发和守卫分发；缺少任一项，客户端可能在网络已经满足合同的情况下仍错过截止。

## 9. Next Actions

Day56建立形式化计时器细化模型，引入候选本地上界`J_send`、`J_recv`、`J_guard`，推导新的准入式，并验证三个竞争关系：响应与重传同刻、响应与守卫同刻、发送回调在守卫后。

同时比较两条落地路径：协议Profile显式携带并认证本地上界，或部署Profile引用经认证的实时执行环境。形式闭合、版本兼容和有限边界全部通过前，生产Schema与注册表保持不变。

## 10. Artifact and Reproducibility Index

- 实现与数据：`6g-rdinp-v0.4-draft/experiments/day55/`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day55/analysis-output/analysis-report.md`
- 统计边界：`6g-rdinp-v0.4-draft/experiments/day55/analysis-output/stats-appendix.md`
- 失败审计：`6g-rdinp-v0.4-draft/experiments/day55/data/initial-run-remediation.json`
- 可重复入口：`6g-rdinp-v0.4-draft/experiments/day55/Test-AbsoluteScheduler.ps1`
- 全局一致性：`6g-rdinp-v0.4-draft/conformance/test_absolute_scheduler_conformance.py`

默认验证使用保留数据；加`-Rerun`会重新执行真实UDP试验。普通操作系统抖动会改变精确通过数，这种变化本身是门禁阻塞证据，安全不变量仍必须全部通过。
