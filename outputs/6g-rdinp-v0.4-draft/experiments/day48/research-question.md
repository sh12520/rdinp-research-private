# Day48 research question — mechanism necessity by counterexample

## Research question

第46–47天已证明正确时延公式可由事件轨迹细化。本轮进一步问：删除三路径最大值、第二次证明重放、终态ACK、时钟裕量或闭区间等号语义后，是否存在具体Profile使错误实现违反确定性截止；若错误地为数据丢失和ACK丢失分别提供B次预算，是否也会越过已认证截止？

## Hypotheses

- H1：用正常路径代替三路径最大值会对资源崩溃恢复欠预算。
- H2：省略资源恢复的第二次完整证明会至少欠一个`Tproof`。
- H3：省略终态ACK会至少欠一个H，持久化不等于对端已知终态。
- H4：当`epsilon>0`时，删除时钟裕量必然产生正欠预算；`epsilon=0`时该消融不激活。
- H5：开区间`terminal<deadline`会错误拒绝合法等号完成，但不是正毫秒欠预算。
- H6：当`B>0`时，数据和ACK分别使用B会把总失败窗口扩大到2B并突破Profile；`B=0`时不激活。

## Method and minimality

对144个Profile、4类模式转换和6个消融进行3456个配对检查。正确模型与错误模型共享同一Profile和相同最坏事件路径。每个消融的最小证人按`failureMarginMs`、`correctActualMs`、`profileId`、`sourceProfileId`字典序选择；开区间反例的毫秒差为0，其失败来自结果谓词不同。

## Decision rule

每个消融至少必须存在一个构造性反例；无条件消融应在576个组合全部触发，条件消融只在`epsilon>0`或`B>0`的子域触发。反例必须指出错误截止、实际所需时间、差值、受损不变量和一条正确事件轨迹。

## Claim boundary

反例证明这些组件在当前故障模型和组合公式中不能直接删除，不等于证明所有可能协议都必须采用相同消息数。若改变恢复语义、证明缓存位置或底层同步模型，需要重新定义Profile并重新证明。
