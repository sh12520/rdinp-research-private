# Figure catalog

## Figure 1 — counterexample coverage

- 文件：`figures/figure-01-counterexample-coverage.svg`
- 目的：区分无条件错误与只有参数为正时才激活的错误。
- 数据：每个消融144个唯一Profile；柱为出现反例的Profile比例，无误差条。
- 观察：四项为100%，时钟为50%，拆分丢包为66.7%。
- 含义：零误差和零丢包是必要控制组，不能被计成消融成功。

## Figure 2 — maximum underbudget

- 文件：`figures/figure-02-maximum-underbudget.svg`
- 目的：显示错误机制在当前域内最严重可少算多少毫秒。
- 数据：受影响Profile的最大`correctActualMs-flawedDeadlineMs`；开区间为0。
- 观察：证明重放、正常路径准入和双B预算可形成显著正缺口。
- 含义：这些项不仅改变形式，也实质改变准入可行性。

## Figure 3 — minimal constructive witness

- 文件：`figures/figure-03-minimal-counterexample.svg`
- 目的：展示证明每项必要性所需的最小失败幅度。
- 数据：按预注册字典序选出的单个证人；无误差条。
- 观察：ACK只需6 ms正差即可反驳删除；开区间无需正毫秒差。
- 含义：规范测试应保留小差值和等号向量，避免只测极端大故障。
