# 第12天成果：突发丢包与Profile校准分析

**日期：** 2026-09-09  
**研究问题：** 如何从无线观测数据估计连续丢包界`B`，以及估计误差如何影响确定性协商承诺？

## 1. 完成结果

已完成Gilbert–Elliott突发丢包模型、训练/测试分离的Profile校准实验和校准证据接口草案。

| 项目 | 结果 |
|---|---:|
| Gilbert–Elliott信道等级 | 3种 |
| 校准策略 | 4种 |
| 每种信道的独立校准种子 | 200个 |
| 种子级结果 | 2400行 |
| 策略—协商评估 | 600000次 |
| 单元测试 | 6/6通过 |
| 64包长突发截断 | 0次 |
| 校准JSON Schema样例 | 通过 |

## 2. 实验设计

### 2.1 突发信道

使用两状态Gilbert–Elliott模型：

- GOOD状态具有低丢包率；
- BAD状态具有高丢包率；
- 状态转移形成连续相关的突发丢包；
- mild、moderate、severe三种模型的平稳平均丢包率分别约为2.29%、11.57%和33.92%。

平均丢包率相同不代表连续丢包分布相同。实验专门构造了平均丢包率匹配的IID Bernoulli训练数据，用于检验忽略突发相关性的后果。

### 2.2 训练和测试隔离

每个种子分别生成：

- I→R训练轨迹4000包；
- R→I训练轨迹4000包；
- 独立的测试轨迹；
- 250次测试协商，每次包含四个方向消息。

Profile的`BIR`和`BRI`只从训练轨迹估计，不读取测试轨迹。

### 2.3 四种校准策略

| 策略 | 含义 |
|---|---|
| IID_TRAIN_MAX | 使用匹配平均丢包率的IID训练轨迹最大连续丢包 |
| GE_RUN_P95 | 使用突发训练轨迹中丢包段长度的95%分位数 |
| GE_TRAIN_MAX | 使用突发训练轨迹观察到的最大连续丢包 |
| GE_MAX_PLUS_2 | 在突发训练最大值上增加2个保护量 |

所有策略均在同一条独立测试轨迹上配对比较。

## 3. 核心结果

### 3.1 忽略突发相关性会严重低估B

| 信道 | IID最大值越界率 | GE训练最大值越界率 | 配对差值 |
|---|---:|---:|---:|
| mild | 1.492% | 0.114% | −1.378个百分点 |
| moderate | 7.708% | 0.208% | −7.500个百分点 |
| severe | 20.880% | 0.396% | −20.484个百分点 |

中等信道的配对差值95%置信区间为[−7.800%, −7.208%]，Holm校正后`p<10⁻¹²`。严重信道差值为−20.484个百分点，说明仅用平均丢包率拟合IID模型无法描述连续丢包尾部。

### 3.2 P95、最大值与保护量的权衡

| 信道 | GE P95越界率 | GE最大值越界率 | 最大值+2越界率 |
|---|---:|---:|---:|
| mild | 0.426% | 0.114% | 0.028% |
| moderate | 2.042% | 0.208% | 0.066% |
| severe | 6.708% | 0.396% | 0.260% |

保护量减少了测试越界，但没有把越界率降为数学意义上的0。

### 3.3 可靠性提升伴随声明预算快速增加

以moderate信道为例：

| 策略 | 平均B | 平均传输预算 | 平均声明WCET | 测试确认率 |
|---|---:|---:|---:|---:|
| IID最大值 | 3.57 | 18.28 | 534.7 ms | 92.292% |
| GE P95 | 6.33 | 29.30 | 837.3 ms | 97.958% |
| GE最大值 | 12.26 | 53.03 | 1493.3 ms | 99.792% |
| GE最大值+2 | 14.26 | 61.03 | 1713.3 ms | 99.934% |

严重信道下，最大值+2策略的平均声明预算达到115.04次传输、WCET达到3193 ms。过度保守的`B`可能使大量请求无法通过截止时间或消息预算准入。

