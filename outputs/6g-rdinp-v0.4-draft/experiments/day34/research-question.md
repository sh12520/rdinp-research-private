# Day34研究问题：离线ACCEPT证明的资源开销与紧凑绑定

## SMART问题

在固定三副本、2-of-3法定人数、ES256和相同逻辑安全绑定条件下，比较JSON + detached JWS、JSON + detached COSE_Sign1、紧凑CBOR + detached COSE_Sign1三种`ACCEPT_RECEIPT`编码的单收据字节数、两收据证明字节数、256/512/1024/1280-byte分片数和本机签发—验签处理分布；判断候选1,024-byte单收据门禁与2,048-byte证明门禁能否失败关闭。

## 固定不变量

所有方法必须认证同一组逻辑字段：`protocol`、`version`、`messageType`、`transactionId`、`ballot`、`certificateDigest`、`replicaId`、`replicaSetDigest`和`acceptedAt`；受保护头必须绑定ES256、JCS、`kid`、nonce和唯一scope。紧凑CBOR只能使用固定常量、二进制摘要和时间编码消除表示冗余，不得删除认证语义。

## 主要指标与证据单位

- 主要资源指标：单收据wire bytes、两个不同签名者证明wire bytes；越小越好。
- 分片指标：`ceil(wireBytes / fragmentPayloadBytes)`；越少越好。
- 有界连续丢片`B`下的保守发送上界：`fragments × (B + 1)`。
- 处理指标：签名+编码、解码+验签及二者之和；每种方法300个时间配对样本，每样本10次内部操作均值。
- 正确性门禁：全部验签和语义round-trip成功，紧凑字节篡改被拒绝。

## 预注册决策规则

1. 任一方法删除安全绑定或出现验签失败，立即淘汰，不以更小线长补偿。
2. `wireBytes <= negotiatedMaximum`为闭区间准入；大1 byte必须拒绝。
3. 若紧凑方法通过1,024/2,048-byte候选门禁且JWS基线失败，则保留JWS作为互联网兼容绑定，推荐COSE/CBOR作为受限链路绑定。
4. 本机P95/P99只作实现诊断，不提升为Profile中的WCET。

## 范围边界

本轮不测真实无线链路、协议头、链路层FEC、分片重组超时、硬件安全模块、密钥撤销、拜占庭副本或动态成员。分片预算是应用载荷模型，不冒充任何具体6G空口MTU。
