---
type: results-report
date: 2026-09-10
experiment_line: multi-resource
round: 1
purpose: atomic-bundle
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day27/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day27/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figure-catalog.md
  - 6g-rdinp-v0.4-draft/experiments/day27/data/seed-level-results.csv
linked_experiments:
  - 2026-09-09--concurrent-resource--r01--mechanism-separation.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Multi-resource / Round 1 / Atomic Bundle / 2026-09-10

## 1. 执行摘要

本轮回答“每一类资源都不超卖，是否足以保证多资源意图协商正确”。答案是否定的：标量容量安全是必要条件，但不能推出Bundle原子性或无死锁。

实验包含4个并发级别、2/3个资源维度、3个丢包率、每条件300个共同种子和4种机制，共28,800次方法运行。RDINP原子向量机制在7,200次运行中出现0次Bundle原子性破坏、0次等待环、0次标量容量越界、0次非全有或全无终态。

焦点条件`N=8、维度=2、loss=0.15`下，逐资源立即提交的Bundle原子性违例率为89.0%（Wilson 95% CI [84.95%, 92.06%]）；无序持有等待的死锁率为82.67%（[77.98%, 86.53%]）。有序持有等待把死锁降至0，但仍平均产生235.63 resource-unit·round的部分预留占用。原子向量没有严格子集预留，并比有序机制平均多完成0.2233个Bundle（配对bootstrap 95% CI [0.1767, 0.2700]，Holm校正`p<1e-12`）。

协议决策：单一逻辑资源协调者必须使用基于固定资源版本快照的一次性向量预留；任一维不可行就拒绝整个Bundle。分布式多所有者提交留到下一轮，不能用本轮证据宣称已经解决。

## 2. 实验身份与决策背景

- 实验线：multi-resource；
- 轮次：r01；
- 目的：分离标量容量安全、Bundle原子性和死锁避免；
- 上游证据：第24天证明单资源容量下界加原子Reservation可避免超卖；
- 决策压力：确认该结论能否直接推广到一个意图联合需要CPU、GPU、带宽等多类资源的情况。

本仓库未绑定Obsidian知识库，因此报告写入本地`outputs`，未执行外部知识库回写。

## 3. 设置与评价协议

每个维度的确定性容量下界为100。每个请求同时需要2或3个维度，每维需求从28到62生成；请求在第0–2轮到达，协商必须在第12轮前终止。PROPOSE和COMMIT最多发送3次，同一条件和种子下四种机制共享到达、需求、资源顺序和无线随机带。

| 因子 | 水平 |
|---|---|
| 并发意图数 | 2、4、8、16 |
| 资源维度 | 2、3 |
| 报文丢失率 | 0.05、0.15、0.30 |
| 每条件共同种子 | 300 |
| 机制 | 逐资源立即提交、无序持有等待、有序持有等待、RDINP原子向量 |

主要安全门禁依次为Bundle原子性违例、等待环和标量容量越界。只有通过安全门禁后，完整提交数、占用和消息数才用于效率比较。

## 4. 主要发现

### 4.1 全网格安全结果

| 方法 | 运行数 | Bundle原子性违例 | 等待环 | 标量容量越界 | 非全有或全无终态 |
|---|---:|---:|---:|---:|---:|
| 逐资源立即提交 | 7,200 | 5,467 | 0 | 0 | 5,467 |
| 无序持有等待 | 7,200 | 0 | 4,469 | 0 | 0 |
| 有序持有等待 | 7,200 | 0 | 0 | 0 | 0 |
| RDINP原子向量 | 7,200 | 0 | 0 | 0 | 0 |

最关键的负向结果是前三种机制的标量容量越界都为0。也就是说，只检查每个资源的`committed+tentative≤C^-`会同时把危险的部分永久提交和循环等待误判为“安全”。协议必须把安全对象从单个资源提升为意图Bundle。

### 4.2 焦点条件

| 方法 | 原子性违例率 | 死锁率 | 完整Bundle数 mean±SD | 部分预留成本 mean±SD | 物理发送 mean±SD |
|---|---:|---:|---:|---:|---:|
| 逐资源立即提交 | 89.00% | 0 | 0.847±0.631 | 0 | 10.28±1.57 |
| 无序持有等待 | 0 | 82.67% | 0.847±0.631 | 1,180.39±616.45 | 10.28±1.57 |
| 有序持有等待 | 0 | 0 | 1.723±0.448 | 235.63±216.88 | 11.28±1.51 |
| RDINP原子向量 | 0 | 0 | 1.947±0.225 | 0 | 11.54±1.45 |

原子向量相对有序获取平均增加0.2667次物理发送（95% CI [0.2100, 0.3267]），这是本轮观察到的主要协议开销；同时完整Bundle增加0.2233个，并消除严格子集预留。

## 5. 统计验证

二元比例报告Wilson 95%区间；焦点条件下的配对二元差异采用精确McNemar检验，计数和占用采用精确配对符号检验。效应量为配对均值差并报告2,000次配对bootstrap 95%区间；预声明的12项比较统一使用Holm校正。

