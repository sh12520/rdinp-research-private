# Formal-analysis appendix

| case | class | generated / distinct states | depth / trace | oracle |
|---|---|---:|---:|---:|
| bounded-last-success | POSITIVE_MODEL | 78 / 66 | 13 / 0 | PASS |
| B-plus-one-breach | POSITIVE_MODEL | 49 / 37 | 13 / 0 | PASS |
| closed-guard-boundary | POSITIVE_MODEL | 11 / 11 | 7 / 0 | PASS |
| overlapping-release-windows | POSITIVE_MODEL | 1054 / 536 | 15 / 0 | PASS |
| omit-local-dispatch-bound | NEGATIVE_CONTROL | 39 / 33 | 6 / 6 | PASS |
| duplicate-late-response | NEGATIVE_CONTROL | 7 / 7 | 7 / 7 | PASS |
| open-final-guard | NEGATIVE_CONTROL | 12 / 12 | 7 / 7 | PASS |

- 形式工具：TLC 2.17 / tla2tools 1.7.2，单worker，完整有限状态搜索。
- 正向总计：1,192生成状态、650不同状态；每个正向日志包含`No error has been found`。
- 负向总计：首个反例前58生成状态、52不同状态；反例轨迹长度6/7/7。
- 公式枚举：216个参数组合、432个等号/少1边界，432/432通过。
- 推断统计：不适用；配置和向量是预定义有限集合，不是随机样本。
- 限制：未证明任意B或任意整数范围，也未认证操作系统WCET、内核网络或无线调度。
