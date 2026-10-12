---
type: results-report
date: 2026-09-09
experiment_line: concurrent-resource
round: 1
purpose: mechanism-separation
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day24/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day24/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figure-catalog.md
  - 6g-rdinp-v0.4-draft/experiments/day24/data/seed-level-results.csv
linked_experiments:
  - 2026-09-09--profile-commit-race--r01--mechanism-comparison.md
  - 2026-09-09--deterministic-bound--r01--finite-grid-verification.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Concurrent Resource / Round 1 / Mechanism Separation / 2026-09-09

## 1. 执行摘要

本轮研究并发意图争用同一资源且资源容量在协商期间有界下降时，RDINP的哪些机制分别负责资源安全和在途协商保全。

参数网格包含4个并发级别、4个资源变化概率、3个丢包率、每条件300个共同随机种子和4种机制，共57,600次方法运行。完整RDINP在14,400次运行中容量越界为0、签约容量下界违例为0；所有3,827个在途变化竞态均得到保全。去掉`REVOKE_PENDING`后仍保持零超卖，但3,827个在途竞态全部被拒绝。

焦点条件`N=8, γ=0.5, loss=0.15`下，完整RDINP与无待决消融的安全利用率分别为0.7604与0.7125，配对差为+0.0479，95% bootstrap CI [0.0340, 0.0629]，Holm校正后`p=3.754e-7`；有竞态的106个配对场景中，在途保全率差为+1.0000。完整机制为此平均支付754.19 resource-unit·ms的待决状态占用。

协议决策：保留并分开规定两个机制。容量下界上的原子预留负责“不超卖”；`REVOKE_PENDING`负责资源版本切换时“不牺牲已经暴露的合法OFFER/COMMIT”。

## 2. 实验身份与决策背景

- 实验线：concurrent-resource；
- 轮次：r01；
- 目的：分离并发准入、资源变化和待决撤销的机制贡献；
- 上游证据：第19天已经发现Profile撤销—COMMIT竞态，第23天验证了方向性最坏完成界；
- 决策压力：确认资源安全来自何处，以及`REVOKE_PENDING`是否只是保守状态还是能提高可行结果。

本仓库没有绑定Obsidian项目知识库，因此报告写入本地`outputs`，未执行Daily、项目记忆或外部知识库回写。

## 3. 设置与评价协议

### 3.1 资源与场景

资源方初始观测容量为100，签约最大下降量为25，因此确定性准入容量下界为：

```text
C^- = 100 - 25 = 75
```

资源变化发生时，实际下降量均匀取5至25，不突破声明前提。一次场景至多发生一次容量变化。参数网格为：

| 参数 | 取值 |
|---|---|
| 并发请求数`N` | 2、4、8、16 |
| 资源变化概率`γ` | 0、0.25、0.50、0.75 |
| 单次报文丢失率 | 0.05、0.15、0.30 |
| 每条件共同种子 | 300 |
| 截止预算 | 320 ms |

同一条件和种子下，四种方法共享请求到达、需求量、容量变化及报文随机带，分析单位为“场景种子”。

### 3.2 四种机制

| 方法 | 有界发送/重试 | 原子预留 | 按容量下界准入 | `REVOKE_PENDING` |
|---|---:|---:|---:|---:|
| 构造一次发送 | 一次 | 否 | 否 | 否 |
| 构造固定超时 | 固定次数 | 否 | 否 | 否 |
| 无待决RDINP | 是 | 是 | 是 | 否，变化时释放在途预留 |
| 完整RDINP V0.4 | 是 | 是 | 是 | 是 |

前两项是为隔离“无预留/无版本屏障”而构造的机制对照，不是A2A协议栈或任何A2A实现的性能测量，不能写成“A2A会产生该结果”。

### 3.3 指标

- 容量越界：任意时刻已提交需求超过实际容量；
- 容量下界违例：RDINP的`committed + tentative > C^-`；
- 原始可行利用率：`min(committed, finalCapacity) / finalCapacity`；
- 安全利用率：未发生容量越界时为`committed/finalCapacity`，发生越界则记0；
- 在途保全率：资源变化竞态中被合法接受的COMMIT比例；
- 待决占用：仅`REVOKE_PENDING`期间的资源量—时间面积；
- 延迟：每场景已确认请求的最近秩P95。

