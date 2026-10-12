# Day49 strict analysis — first-stage protocol interface freeze

## Audit question and unit

第一阶段的Schema、OpenAPI与CDDL是否形成可枚举、单一来源、引用闭合且版本一致的接口基线？分析单位是一个静态协议声明：消息类型、操作、根Schema、错误码、状态值绑定或签名scope。该审计不是网络实验，不能把声明条目当成随机样本。

## Integrity and result

冻结清单包含36个消息类型、23个端点、35个根JSON Schema、50个错误码、112条状态值绑定、6个签名scope、12份OpenAPI文档和1份CDDL绑定。九个预注册门禁全部通过；断裂引用、重复operationId、消息类型冲突和未分类Schema均为0。

审计首次运行发现4类、共11个问题实例；修复后残留为0：

| Issue class | before | after | enforced gate |
|---|---:|---:|---|
| `DUPLICATE_MESSAGE_SCHEMA` | 1 | 0 | `messageTypeDefinitionsUnique` |
| `WRONG_RESPONSE_SCHEMA` | 1 | 0 | `timingAdmissionHasDedicatedSchema` |
| `OPENAPI_VERSION_DRIFT` | 8 | 0 | `versionsConsistent` |
| `UNREGISTERED_ERROR_CODE` | 1 | 0 | `allMappedErrorsRegistered` |

## Interpretation

30/35个根Schema被生产OpenAPI直接引用，其余5个均有显式处置，因而“未绑定”不再等于“遗漏”。`ACCEPT_RECEIPT`只保留一个规范定义；时延准入端点返回专用`REPLICATED_RESOURCE_TIMING_ADMISSION`，不再误用执行结果；所有OpenAPI统一为`0.4-draft`；结果语义到错误码的8条映射均落入中央50码枚举。

## Statistical scope

这是完整有限清单的静态闭包检查，不做总体抽样推断，所以不报告p值、置信区间或效应量。计数只描述当前冻结版本；112表示“字段—值—来源”绑定数，不等于112个互异状态名。

## Decision and limits

第一阶段接口可冻结为V0.4-draft研究基线。动态智能体发现、拜占庭容错、成员重配置和无界网络分区明确不在本阶段声明范围；冻结通过也不替代跨实现互操作、真实无线链路或密码学实现验证。后续兼容扩展必须保持已有messageType、operationId、错误码和签名scope语义，破坏性变更必须提升协议版本。
