---
type: results-report
date: 2026-09-14
experiment_line: protocol-interface-freeze
round: 1
purpose: first-stage-baseline
status: active
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day49/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day49/analysis-output/stats-appendix.md
linked_experiments:
  - 6g-rdinp-v0.4-draft/experiments/day49/research-question.md
linked_results:
  - 2026-09-14--timing-ablation--r01--mechanism-necessity.md
---

# Protocol Interface Freeze / Round 1 / First-stage Baseline / 2026-09-14

## 1. Executive Summary

第49天完成V0.4-draft第一阶段协议与接口冻结。自动注册表从Schema、OpenAPI和CDDL中枚举36个消息类型、23个端点、35个根JSON Schema、50个错误码、112条状态值绑定、6个签名scope、12份OpenAPI文档和1份紧凑编码绑定。九个冻结门禁全部通过，四类结构诊断均为空。

首次审计发现4类、共11个问题实例：1处`ACCEPT_RECEIPT`重复定义、1处时延准入响应Schema错绑、8份OpenAPI版本漂移和1个中央错误码遗漏。全部修复后残留为0。动态智能体发现继续明确排除，不进入本阶段接口面。

## 2. Experiment Identity and Decision Context

Day46–48已经给出解析时延闭包、事件级细化和六类机制反例。进入论文与第二实现前，需要把分散在多个文件中的消息、状态、错误和接口变成唯一可审计基线，否则后续实现差异无法区分是算法差异还是协议定义漂移。

本轮回答的不是“系统运行得多快”，而是“当前声明集是否闭合、唯一、可追踪，并且没有把后续动态发现偷偷混入第一阶段”。

## 3. Setup and Evaluation Protocol

生成器扫描根目录35个JSON Schema、12份OpenAPI和1份CDDL，抽取根及嵌套`messageType`、HTTP方法/路径/`operationId`、外部引用、受控状态字段、错误码和签名scope。未被OpenAPI直接引用的Schema必须进入五类显式处置之一；结果状态到错误接口的8条映射必须落入中央错误枚举。

预注册九个门禁：引用闭合、操作唯一、消息定义唯一、Schema全分类、错误映射闭合、版本一致、收据单源、时延准入专用契约和动态发现排除。注册表与诊断均由源文件重新生成，随后执行独立单元与接口一致性测试。

## 4. Main Findings

| 冻结对象 | 数量 | 结果 |
|---|---:|---|
| 消息类型 | 36 | 唯一且具有规范来源 |
| HTTP/RPC端点 | 23 | `operationId`全局唯一 |
| 根JSON Schema | 35 | 30个OpenAPI绑定 + 5个显式处置 |
| 中央错误码 | 50 | 8条结果—错误映射全部闭合 |
| 状态值绑定 | 112 | 字段、值、来源可追溯 |
| 签名scope | 6 | 规范Schema可追溯 |
| OpenAPI / CDDL | 12 / 1 | 版本与绑定一致 |

`ACCEPT_RECEIPT`现在只由`accept-receipt.schema.json`定义，终态证据改为外部引用。`POST /replicated-resource-timing/admit`现在返回专用`REPLICATED_RESOURCE_TIMING_ADMISSION`，与执行后的时延结果分离。所有公开声明使用`0.4-draft`。

## 5. Statistical Validation

本轮是完整有限清单的静态审计，不是抽样试验，因而不报告p值、置信区间、样本效应量或多重比较校正。计数描述当前冻结对象；例如112是“状态字段—值—来源”绑定数，不应表述为112种互异运行状态。

“九项全通过”和“已知残留为0”只在生成器当前检查范围内成立，不能推断实现缺陷概率为0。首次失败记录作为门禁有效性的负向证据保留。

## 6. Figure-by-Figure Interpretation

`figure-01-message-types-by-category.svg`显示36个消息类型分布在六个协议类别，其中证明传输13个、资源与决定12个，是当前接口面的主体。该图表示声明数量，不代表运行频率或代码复杂度。

`figure-02-schema-disposition.svg`显示35个根Schema中30个被OpenAPI直接绑定，另外5个分别取得研究证据、Profile内嵌、内部持久记录、遗留聚合或注册表元Schema处置，未分类项为0。

`figure-03-prefreeze-remediation.svg`保留11个首次审计问题实例：版本漂移8个，其余三类各1个。它说明冻结过程实际改变并收紧了协议，而不是为原文件补一张形式化清单。

## 7. Failure Cases / Negative Results / Limitations

第一次生成注册表未通过版本一致性门禁，随后又通过交叉检查定位到重复定义、响应错绑和错误码遗漏。若只保留最终全绿结果，将无法证明检查器能发现真实接口债务，因此这些失败被写入`remediation-log.csv`。

静态闭包不等于跨语言互操作，也不验证JSON规范化、签名字节、真实无线时延、并发实现调度或设备级WCET。拜占庭容错、成员重配置、动态发现和无界分区均不在冻结声明中。

## 8. What Changed Our Belief

此前容易把“协议规范”理解为一组Schema和接口文件；本轮表明真正可冻结的对象应是可自动再生的关系闭包：消息必须有唯一正文，端点必须绑定正确阶段的对象，结果语义必须闭合到错误码，签名scope与紧凑编码必须能追踪到来源。

最关键的修正是准入与执行结果分离。两者虽然共享时延Profile，但一个决定是否允许进入PREPARE，另一个证明实际终态；混用Schema会让客户端无法可靠区分控制决策和执行证据。

## 9. Next Actions

下一阶段应建设独立的第二实现/客户端，直接读取冻结OpenAPI与Schema，开展跨实现互操作：合法/非法向量、签名scope、幂等重放、错误映射、等号截止和资源副作用。随后将Day46–48的模型运行在可控丢包、时延与时钟偏差的网络仿真或Linux `tc netem`环境中，区分模型保证与实现开销。

论文材料同步整理为：系统/故障模型、资源感知Profile、协商状态机、确定性上界定理、事件细化、机制消融、接口冻结方法和适用边界。动态发现留作第二阶段独立扩展。

## 10. Artifact and Reproducibility Index

- 一键入口：`6g-rdinp-v0.4-draft/experiments/day49/Test-ProtocolRegistry.ps1`
- 规范注册表：`6g-rdinp-v0.4-draft/protocol-registry-v0.4-draft.json`
- 注册表Schema：`6g-rdinp-v0.4-draft/protocol-registry.schema.json`
- 六类明细表：`experiments/day49/data/*-registry.csv`
- 修复审计：`experiments/day49/data/remediation-log.csv`
- 严格分析：`experiments/day49/analysis-output/analysis-report.md`
- 图表说明：`experiments/day49/analysis-output/figure-catalog.md`
- 规范条款：`PROFILE生命周期与漂移处理规范_V0.4草案.md`第36节
- 一致性矩阵：`conformance/接口一致性矩阵_V0.4.csv` C251–C262
- 完整性清单：`experiments/day49/study-manifest.json`

当前目录未绑定Obsidian知识库，因此未执行Obsidian回写。
