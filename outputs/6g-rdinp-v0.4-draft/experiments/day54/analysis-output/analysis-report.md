# Day54 strict analysis — executable retry-timer semantics

## Decision question and unit

比较单位是三种完整定时器语义，不是随机运行。主问题是哪个方案能把B、R和一次成功响应上界S映射为可执行时刻表，同时保持现有公式、V0.4兼容和可形式验证性。

| option | formula | score/30 | new required field | decision |
|---|---|---:|---:|---|
| `ABSOLUTE_RETRY_SCHEDULE` | `B*R+S` | 28 | False | SELECTED |
| `EXPLICIT_DETECTION_PLUS_BACKOFF` | `B*(Tdetect+R)+S` | 23 | True | REJECTED_VERSION_AND_DOUBLE_TIMER_COST |
| `BOUNDED_LOWER_LAYER_NOTIFICATION` | `B*(Lnotify+R)+S` | 14 | True | DEFERRED_CROSS_LAYER_EXTENSION |

## Selected candidate

`ABSOLUTE_RETRY_SCHEDULE`得28/30，领先显式检测+退避5分、领先下层通知14分。其发送时刻为`t0+iR, i=0..B`，最终守卫为`t0+B·R+S`；合法匹配响应在闭区间内优先于同刻重传和守卫。

观察：该方案不需要新必填字段，直接闭合现有`B·R+S`。支持：12/12边界向量精确匹配预言机，候选Schema的3个派生合同均通过Draft 2020-12验证。边界：评分是显式序数决策规则，不是性能数据；候选仍需真实调度器和形式模型验证。

## Boundary evidence

守卫等号、截止少1、响应晚1和响应恰在首次重传时刻四类场景，在B=0/1/2下各3/3通过。等号响应被接受；少1在发送前拒绝；晚1只报告假设越界；响应与重传同刻时不发送额外副本。

## Constructive negative controls

5个反例覆盖：Day53检测后再等待R导致80/160 ms漏项；开区间守卫错误拒绝等号响应；重传优先于同刻响应造成额外副本；无上界下层通知使公式不可计算。这些反例说明选择不是只靠评分，而有可执行错误证人。

## Integration negative result

首次回归因Python环境缺少未声明的`jsonschema`包而失败。修复后使用仓库既有PowerShell `Test-Json`完成Schema验证，并保留Python公式断言。该失败属于测试依赖，不构成对候选语义的证伪。

## Decision

进入Day55实现绝对时刻调度器；暂不修改生产Schema或注册表。若Day55无法用持久socket正确处理迟到响应和同刻竞态，或Day56无法细化到TLA+模型，则撤销候选并按破坏性版本变更重新评估显式Tdetect。
