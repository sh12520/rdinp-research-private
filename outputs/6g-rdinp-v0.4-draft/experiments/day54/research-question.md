# Day54 verification question — executable retry timer semantics

## Question

现有`retryIntervalMs=R`如何定义为真实客户端可执行的定时器，使`B·R+S`既覆盖最多B次连续失败和一次成功响应界S，又不引入未预算等待、额外尝试或同刻偏一？

## Candidate options

1. `ABSOLUTE_RETRY_SCHEDULE`：发送时刻固定为`t0+iR`，`i=0..B`，最终守卫`t0+B·R+S`。
2. `EXPLICIT_DETECTION_PLUS_BACKOFF`：新增检测上界Tdetect，每次失败成本`Tdetect+R`。
3. `BOUNDED_LOWER_LAYER_NOTIFICATION`：下层在L内通知失败，每次失败成本`L+R`。

## Decision criteria

公式闭合、语义清晰、V0.4兼容性、实现可行性、跨层依赖、形式验证复杂度各按1–5分评分。评分是显式工程决策规则，不是统计测量。

## Boundary oracle

候选方案必须覆盖B=0/1/2下的守卫等号、截止少1、响应晚1和响应恰在重传时刻共12个向量。同刻优先级为：合法响应先于重传，合法响应先于终止守卫。

## Scope

本轮冻结候选语义和研究Schema，不直接修改Day49冻结的生产Schema；Day55实现与Day56形式验证通过后再提出生产基线变更。