安全利用率是主要效率指标，因为原始利用率会错误奖励超卖。

## 4. 主要发现

### 4.1 全网格结果

| 方法 | 运行数 | 容量越界 | 越界率 | 平均安全利用率 | 在途竞态保全 | 平均待决占用 |
|---|---:|---:|---:|---:|---:|---:|
| 构造一次发送 | 14,400 | 5,056 | 35.11% | 0.2827 | 3,479/3,479 | 0 |
| 构造固定超时 | 14,400 | 7,630 | 52.99% | 0.2776 | 4,980/4,980 | 0 |
| 无待决RDINP | 14,400 | 0 | 0% | 0.5895 | 0/3,827 | 0 |
| 完整RDINP V0.4 | 14,400 | 0 | 0% | 0.6395 | 3,827/3,827 | 465.67 |

构造对照在并发增加后暴露出陈旧OFFER并行提交问题：固定超时方法在`N=2、4、8、16`的聚合越界率分别为0%、13.00%、98.94%、100%；一次发送方法分别为0%、3.50%、50.67%、86.28%。这说明重传本身不能替代原子预留，反而可能提高陈旧成功消息被送达的机会。

两种RDINP在全部并发级别保持零越界。两者使用同一准入规则，因而可以把该结果归因于容量下界和原子Reservation，而不能归因于`REVOKE_PENDING`。

### 4.2 焦点条件

焦点条件为`N=8, γ=0.5, loss=0.15`，每方法300个配对场景：

| 方法 | 容量越界 | 安全利用率 | 原始可行利用率 | 在途保全（竞态数） | P95延迟均值 | 待决占用 |
|---|---:|---:|---:|---:|---:|---:|
| 构造一次发送 | 54.33% | 0.3465 | 0.8898 | 100%（104） | 87.16 ms | 0 |
| 构造固定超时 | 100% | 0 | 1.0000 | 100%（169） | 117.97 ms | 0 |
| 无待决RDINP | 0% | 0.7125 | 0.7125 | 0%（150） | 104.32 ms | 0 |
| 完整RDINP V0.4 | 0% | 0.7604 | 0.7604 | 100%（150） | 105.48 ms | 754.19 |

固定超时对照的原始利用率达到1.0，但所有场景都发生容量越界，因此安全利用率为0。这正是必须同时报告安全性和利用率的原因。

### 4.3 机制分离

实验支持以下因果拆分：

```text
容量下界 + 原子预留
        └── 零超卖

REVOKE_PENDING + 原预留/fencingToken持续有效
        └── 资源变化期间保全合法在途COMMIT
```

无待决消融通过立即释放Reservation并拒绝迟到COMMIT维持安全；完整RDINP则把Reservation转入待决状态，因此在不突破容量下界的前提下完成更多已暴露意图。

## 5. 统计验证

容量越界率报告95% Wilson区间，配对二元比较使用精确McNemar检验；利用率、在途保全率、延迟和零膨胀占用使用精确配对符号检验。效应量是配对均值/风险差及2,000次配对bootstrap 95%区间。9项预声明焦点比较统一进行Holm校正。

关键比较如下：

| 比较（完整RDINP减对照） | 配对数 | 差异 [95% CI] | Holm p |
|---|---:|---:|---:|
| 对一次发送：容量越界 | 300 | −0.5433 [−0.5967, −0.4867] | <1e-12 |
| 对固定超时：容量越界 | 300 | −1.0000 [−1.0000, −1.0000] | <1e-12 |
| 对无待决：容量越界 | 300 | 0 [0, 0] | 1 |
| 对无待决：安全利用率 | 300 | +0.0479 [0.0340, 0.0629] | 3.754e-7 |
| 对无待决：在途保全率 | 106 | +1.0000 [1.0000, 1.0000] | <1e-12 |
| 对无待决：待决占用 | 300 | +754.19 [652.02, 867.29] | <1e-12 |
| 对固定超时：P95延迟均值 | 300 | −12.49 ms [−14.40, −10.62] | <1e-12 |

在途保全检验只纳入两种RDINP都实际出现竞态的106个种子；聚合事件数150用于描述，不充当独立样本，从而避免伪重复。

## 6. 逐图解释

### 图1：容量越界随并发变化

![容量越界随并发变化](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figures/figure-01-capacity-violation-vs-concurrency.svg)

