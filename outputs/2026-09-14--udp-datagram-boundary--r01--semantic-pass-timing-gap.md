---
type: results-report
date: 2026-09-14
experiment_line: udp-datagram-boundary
round: 1
purpose: semantic-pass-timing-gap
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day53/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day53/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day53/research-question.md
linked_results:
  - 2026-09-14--logical-loss-proxy--r01--bounded-vs-breach.md
---

# UDP Datagram Boundary / Round 1 / Semantic Pass, Timing Gap / 2026-09-14

## 1. Executive Summary

第53天将协议尝试从完整HTTP逻辑传输推进到真实UDP数据报边界。Node客户端、独立UDP代理、UDP→HTTP网关和SQLite后端完成48格、144次试验：144/144语义预言机通过，界内72/72成功，越界72/72确定性关断，状态与代理事件均144/144正确。最大UDP负载927字节。

但确定性时间门禁未通过。UDP无响应需要接收超时，当前80 ms超时不在Profile的`B·R`项中；48条正B界内轨迹存在80–160 ms未规范调度等待。因此结论是“语义安全通过，时间集成阻塞”，全局一致性测试扩展至108项以固定这一负结果。

## 2. Experiment Identity and Decision Context

Day52验证了独立HTTP代理对完整请求/响应的逻辑丢失，但HTTP连接关闭通常会立即产生错误，掩盖无连接传输如何判断“一个响应已经丢失”。UDP使每次协议尝试具有清晰数据报边界，也迫使客户端显式实现丢失检测定时器。

目标不是证明UDP适合作为最终绑定，而是检查从解析Profile到真实传输调度器之间是否缺少可执行语义。

## 3. Setup and Evaluation Protocol

固定`B={0,1,2}`、`D={2,5} ms`、`R={4,8} ms`、请求/响应丢失及界内/B+1越界，每格重复3次。代理逐数据报记录接收、转发、丢弃和交付。请求路径调用时延准入；响应路径调用Bundle预留并用同一幂等键重试。

每次请求与响应均为单个UDP发送，研究门槛为1400字节。客户端每次尝试最多等待80 ms响应，超时后再等待R，最多执行B+1次。

## 4. Main Findings

| 路径 | 情形 | 通过/总数 | 结果 | 后端状态 |
|---|---|---:|---|---|
| 请求数据报 | 界内 | 36/36 | ADMITTED | 0 Bundle |
| 请求数据报 | B+1 | 36/36 | ASSUMPTION_BOUND_EXCEEDED | 0 Bundle |
| 响应数据报 | 界内 | 36/36 | BUNDLE_RESERVED | 唯一TENTATIVE Bundle |
| 响应数据报 | B+1 | 36/36 | ASSUMPTION_BOUND_EXCEEDED | 唯一TENTATIVE Bundle |

B=0/1/2时尝试数严格为1/2/3。144条代理事件逐项匹配故障计划，响应重试没有创建第二Reservation。全局最大数据报927字节，低于1400字节研究门槛。

## 5. Statistical Validation

按`phase × contract × B`分成12层，每层n=12。B+1轨迹墙钟均值随B约从88 ms、195–197 ms增加到306–307 ms，主要由每次80 ms接收超时和R组成。报告均值、样本SD、描述性95% t区间和经验P95/max。

执行顺序固定，层内混合D和R，也不是无线总体随机抽样，因此不执行p值、效应量或多重比较。语义结论来自离散预言机和事件/状态检查，不依赖墙钟统计。

## 6. Figure-by-Figure Interpretation

`figure-01-udp-contract-outcomes.svg`显示四组均36/36语义通过，但副标题明确时间门禁仍阻塞。它防止把安全结果误写成完整确定性保证。

`figure-02-udp-attempts.svg`显示所有B值均严格停在B+1次。数据报边界没有引入额外重试或提前停止。

`figure-03-datagram-size-ceiling.svg`显示两条路径的最大负载均低于1400字节，全局最大927字节。这只说明单应用数据报成立，不证明路径MTU或IP层绝不分片。

## 7. Failure Cases / Negative Results / Limitations

核心负结果是丢失检测未被Profile闭合：当前客户端的80 ms接收超时与R相加，而公式只显式包含`B·R`。正B界内48条轨迹的进入最终尝试前等待比该项多80–160 ms。其他路径裕量即使能覆盖总墙钟，也不能证明组成项正确。

环境方面，主机没有WSL发行版、Docker、Podman或`tc netem`，所以本轮没有内核队列、IP抓包或无线帧证据。另有一次一键复跑在Node摘要前非零退出；随后可观测复跑144/144通过，根因仍未决。

## 8. What Changed Our Belief

此前把R视为一个可直接进入公式的重试间隔；真实无连接传输表明，“何时知道失败”本身也是协议机制。若R是RTO，就必须定义起算点、迟到响应和最后一次等待；若R只是失败后的间隔，就必须另外预算有界检测时间。

这形成了一个清晰、可发表的协议设计贡献点：将无线连续失败假设从抽象B/R参数映射为可执行、可审计的传输定时器契约。

## 9. Next Actions

第54天比较三种语义：R即发送后RTO、显式`lossDetectionTimeoutMs`、下层有界失败通知。用可实现性、公式改动、兼容性和证明复杂度选择一种，并生成等号/少1与迟到响应反例。

第55–56天实现绝对时刻调度器并进行事件细化/TLA+验证。第57天前需要准备可运行的Linux发行版或容器环境；之后才能执行`tc netem`、内核计数器和分组轨迹试验。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day53/Test-UdpDatagramStudy.ps1`
- Node UDP客户端：`experiments/day53/run_udp_datagram_study.mjs`
- UDP代理：`experiments/day53/udp_datagram_proxy.py`
- UDP→HTTP网关：`experiments/day53/udp_http_gateway.py`
- 144条原始结果：`experiments/day53/data/udp-datagram-results.jsonl`
- 环境能力：`experiments/day53/data/environment-capability.json`
- 负结果：`experiments/day53/data/integration-remediation.json`
- 严格分析：`experiments/day53/analysis-output/analysis-report.md`
- 完整性清单：`experiments/day53/study-manifest.json`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第40节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C299–C310

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
