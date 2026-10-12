# N 方候选：计划与权威 journal 的时间绑定

日期：2026-09-28。状态：`DESIGN_OPTION / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

此前 `GroupCorrelatedService` 校验持久 group 的计划 SHA-256 和成员集合，却未核对 journal 中的绝对 `prepare_cutoff_ms`、`lease_deadline_ms`。原本地贯通 fixture 的计划写 `resourceLeaseMs=600`，而 journal 以 `created_ms=0, lease_deadline_ms=1000` 建组；该组合可以在计划租约之后继续提交资源，即使每条消息都带正确计划摘要。聚焦负例在修正前复现入口未拒绝此不一致。

当前隔离候选明确采用 journal 的 `created_ms` 作为同一协调者单调时间坐标的计划起点，要求：

```text
prepare_cutoff_ms = created_ms + plan.prepareCutoffMs
lease_deadline_ms = created_ms + plan.resourceLeaseMs
```

`GroupCorrelatedService` 在登记任何出站请求前读取持久 group 时间字段，检查两项派生值处于 JCS 安全整数范围并与 journal 完全相等；长租约和迟 cutoff 均失败关闭，非零起点的正确值通过。测试 fixture 现按计划使用 600 ms 租约；新增负例与完整候选本地套件 **103/103** 通过。`group_binding()` 只增加读取字段，不改变持久行、消息类型或生产 Schema。

这仅是当前入口包装层的本地一致性门禁：底层 journal API 仍可被其它调用路径直接使用；`created_ms` 由调用方提供，不是经资格验证的端点单调时钟；计划来源、存储持久性、签名、实际资源控制器、租约结束后的回收调度和跨主机时限仍未证明。若研究负责人选择多方协议范围，需要把此起点和绝对时钟域写入正式版本化接口并验证所有入口，而不能将本地测试视为发布资格。