构造对照的越界率随并发急剧上升，两种RDINP曲线保持为0。图中最重要的不是完整RDINP优于消融，而是二者重合：零超卖属于原子下界准入机制。

### 图2：安全利用率随并发变化

![安全利用率随并发变化](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figures/figure-02-safe-utilization-vs-concurrency.svg)

超卖场景记0后，构造对照在高并发下的“高原始利用率”消失。完整RDINP在所有并发级别不违反安全，并因保全在途提交而总体高于消融。

### 图3：在途COMMIT保全率

![在途COMMIT保全率](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figures/figure-03-inflight-preservation-vs-change.svg)

当资源变化概率大于0时，完整RDINP保全所有符合窗口的竞态COMMIT，无待决消融保全率为0。该图直接支持保留`REVOKE_PENDING`。

### 图4：待决状态资源成本

![待决状态资源成本](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figures/figure-04-pending-cost-vs-change.svg)

完整机制的保全不是免费收益：变化越频繁，待决资源量—时间面积越大。该指标应作为后续窗口优化的约束，而不是把保全率单独最大化。

## 7. 失败、负向结果与局限

- “固定超时重传能解决不可靠网络”被否定：没有原子预留时，更多送达机会并不提供资源一致性；
- `REVOKE_PENDING`不是零超卖的原因：消融同样零超卖，不能把两项贡献合并宣传；
- 模型只有一个同质资源、一次容量变化和一个集中式原子账本；
- 实际下降严格在签约下界内，尚未覆盖下层契约被突破后的恢复；
- 未建模多资源联合约束、分布式Reservation存储、真实密码学、排队和能耗；
- 构造对照不代表A2A、ACP或ADP规范实现，不能据此做协议品牌优劣结论；
- `resource-unit·ms`是仿真占用面积，不等于能量或经济成本。

## 8. 本轮改变了什么认识

此前可以笼统地说“资源感知与待决状态共同避免异常”。本轮把论断收紧为两个可独立验证的性质：

1. 资源安全不变量：所有并发准入和提交必须串行化到同一资源版本，并满足`committed + tentative ≤ C^-`；
2. 在途保全不变量：已经签发、窗口仍有效的OFFER在Profile/资源版本撤销时不得立即释放，应保持原Reservation和fencing token至接收窗口关闭。

这也确定了论文消融结构：必须分别去掉原子预留和`REVOKE_PENDING`，不能只与一个“完整传统协议”做黑盒比较。

## 9. 后续动作

1. 第25天接入真实RFC 8785规范化和JWS/COSE签名，测量签名、验签、消息字节和截止预算占用；
2. 增加签名失败、旧`resourceVersion`、fencing token重放及密钥轮换测试；
3. 第26天扩展到两类资源联合约束，检查逐资源安全是否足以推出意图整体可行；
4. 第27天把当前集中式原子账本替换为可配置的持久化/分布式事务延迟，重新计算最坏处理界`P_X`；
5. 在论文中把本轮定位为机制消融，不把构造对照命名为A2A性能实验。

## 10. 成果与复现索引

- 严格分析：[analysis-report.md](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/analysis-report.md)
- 统计附录：[stats-appendix.md](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/stats-appendix.md)
- 图目录：[figure-catalog.md](6g-rdinp-v0.4-draft/experiments/day24/analysis-output/figure-catalog.md)
- 条件汇总：[condition-summary.csv](6g-rdinp-v0.4-draft/experiments/day24/data/condition-summary.csv)
- 配对比较：[paired-contrasts.csv](6g-rdinp-v0.4-draft/experiments/day24/data/paired-contrasts.csv)
- 种子级数据：[seed-level-results.csv](6g-rdinp-v0.4-draft/experiments/day24/data/seed-level-results.csv)
- 示例轨迹：[paired-contention-example.json](6g-rdinp-v0.4-draft/experiments/day24/data/paired-contention-example.json)
- 仿真器：[concurrent_resource_simulator.py](6g-rdinp-v0.4-draft/experiments/day24/concurrent_resource_simulator.py)
- 一键复现：[Test-ConcurrentResourceStudy.ps1](6g-rdinp-v0.4-draft/experiments/day24/Test-ConcurrentResourceStudy.ps1)

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day24\Test-ConcurrentResourceStudy.ps1'
```
