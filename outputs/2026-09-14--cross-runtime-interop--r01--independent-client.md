---
type: results-report
date: 2026-09-14
experiment_line: cross-runtime-interop
round: 1
purpose: independent-client
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day50/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day50/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day50/research-question.md
linked_results:
  - 2026-09-14--protocol-interface-freeze--r01--first-stage-baseline.md
---

# Cross-runtime Interop / Round 1 / Independent Client / 2026-09-14

## 1. Executive Summary

第50天完成不导入Python参考实现的Node.js第二客户端及其接口定义。客户端独立实现确定性时延公式、RFC 8785 JCS研究路径、Profile摘要、准入结果和Ed25519 detached JWS构造，并从昨日冻结注册表核对两个核心端点与8条错误路由。

跨运行时检查464/464通过：Node客户端与Python服务侧的432个时延响应逐字段一致；18个签名正负决定符合预期；6步资源事务的响应和SQLite副作用一致；8条结果—错误映射全部闭合。全局一致性套件扩展至99项。

## 2. Experiment Identity and Decision Context

Day49只证明接口声明闭合，尚不能证明其他实现能够正确消费。Day50的决策问题是：现有冻结对象能否支持一个不复用核心参考代码的第二客户端，同时保持确定性边界、安全scope和资源原子语义。

客户端与服务端的职责被拆开：Node.js生成请求、摘要和签名；Python处理时延与资源状态；既有独立验签器检查detached JWS。测试证据不增加生产消息类型或端点。

## 3. Setup and Evaluation Protocol

时延域使用144个Profile，并为每个Profile构造认证截止相等、少1毫秒和多1毫秒三类请求，共432对。比较不是只看`admitted`，而是对协议/版本、消息类型、Profile标识与摘要、决定、截止、所需截止、裕量和`prepareAllowed`完整对象做等价检查。

签名域覆盖冻结注册表的六个scope，每个scope包含合法、签名后载荷篡改和错误预期scope三个向量。资源域顺序执行预留、完全重放、幂等冲突、不可行请求、等号提交和提交重放，并比较每步前后资源状态。错误域检查8条冻结映射均进入中央枚举。

## 4. Main Findings

| 检查家族 | 通过/总数 | 关键判据 |
|---|---:|---|
| 时延响应 | 432/432 | 完整响应及Profile摘要一致 |
| 签名决定 | 18/18 | 6个合法接受、12个攻击拒绝 |
| 资源操作 | 6/6 | 响应和持久副作用均符合预言机 |
| 错误路由 | 8/8 | 全部进入中央错误枚举 |

截止等号和多1毫秒各144/144准入；少1毫秒144/144确定性拒绝。完全Bundle重放保持8.5 MiB和4.5 MHz tentative不变；两类失败均未增加Bundle或资源占用；等号提交将两维资源一次性从tentative移动到committed，提交重放不重复计账。

## 5. Statistical Validation

这是预设有限域的确定性互操作检查，没有随机抽样、种子或可交换重复，因而不报告均值±标准差、置信区间、p值、效应量或多重比较校正。

464是四类不同契约检查的总数，不能作为464个独立统计样本。100%通过说明当前公开测试域内未发现分歧，不提供其他实现或现场网络的失败概率上界。

## 6. Figure-by-Figure Interpretation

`figure-01-interoperability-families.svg`把每个检查家族分别画出正确量/总量，避免432个时延样本掩盖较小的签名、资源或错误家族。四个家族都达到各自门禁。

`figure-02-deadline-boundaries.svg`显示跨语言实现都采用闭区间：等号与多1毫秒准入，少1毫秒拒绝。该结果把关键比较谓词从“Python代码行为”提升为第二实现可复现的接口语义。

`figure-03-signature-negative-controls.svg`显示合法签名6/6接受，同时载荷篡改和scope错误各6/6拒绝。这排除了“互操作成功只是验签器宽松接受”的解释。

## 7. Failure Cases / Negative Results / Limitations

本轮流水线没有出现非预期集成失败，因此尚未通过自然故障验证客户端诊断信息是否足够。预设负向控制均成功激活：144个少1毫秒请求被拒绝、12个签名攻击被拒绝，幂等冲突与资源不可行均返回精确错误且无状态副作用。

两个实现仍运行于同一Windows主机；验签双方共享Node/OpenSSL密码提供者，资源Oracle仍是Python/SQLite。客户端JCS实现覆盖本研究I-JSON向量，但尚未执行RFC 8785完整官方数值语料。未覆盖真实HTTP、代理重写、证书路径、撤销、并发客户端和无线链路。

## 8. What Changed Our Belief

Day49的冻结清单已经具有实际可消费性，而不只是文档索引。第二客户端在没有调用Python公式的条件下得到432份逐字段相同响应，说明时延公式、摘要输入和闭区间规则足够明确。

资源互操作进一步表明，协议兼容性不能只看JSON结构。相同Reservation、失败前后数据库不变、tentative到committed的原子移动都属于接口的一部分，应进入后续HTTP互操作门禁。

## 9. Next Actions

第51天应把当前函数级交互升级为真实HTTP进程边界：启动服务端、让Node客户端通过冻结URL和Content-Type调用，注入重复、乱序、响应丢失和连接中断，记录请求ID、幂等键、状态副作用和端到端墙钟。

随后进入可控网络层，把客户端与服务端置于Linux `tc netem`或网络仿真环境，注入Profile声明范围内外的时延与连续丢包。分析必须把实现处理耗时与无线预算分开，不能用墙钟P99替代确定性上界。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day50/Test-CrossRuntimeInterop.ps1`
- 独立客户端：`experiments/day50/independent-client/rdinp_client.mjs`
- TypeScript接口：`experiments/day50/independent-client/rdinp_client.d.ts`
- 时延配对：`experiments/day50/data/timing-interop-results.csv`
- 签名结果：`experiments/day50/data/signature-interop-results.csv`
- 资源轨迹：`experiments/day50/data/resource-flow-results.json`
- 严格分析：`experiments/day50/analysis-output/analysis-report.md`
- 图表目录：`experiments/day50/analysis-output/figure-catalog.md`
- 完整性清单：`experiments/day50/study-manifest.json`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第37节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C263–C274

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
