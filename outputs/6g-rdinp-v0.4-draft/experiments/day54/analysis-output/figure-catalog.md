# Figure catalog

## Figure 1 — option scores

- 文件：`figures/figure-01-option-scores.svg`
- 目的：让方案选择依据可检查，而不是隐藏在叙述中。
- 数据：三方案、六个等权序数维度，总分上限30；无误差条。
- 观察：绝对时刻表28分，显式检测23分，下层通知14分。
- 含义：优先进入无新字段的实现验证；评分不能替代Day55–56证据。

## Figure 2 — boundary vectors

- 文件：`figures/figure-02-boundary-vectors.svg`
- 目的：核对闭区间、少1、晚1和响应/重传同刻规则。
- 数据：四类场景×三个B值，共12个有限向量；无误差条。
- 观察：每类3/3精确符合预言机。
- 含义：候选具备进入实现层的离散边界闭包。

## Figure 3 — unbudgeted wait

- 文件：`figures/figure-03-unbudgeted-wait.svg`
- 目的：量化Day53“80 ms检测后再sleep R”相对`B·R`的构造性漏项。
- 数据：B=1/2两个最小证人；灰底160 ms仅为共同显示尺度，不是上界。
- 观察：漏项随B线性增长为80/160 ms。
- 含义：Day55必须改成绝对时刻调度，不能只调大总截止。