因此，Profile校准本质上是风险、截止时间和无线资源开销之间的联合选择，而不是单独追求最大的`B`。

## 4. 最重要的科学结论

有限历史窗口得到的是统计证据，不是绝对上界。即使使用训练最大值，测试中仍出现：

- moderate：0.208%越界；
- severe：0.396%越界。

即使再增加2个保护量，越界率仍分别为0.066%和0.260%。所以必须区分：

```text
EMPIRICAL_PROBABILISTIC
    来自有限观测、模型或分位数；只能承诺经验风险水平。

LOWER_LAYER_DETERMINISTIC
    来自可执行的调度、保留资源、TSN/DetNet机制或下层服务契约；
    才允许用于严格确定性准入。
```

协议不能把`observedMaxConsecutiveLosses`直接解释成未来绝对的`maxConsecutiveLosses`。

## 5. Profile校准接口草案

本日新增`profile-calibration.schema.json`，记录：

- 校准ID和方向；
- 估计方法；
- 训练窗口包数；
- 观察最大连续丢包；
- 最终选择的`B`及保护量；
- 源模型及参数；
- 原始遥测摘要；
- 目标和实测越界率；
- 有效起止时间；
- 保障类别；
- 是否允许确定性准入；
- 下层确定性契约ID。

Schema强制约束：

- `EMPIRICAL_PROBABILISTIC → eligibleForDeterministicAdmission=false`；
- `LOWER_LAYER_DETERMINISTIC → eligibleForDeterministicAdmission=true`且必须提供下层契约ID。

## 6. 协议接入规则

未来V0.4建议执行：

```text
1. 检查CalibrationEvidence签名、遥测摘要和有效期；
2. 检查当前链路、切片、移动状态是否仍匹配校准上下文；
3. assuranceClass=LOWER_LAYER_DETERMINISTIC：允许进入确定性准入；
4. assuranceClass=EMPIRICAL_PROBABILISTIC：只能进入风险感知服务；
5. Profile过期、漂移或契约撤销：停止新准入，已有协商进入安全完成或恢复流程；
6. 将calibrationDigest纳入PROPOSE签名和timingProfileDigest。
```

## 7. 统计方法

- 分析单位：独立校准种子，而不是单个包或单次协商；
- 策略在同一个种子和测试轨迹内配对；
- 越界率有界且大量接近0，不使用正态分布假设；
- 推断检验：精确配对符号检验；
- 效应量：配对平均越界率差；
- 不确定性：4000次配对Bootstrap 95%区间；
- 多重比较：模型失配和估计器两个比较族分别使用Holm校正。

## 8. 成果文件

- `experiments/day12/run_burst_calibration.py`：GE信道、校准和统计程序；
- `experiments/day12/data/calibration-seed-results.csv`：2400行种子级数据；
- `experiments/day12/data/calibration-summary.csv`：12组精确汇总；
- `experiments/day12/data/paired-contrasts.csv`：配对效应量和检验；
- `experiments/day12/analysis-output/`：严格分析报告、统计附录和图表说明；
- `experiments/day12/analysis-output/figures/`：3张SVG矢量图及PNG预览；
- `experiments/day12/profile-calibration.schema.json`：校准证据接口；
- `experiments/day12/profile-calibration.example.json`：合法样例。

## 9. 复现

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.3\experiments\day12\Test-BurstCalibration.ps1'
```

预期核心输出：

```text
Ran 6 tests
OK
seedLevelRows: 2400
negotiationEvaluations: 600000
censoredStartBursts: 0
guardNeverWorse: true
Calibration profile example passed schema validation.
```

## 10. 当前证据边界与下一步

当前GE参数仍是合成数据，并未拟合真实6G或ns-3轨迹，训练与测试也没有分布漂移。

第13天建议进入“Profile在线有效性与漂移处理”：加入滑动窗口、变点检测、Profile版本更新、旧Profile撤销，以及协商进行中发生模型漂移时的状态转换。最终产出V0.4的`PROFILE_UPDATE`、`PROFILE_REVOKE`接口和安全降级机制。
