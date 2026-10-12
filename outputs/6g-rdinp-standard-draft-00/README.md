# RDINP/1.0 Standardization Candidate — draft-00

本目录是 6G 资源感知确定性意图协商协议的标准化候选包。它按 Standards-Track 草案组织，但尚未由任何标准组织批准。

## Normative Package

- [draft-rdinp-00.md](./draft-rdinp-00.md)：核心协议草案；
- [rdinp-v1.0.schema.json](./rdinp-v1.0.schema.json)：JSON Schema Draft 2020-12；
- [openapi.yaml](./openapi.yaml)：OpenAPI 3.1.1 HTTP 绑定；
- [REGISTRIES.md](./REGISTRIES.md)：消息、错误、资源、安全与扩展注册表；
- [CONFORMANCE.md](./CONFORMANCE.md)：一致性与互操作测试规范；
- [VALIDATION.md](./VALIDATION.md)：结构校验、覆盖统计和待完成项；
- [examples/propose.json](./examples/propose.json)：结构有效的 PROPOSE 示例；
- [examples/profile.json](./examples/profile.json)：结构有效的 Protocol Profile 示例。

示例中的摘要和签名是结构测试占位值，不是密码学测试向量。

## Versioning

- 文档修订：`draft-rdinp-00`；
- 线协议版本：`RDINP/1.0`；
- OpenAPI 文档版本：`1.0.0-draft.00`；
- 媒体类型候选：`application/rdinp+json;version=1.0`；
- 扩展标识：`urn:rdinp:extension:1.0`。

## Standardization Status

这是可提交标准组织讨论的候选草案，不是正式标准。进入标准流程前仍需：

1. 确定提交组织与工作组；
2. 补全作者、联系人和知识产权声明；
3. 生成正式 RFCXML 或目标组织模板；
4. 完成独立实现、互操作测试和安全评审；
5. 根据评审意见修订 draft-01 及后续版本；
6. 申请媒体类型、Well-Known URI 和协议注册表。
