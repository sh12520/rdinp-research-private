# Figure catalog

## Figure 1 — message types by category

- 文件：`figures/figure-01-message-types-by-category.svg`
- 目的：显示36个规范消息类型在六个协议层面的分布。
- 数据：注册表完整枚举，无误差条。
- 观察：证明传输与资源/决定层占主要接口面，Profile控制和意图入口保持较小。
- 限制：条目数不代表实现复杂度或运行频率。

## Figure 2 — schema disposition

- 文件：`figures/figure-02-schema-disposition.svg`
- 目的：区分生产OpenAPI绑定和五类明确非HTTP处置。
- 数据：35个根JSON Schema的互斥处置，无误差条。
- 观察：30个Schema直接绑定；5个均有可审计理由，未分类为0。
- 限制：绑定存在不等于跨语言实现已经互操作。

## Figure 3 — pre-freeze remediation

- 文件：`figures/figure-03-prefreeze-remediation.svg`
- 目的：保留首次失败审计的负结果，避免只报告最终全绿状态。
- 数据：四类问题的实例数，合计11；修复后各为0。
- 观察：版本漂移占8/11，其余三类各1。
- 限制：问题实例数是静态审计发现量，不是缺陷率估计。
