# Figure catalog

## Figure 1 — interoperability families

- 文件：`figures/figure-01-interoperability-families.svg`
- 目的：同时显示四个异质检查家族的覆盖量和正确量。
- 数据：432个时延配对、18个签名决定、6个资源操作和8条错误路由；无误差条。
- 观察：每个家族的填充柱均达到总量，而不是由大量时延样本掩盖小家族失败。
- 含义：第二客户端已覆盖最小核心路径，但各家族必须分别保持门禁。

## Figure 2 — deadline boundaries

- 文件：`figures/figure-02-deadline-boundaries.svg`
- 目的：验证独立语言实现是否保留闭区间与少1毫秒拒绝。
- 数据：每种边界144个Profile；柱为符合预期决定的数量，无误差条。
- 观察：等号和多1毫秒均144次准入，少1毫秒144次拒绝。
- 含义：关键确定性谓词不是Python实现偶然行为，已经跨实现复现。

## Figure 3 — signature negative controls

- 文件：`figures/figure-03-signature-negative-controls.svg`
- 目的：确认跨实现成功不是验签器无条件接受造成的。
- 数据：6个scope下各1个合法、载荷篡改和错误scope向量；无误差条。
- 观察：合法6/6接受，两类攻击各6/6拒绝。
- 含义：客户端与服务端对规范化和scope绑定达成一致，且负向门禁有效。
