# Day51 verification question — HTTP fault-boundary interoperability

## Question

第二客户端与参考服务跨越真实HTTP/TCP进程边界后，在重复、并发乱序、状态持久化后响应丢失和请求体半包断连下，是否仍保持确定性决定、幂等恢复和资源零重复/零部分副作用？

## Fixed scenarios

8类场景各顺序重复20次：截止等号、截止少1毫秒、时延请求重复、并发乱序、Bundle基线、Bundle重复、持久化后丢响应并重试、半包断连后合法重试。

## Decision rule

160个场景试验必须全部满足语义预言机；乱序场景必须实际观察到后发请求先完成；响应丢失必须由同幂等键恢复为唯一Reservation；半包断连必须在完整JSON解析和业务处理前终止且数据库无变化。

## Timing boundary

localhost墙钟仅用于实现诊断。它包含运行时、线程、TCP和SQLite开销，不是无线时延样本，不能替代签名Profile中的WCET或确定性上界。

## Scope boundary

`/__test/*`和`X-RDINP-Test-*`只属于回环地址研究夹具，不得进入生产OpenAPI。当前试验不验证TLS、证书链、密钥撤销、真实无线链路或动态智能体发现。
