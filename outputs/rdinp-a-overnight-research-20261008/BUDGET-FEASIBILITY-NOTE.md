# G1/G5 联合预算可行域 — 既有计划的纸面推导

不运行原算术器/协议/测试/仿真，不设置新参数。输入唯一原计划：
outputs/6g-rdinp-v0.5-reliability-candidate/examples/b2-four-phase-shared-clock-candidate.json
SHA c233570ab567d957255e8d4df0445393853386fa4def836f17940ed146db81eb。

## 现有数值与严格余量

每阶段Bq=Br=2、A=9、R=50ms、C=70ms，H=8×50+70=470ms，phase cutoff=480ms，transition=10/10/10/0ms。

拒绝界H0+10+H1=950ms，对1000余50ms；完整四阶段ΣH+30=1910ms，对2000余90ms。全部是条件算术，示例没有证明C包含新latch/队列/签名/持久化，也没有给真实V/J。

把尚未包含的成本记为非负a_i（各phase完整send-to-latch增量）、d_i（前三次transition增量，含COMMIT发前durable marker）、V_R/V_C（发布成本），则至少同时满足：

~~~text
每个 a_i < 10ms
950 + a0 + a1 + d0 + V_R < 1000ms
1910 + a0+a1+a2+a3 + d0+d1+d2 + V_C < 2000ms
~~~

若C70已经包含某成本，不再重复加入a；如果Δ10已覆盖marker，不重复记d。哪项已含必须逐组件来源表核对，不能为了满足式子就宣布“已含”。

失败发布还需J_f/V_f/采样margin预留。若在成功分支末段共用总截止，充分的保守约束是Σa+Σd+V_C+J_f+V_f+margin < 90ms，并把失败触发设置在总截止前；拒绝分支同理用50ms。各phase的effective cutoff若因此缩短，还需重新检查H_i，不仅检查总和。旧trace没有这些事件，不能从其completedAt回填。

即时退役RTO50另要求完整latch延迟严格<50；C70与此不相容。不能通过9增加到更多attempt修复这项矛盾。本轮推荐非退役，但Owner仍可选更长窗口并重算。

## lease guard不能靠总余量代替

现有L=2100ms、cleanup G=50ms。L比client总截止2000大100，**不能直接跨主机相减**：clock origin、rate、anchor、boot各不同。即使同域，client deadline也不是server durable时点。

在额外的单位速率/零误差纸面模型下，前两阶段+转换最迟COMMIT_INITIAL计划开始为960ms，第9个计划发送为1360ms。若完整70ms预算确实覆盖请求到check、声明tail及所有剩余处理，那么最迟durable可由1430ms控制；lease2100存在670ms算术余量。这仅说明存在可行的预算分解，不认证这个分解，更不能把当前C70当已覆盖新增T_tail。

一般情况用PROOF-OBLIGATIONS R4：L_server > B_check + T_tail + epsilon；B_check由客户端prefix/发送抖动通过有资格rate换算，再加请求/服务器到check成本。guard自己安全但L<=T_tail的profile没有正常提交活性。只有C合计、没有分项或等价非循环来源时，此义务仍OPEN。

cleanup只要求未提交预约的J+X<=50ms；不能消费它去补commit尾段，也不能释放CONFIRMED来制造“按时清理”。

## 对冻结的最小要求

1. Owner先选择事件/attempt/lease语义，而非拍板一组沿用数字。
2. 新合同提供可复算分解和safe整数/ceil/单位检查；无法满足时拒绝profile准入。
3. A落实检查、失效行为及有限边界证据；示例保持未资格。
4. B以后给指定域来源。找不到硬界只能报告观测/统计，不为保留原示例缩小真实成本。

本笔记解释“参数不能从假设擅自冻结”的具体依赖；不是新运行记录、资格证书或论文性能结果。