| 原子向量减对照 | 指标 | 配对差 [95% CI] | Holm p |
|---|---|---:|---:|
| 对逐资源立即提交 | 原子性违例 | −0.8900 [−0.9267, −0.8533] | <1e-12 |
| 对无序持有等待 | 死锁 | −0.8267 [−0.8700, −0.7833] | <1e-12 |
| 对有序持有等待 | 死锁 | 0 [0, 0] | 1 |
| 对有序持有等待 | 完整Bundle数 | +0.2233 [+0.1767, +0.2700] | <1e-12 |
| 对无序持有等待 | 部分预留成本 | −1,180.39 [−1,253.25, −1,110.20] | <1e-12 |
| 对有序持有等待 | 部分预留成本 | −235.63 [−259.91, −211.08] | <1e-12 |

300个种子是独立分析单位；一个场景内的多个请求不作为独立样本，避免伪重复。

## 6. 逐图解释

### 图1：Bundle原子性违例

![Bundle原子性违例](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figures/figure-01-bundle-atomicity-vs-concurrency.svg)

该图检验“逐资源容量安全是否等于意图安全”。逐资源立即提交随并发增加产生部分永久提交，而其标量容量仍不越界，因此论文中的安全指标必须增加Bundle级原子性。

### 图2：等待环

![等待环](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figures/figure-02-deadlock-vs-concurrency.svg)

无序持有等待形成循环依赖；有序获取和原子向量均为0。该结果支持把字典序锁定作为实现防线，但有序逐维获取仍不是最终协议语义。

### 图3：完整提交数

![完整Bundle数](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figures/figure-03-completed-bundles-vs-concurrency.svg)

原子向量在通过安全门禁后仍没有以明显的完整提交损失换取安全；焦点条件反而高于有序获取。逐资源立即提交的数值不能单独比较，因为它隐藏了大量部分永久提交。

### 图4：部分预留成本

![部分预留成本](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figures/figure-04-partial-hold-cost-vs-concurrency.svg)

两种逐维tentative机制都会在Bundle尚不可用时占住严格子集；原子向量只会持有完整Bundle或什么都不持有，因此该指标为0。

## 7. 失败、负向结果与局限

- 标量不超卖并不能证明意图正确，这是本轮最重要的反例；
- 仅统一获取顺序可以消除当前模型中的循环等待，但仍有部分占用和队头阻塞；
- 仿真使用合成需求与离散调度轮次，不代表真实CPU/GPU/无线资源分布；
- 当前SQLite实现代表一个逻辑可串行化协调者，不包含协调者故障、网络分区或复制日志；
- Bundle接口适配器把`authenticated=true`视为外层已完成真实验签；本轮没有重复实现第25天JWS/COSE密码路径；
- `resource-unit·round`是抽象占用面积，不是能耗或经济成本；
- 本轮没有证明多个独立资源智能体之间能实现无阻塞原子提交；
- 0次观测不是总体风险严格为0，焦点条件300次零事件的Wilson上界约为1.26%。

## 8. 本轮改变了什么认识

第24天的单资源不变量不能直接逐维复制后就称为多资源正确。多资源协议需要新增一个Bundle级不变量：任何可见终态中，一个意图请求的资源集合要么全部提交，要么全部未提交。资源版本摘要、幂等键和fencing token都必须绑定整个向量，而不是每个Item各自独立。

## 9. 下一步

1. 第28天研究多个独立资源Agent下的确定性提交：对比2PC、带截止时间的Presumed Abort和协调者日志复制；
2. 为Bundle加入`PREPARED/COMMIT_DECIDED/ABORT_DECIDED`恢复状态和决策证书；
3. 注入协调者在prepare后、decision持久化前后崩溃，以及COMMIT/ACK丢失；
4. 把事务和日志复制的最坏处理时间加入第26天`P_X/S_X`预算；
5. 在没有可证明故障模型前，不宣称分布式非阻塞或拜占庭容错。

## 10. 成果与复现索引

- [严格分析](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/analysis-report.md)
- [统计附录](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/stats-appendix.md)
- [图目录](6g-rdinp-v0.4-draft/experiments/day27/analysis-output/figure-catalog.md)
- [种子级数据](6g-rdinp-v0.4-draft/experiments/day27/data/seed-level-results.csv)
- [配对比较](6g-rdinp-v0.4-draft/experiments/day27/data/paired-contrasts.csv)
- [强制等待环轨迹](6g-rdinp-v0.4-draft/experiments/day27/data/forced-cycle-example.json)
- [仿真器](6g-rdinp-v0.4-draft/experiments/day27/multi_resource_simulator.py)
- [原子账本](6g-rdinp-v0.4-draft/reference/multi_resource_bundle.py)
- [接口定义](6g-rdinp-v0.4-draft/resource-bundle-request.schema.json)

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day27\Test-MultiResourceStudy.ps1'
```
