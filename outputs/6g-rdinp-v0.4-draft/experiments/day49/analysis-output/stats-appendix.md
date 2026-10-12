# Statistical appendix

本研究是确定性静态枚举，不存在随机抽样或重复试验。冻结总体为36个消息类型、23个端点、35个根Schema、50个错误码、112条状态值绑定和6个签名scope；九个门禁全部通过。

| Issue class | before | after | enforced gate |
|---|---:|---:|---|
| `DUPLICATE_MESSAGE_SCHEMA` | 1 | 0 | `messageTypeDefinitionsUnique` |
| `WRONG_RESPONSE_SCHEMA` | 1 | 0 | `timingAdmissionHasDedicatedSchema` |
| `OPENAPI_VERSION_DRIFT` | 8 | 0 | `versionsConsistent` |
| `UNREGISTERED_ERROR_CODE` | 1 | 0 | `allMappedErrorsRegistered` |

- 首次审计：11个问题实例，来自4个问题类。
- 修复后：0个已知问题实例；四类结构诊断均为空。
- Schema处置：30个`OPENAPI_BOUND`，5个显式非OpenAPI处置。
- 不报告p值、置信区间、抽样效应量或多重比较校正，因为冻结清单就是当前研究对象的完整有限总体。
- “0个已知问题”受生成器检查范围约束，不能解释为所有实现错误概率为0。
