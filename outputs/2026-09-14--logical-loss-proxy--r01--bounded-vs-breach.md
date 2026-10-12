---
type: results-report
date: 2026-09-14
experiment_line: logical-loss-proxy
round: 1
purpose: bounded-vs-breach
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day52/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day52/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day52/research-question.md
linked_results:
  - 2026-09-14--http-fault-interop--r01--process-boundary.md
---

# Logical Loss Proxy / Round 1 / Bounded vs Breach / 2026-09-14

## 1. Executive Summary

第52天在独立Node.js客户端与Python HTTP后端之间加入独立反向代理，对完整HTTP请求或响应施加逻辑丢失与单向时延。固定`B={0,1,2}`、`D={2,5} ms`、`R={4,8} ms`、请求/响应阶段、界内/B+1越界及5次重复，共240/240满足预言机。

界内120/120均在前B次失败后精确于第B+1次成功；越界120/120均在B+1次失败后输出`ASSUMPTION_BOUND_EXCEEDED`且零虚假完成。240/240代理事件与计划一致，240/240资源状态安全。全局一致性测试扩展至105项。

## 2. Experiment Identity and Decision Context

Day51已验证真实HTTP/TCP进程边界中的单次响应丢失恢复，但尚未系统连接Profile的连续失败预算B。本轮要区分两类主张：在假设范围内必须完成；超出范围时必须在重试上限停止并显式暴露假设失效。

请求丢失使用无资源副作用的时延准入端点；响应丢失使用Bundle预留端点，以覆盖“后端已经提交、客户端知识仍不确定”的困难路径。

## 3. Setup and Evaluation Protocol

Node客户端启动Day51 Python后端和Day52 Python代理，二者均绑定`127.0.0.1`随机端口。每次试验重置SQLite资源状态，为唯一传输ID配置丢失阶段、丢失尝试数和D。界内配置丢失B次；越界配置丢失B+1次；客户端最多尝试B+1次并在失败间隔等待R。

代理在请求转发前或响应返回前关闭客户端连接，并保存逐尝试事件。响应路径每次使用相同`negotiationId`、幂等键和Bundle摘要，之后直接读取后端状态核对Bundle数及两维TENTATIVE资源。

## 4. Main Findings

| 丢失阶段 | 契约情形 | 通过/总数 | 客户端结果 | 后端状态 |
|---|---|---:|---|---|
| 请求 | 界内 | 60/60 | ADMITTED | 0 Bundle |
| 请求 | B+1 | 60/60 | ASSUMPTION_BOUND_EXCEEDED | 0 Bundle |
| 响应 | 界内 | 60/60 | BUNDLE_RESERVED | 唯一TENTATIVE Bundle |
| 响应 | B+1 | 60/60 | ASSUMPTION_BOUND_EXCEEDED | 唯一TENTATIVE Bundle |

B=0、1、2的所有试验实际尝试数分别严格为1、2、3。响应丢失时，多次后端处理仍只保留一个Reservation，两维资源分别保持8.5 MiB与4.5 MHz的单次TENTATIVE占用；不存在第二Bundle或倍增资源。

## 5. Statistical Validation

按`phase × contract × B`形成12层，每层20条。请求越界在B=0/1/2下墙钟均值约2.49/19.15/36.98 ms；响应越界约20.52/67.72/118.02 ms。响应路径较长是因为每个被丢响应的尝试都完成后端HTTP与SQLite处理；请求在代理前丢弃则不访问后端。

报告均值、样本SD、描述性95% t区间、经验P95和最大值，不做p值或效应量。各层由D、R和固定顺序重复混合而成，不是同分布无线样本；这些墙钟只用于实现诊断，不是WCET或总体推断。

## 6. Figure-by-Figure Interpretation

`figure-01-contract-outcomes.svg`把请求/响应和界内/越界分为四组，各60/60通过。这排除了总计全绿由简单请求路径贡献的可能。

`figure-02-attempts-vs-bound.svg`显示B=0/1/2时两种契约均严格执行1/2/3次。界内最后一次得到响应，越界最后一次仍失败后立即关断，没有额外“侥幸重试”。

`figure-03-fault-activation.svg`逐组比较配置与实际代理丢失事件，总数完全一致。结果因此不能解释为代理没有真正执行故障计划。

## 7. Failure Cases / Negative Results / Limitations

首次驱动以退出码1且无输出结束，仅留下SQLite文件；没有堆栈或子进程错误可供因果定位。随后在核对后的目录用`--trace-uncaught`执行240/240成功，完整一键流水线再次240/240成功且子进程stderr为空。负结果保留为`UNRESOLVED_TRANSIENT_OR_UNOBSERVABLE_DRIVER_FAILURE`，复跑不等于根因已经证明或修复。

最重要的限制是代理丢弃完整HTTP尝试，不控制IP分组、TCP重传或无线帧；环境仍为单主机明文回环。结果不覆盖netem、跨主机队列、TLS、操作系统实时调度和真实6G信道。

## 8. What Changed Our Belief

证据把抽象B预算连接到了实际客户端尝试上限：界内完成与越界关断使用同一B+1门槛，而不是只证明某个成功示例。它也澄清了“确定性终止”不等于“确定知道服务端未执行”：响应全部丢失时客户端必须报告假设失效，服务端仍可能合法持有唯一预留。

因此幂等性不是一般可靠性附件，而是确定性知识边界下避免资源重复副作用的必要机制。代理事件日志同样应成为后续网络实验的必备证据，否则客户端错误无法区分故障激活与夹具失败。

## 9. Next Actions

第53天应升级为分组级受控网络试验：优先在Linux网络命名空间/容器使用`tc netem`或等价可审计队列，将客户端、代理/路由器和服务端拆分网络栈；分别记录应用尝试、TCP重传、队列时延和丢包事件。

仍采用B/B+1成对边界，但需先说明B绑定的是应用逻辑传输失败还是底层分组连续丢失。若二者不能一一映射，应新增可证明的跨层映射，不得直接用netem丢包率替代连续失败预算。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day52/Test-LogicalLossStudy.ps1`
- Node驱动：`experiments/day52/run_logical_loss_study.mjs`
- 独立反向代理：`experiments/day52/logical_loss_proxy.py`
- 240条原始结果：`experiments/day52/data/logical-loss-results.jsonl`
- 时间摘要：`experiments/day52/data/logical-loss-latency-summary.csv`
- 负结果记录：`experiments/day52/data/integration-remediation.json`
- 严格分析：`experiments/day52/analysis-output/analysis-report.md`
- 图表说明：`experiments/day52/analysis-output/figure-catalog.md`
- 完整性清单：`experiments/day52/study-manifest.json`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第39节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C287–C298

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
