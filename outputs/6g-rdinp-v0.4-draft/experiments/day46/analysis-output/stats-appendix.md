# Statistical appendix

本研究是完全枚举的功能矩阵，不是从部署总体抽取的随机样本。因此不报告p值、效应量、置信区间或多重比较校正。

- 样例：5760；通过：5760。
- Profile：144；模式转换：4；场景：10；每场景：576。
- 认证截止上界：min=168 ms，max=1170 ms。
- 关键边界门禁：{'equality accepted': 576, 'minus-one pre-rejected': 576, 'no-quorum pre-rejected': 576, 'B+1 no false completion': 576, 'fragment mismatch rejected': 576}。
- 精确复现依据：`grid-definition.json`中的参数域和公式，`timing-grid.csv`中的逐例预言机。

这些数字支持有限域内的实现一致性，不应被表述为“现场成功率100%”。
