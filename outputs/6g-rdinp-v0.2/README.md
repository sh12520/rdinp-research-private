# 6G-RDINP V0.2 协议包

该目录包含面向 6G 场景的双边资源感知确定性意图协商协议草案。

## 文件

- [SPEC.md](./SPEC.md)：RFC 风格协议规范；
- [openapi.yaml](./openapi.yaml)：OpenAPI 3.1.1 HTTP+JSON 接口定义；
- [6g-rdinp-v0.2.schema.json](./6g-rdinp-v0.2.schema.json)：JSON Schema Draft 2020-12 消息与接口对象；
- [examples/propose.json](./examples/propose.json)：初始 PROPOSE 示例；
- [examples/profile.json](./examples/profile.json)：静态协议 Profile 示例。

示例中的摘要与签名值是满足结构约束的占位数据，仅用于 Schema 和接口联调；密码验签测试应使用独立发布的正式 JCS/JWS 测试向量。

## 本版范围

- 两个智能体：Initiator 与 Responder；
- 有界时延、有界连续丢包、有界处理时间和有界时钟偏差；
- 动态资源下界、暂态预留、租约和 fencing token；
- 有界轮次、消息、物理发送和 deadline；
- JCS+JWS 对象签名、幂等、抗重放和状态恢复；
- A2A、ACP、ADP 兼容映射；
- 不包含动态发现和多资源权威方原子提交。

## 成功与失败判据

- 成功：有效的双签名 `CommitCertificate`；
- 失败：资源方签发的唯一 `TerminalDecision`；
- HTTP 2xx、A2A Task COMPLETED、ACP Run completed 或 ADP accepted 均不能单独作为成功证据。
