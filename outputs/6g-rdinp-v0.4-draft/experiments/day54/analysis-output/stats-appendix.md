# Decision-analysis appendix

| option | formula | score/30 | new required field | decision |
|---|---|---:|---:|---|
| `ABSOLUTE_RETRY_SCHEDULE` | `B*R+S` | 28 | False | SELECTED |
| `EXPLICIT_DETECTION_PLUS_BACKOFF` | `B*(Tdetect+R)+S` | 23 | True | REJECTED_VERSION_AND_DOUBLE_TIMER_COST |
| `BOUNDED_LOWER_LAYER_NOTIFICATION` | `B*(Lnotify+R)+S` | 14 | True | DEFERRED_CROSS_LAYER_EXTENSION |

- 样本/种子：不适用。三种方案是完整候选集合，12个向量是预先定义的有限边界集合。
- 评分：六个工程维度等权1–5分，总分仅用于透明排序；不计算均值区间、p值或效应量。
- 边界结果：12/12通过是有限域模型检查，不是从样本向总体推断。
- 负向控制：5个构造性反例；其中Day53漏项为B=1时80 ms、B=2时160 ms。
- 多重比较：不适用；没有统计假设检验。
- 主要限制：尚未运行真实绝对时刻调度器、操作系统调度误差和形式化并发竞态。
