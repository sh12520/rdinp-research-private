# Day34图表目录

## figure-01-receipt-proof-bytes.svg

- 目的：回答三种绑定的单收据和两收据证明线长差异。
- 数据：固定逻辑向量的精确编码字节数，无误差条。
- 观察：紧凑CBOR消除JSON字段名、十六进制和base64url膨胀。
- 决策：受限链路优先紧凑CBOR，JWS保留兼容用途。
- 边界：一个固定向量，不是长度分布或最大值。

## figure-02-proof-fragments.svg

- 目的：把字节差异转换为256/512/1024/1280-byte应用载荷预算下的分片数。
- 数据：`ceil(twoReceiptProofBytes / fragmentPayloadBytes)`。
- 观察：512-byte预算下紧凑证明为2片，JWS为6片。
- 决策：Profile必须声明线长与最大分片数双门禁。
- 边界：不含具体无线协议头、FEC和重组行为。

## figure-03-processing-time.svg

- 目的：检查线长优化是否产生明显的本机密码处理代价。
- 数据：每种绑定300个配对样本；柱为均值，黑线为P95。
- 观察：主机经验处理时间与字节优势应分开解释。
- 决策：编码可按资源开销选，但确定性准入仍需独立认证WCET。
- 边界：本机Node/OpenSSL结果不是WCET。
