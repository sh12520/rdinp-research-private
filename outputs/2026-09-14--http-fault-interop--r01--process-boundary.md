---
type: results-report
date: 2026-09-14
experiment_line: http-fault-interop
round: 1
purpose: process-boundary
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day51/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day51/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day51/research-question.md
linked_results:
  - 2026-09-14--cross-runtime-interop--r01--independent-client.md
---

# HTTP Fault Interop / Round 1 / Process Boundary / 2026-09-14

## 1. Executive Summary

第51天把独立Node.js客户端与Python参考服务放入真实HTTP/TCP进程边界。8类场景各执行20次，共160/160满足语义预言机：截止等号与少1毫秒、重复请求、并发反序完成、Bundle基线与重复、持久化后丢响应恢复、请求体半包断连均保持预期决定和资源副作用。

关键结果是20次响应丢失均由同一幂等键恢复到唯一Reservation，20次半包断连均零数据库副作用。全局一致性测试扩展至102项。研究过程中出现两项夹具失败并被保留：一次原因未决的静默退出，以及一次已定位的Windows/Node原始socket注入崩溃。

## 2. Experiment Identity and Decision Context

Day50证明函数级跨运行时等价，但真实HTTP增加了请求分帧、Header、JSON字节、并发完成顺序和“服务端已提交而客户端未收到响应”的不确定点。本轮判断冻结接口在这些边界上是否仍可保持确定性语义。

生产路径只使用时延准入和Bundle预留两个冻结端点。状态读取、重置、延迟和丢响应开关仅存在于绑定回环地址的研究服务器，不进入生产OpenAPI或消息注册表。

## 3. Setup and Evaluation Protocol

Python `ThreadingHTTPServer`绑定`127.0.0.1`随机端口，资源状态存入SQLite。Node客户端通过`fetch`调用冻结路径；并发场景给先发请求注入40 ms延迟，以确认后发请求实际先完成。响应丢失发生在资源事务提交后、HTTP状态行发送前；客户端捕获传输错误后用相同幂等键重试。

半包场景声明大于实际Body的`Content-Length`后主动关闭写端。服务端只有读满请求体并完成JSON解析后才允许进入账本。该低层故障注入最终隔离在短生命周期Python socket进程中，正常协议客户端仍为Node.js。

## 4. Main Findings

| 场景 | 通过/总数 | 主要结果 |
|---|---:|---|
| 截止等号 | 20/20 | HTTP 200 + ADMITTED |
| 截止少1毫秒 | 20/20 | HTTP 200 + REJECTED_TIME_BUDGET |
| 时延请求重复 | 20/20 | 两份响应完全相同 |
| 并发反序 | 20/20 | 后发先完成且决定分别正确 |
| Bundle基线 | 20/20 | 两维资源原子TENTATIVE |
| Bundle重复 | 20/20 | 同一Reservation且不重复占用 |
| 持久化后丢响应 | 20/20 | 重试恢复唯一Reservation |
| 半包断连 | 20/20 | 断连零副作用，完整重试成功 |

响应丢失场景的服务端事件显示每次两次业务处理均指向同一Reservation，最终`bundleCount=1`。半包场景先观察`bundleCount=0`和全部资源为零，再发送完整请求并观察`bundleCount=1`。

## 5. Statistical Validation

墙钟仅作localhost实现诊断。单次时延准入均值约3.27–3.67 ms；并发反序均值47.93 ms，主要由显式40 ms延迟构成；响应丢失恢复均值37.60 ms；半包流程均值257.60 ms，包含为隔离原生崩溃而启动独立socket进程的成本。

每场景报告20次的均值、样本SD、描述性95% t区间及min/median/P95/max。不做场景间显著性检验或效应量，因为场景请求数不同、执行顺序固定且含人工延迟。上述数字不是无线WCET、现场时延分布或确定性Profile输入。

## 6. Figure-by-Figure Interpretation

`figure-01-scenario-pass.svg`逐项显示8类场景均为20/20，避免总计160次掩盖某个复杂故障路径失败。这支持把八类场景整体加入HTTP回归。

`figure-02-localhost-latency.svg`给出均值与描述性区间。图中应注意半包和并发场景的高墙钟来自夹具进程/人工延迟，而非协议无线公式；因此下一阶段必须按请求和事件分解时间。

`figure-03-fault-checkpoints.svg`显示乱序、重复、响应丢失和半包四类故障共80/80实际激活并达到预期。它排除了“全绿是因为故障没有注入”的解释。

## 7. Failure Cases / Negative Results / Limitations

首次驱动器运行以退出码1静默结束，没有生成结果；服务端单独启动正常。当时没有足够日志恢复根因，因此记录为`UNRESOLVED_TRANSIENT_OR_UNOBSERVABLE_DRIVER_FAILURE`。加入未捕获异常与Promise拒绝报告提高了可观测性，但不构成根因证明。

连续复跑时，Node主进程执行原始半包socket断连偶发以`0xC0000409`原生崩溃。这是故障注入器失败，不是协议语义拒绝。将半包注入隔离到短生命周期Python进程后，完整160场景研究连续3次通过，随后一键流水线再次通过。

当前仍是单主机明文HTTP；不覆盖TLS、代理、跨主机连接池、证书撤销、并发资源争用或真实无线网络。

## 8. What Changed Our Belief

幂等键的作用已从SQLite函数测试推进到真实“提交成功但响应不可见”的HTTP不确定点。客户端不能把网络错误解释为事务失败；相同请求重放和服务端持久幂等记录共同构成确定性恢复机制。

半包试验也明确了业务副作用门槛：只要Body未读满或JSON未解析，任何资源预留都不应发生。同时，故障注入器必须被视为实验系统的一部分，否则夹具崩溃可能被误计为协议失败。

## 9. Next Actions

第52天进入受控网络注入。优先使用本机网络代理或Linux网络命名空间，把时延、连续丢包、响应丢失和重复从应用Header迁移到传输路径；至少区分Profile范围内的`B`与范围外`B+1`。

实验记录应同时保留：Profile解析上界、客户端墙钟、服务端处理时间、代理排队/丢包事件和最终资源状态。只有Profile内完成且范围外fail-closed同时成立，才能把实现证据连接到确定性协商主张。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day51/Test-HttpFaultInterop.ps1`
- HTTP服务端：`experiments/day51/http_server.py`
- Node客户端驱动：`experiments/day51/run_http_study.mjs`
- 半包隔离注入器：`experiments/day51/partial_body_client.py`
- 160条原始结果：`experiments/day51/data/http-study-results.jsonl`
- 场景时间摘要：`experiments/day51/data/scenario-latency-summary.csv`
- 负结果记录：`experiments/day51/data/integration-remediation.json`
- 严格分析：`experiments/day51/analysis-output/analysis-report.md`
- 图表说明：`experiments/day51/analysis-output/figure-catalog.md`
- 完整性清单：`experiments/day51/study-manifest.json`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第38节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C275–C286

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
