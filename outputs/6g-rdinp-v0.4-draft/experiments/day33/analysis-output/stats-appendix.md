# Day33证据与数值附录

## 功能门禁

| 证据组 | 单位 | 通过 | 失败 |
|---|---|---:|---:|
| Day33签名收据 | 命名安全/边界测试 | 12/12 | 0 |
| Day32精化义务 | 命名测试 | 8/8 | 0 |
| Day29复制日志 | 单元测试 | 10/10 | 0 |
| Day30 RPC | 进程级测试 | 7/7 | 0 |
| Day30故障矩阵 | 场景执行 | 36/36 | 0 |

## 公开向量精确尺寸

| 项目 | bytes |
|---|---:|
| 未签名收据紧凑JSON | 359 |
| detached-JWS artifact字符串 | 616 |
| 完整签名收据紧凑JSON | 1,339 |
| 两份相同结构收据数组 | 2,681 |

尺寸由`accept-receipt-vector.json`按UTF-8和无空格JSON分隔符计算。两收据数组使用同一公开收据复制，仅用于确定JSON结构开销；它不是一个可接受quorum，因为协议要求不同`replicaId`。

## 推断统计适用性

12项测试是异质的确定性检查，不是随机样本；公开向量尺寸也是固定值。因而不计算均值、标准差、置信区间、p值或效应量。36场景回归的三次重复用于功能复现，不足以建立部署总体故障概率，且其墙钟时间不用于Day33安全结论。

## 攻击覆盖

| 攻击/边界 | 绑定或门禁 | 结果 |
|---|---|---|
| 签发者离线 | 公钥离线验签 | LEARN成功 |
| transactionId篡改 | JWS payload + expected binding | 拒绝 |
| ballot篡改 | JWS payload + 同ballot quorum | 拒绝 |
| certificateDigest篡改 | JWS payload +目标证书绑定 | 拒绝 |
| replicaId/密钥替换 | kid、公钥与固定成员绑定 | 拒绝 |
| replicaSetDigest替换 | JWS payload +当前成员集绑定 | 拒绝 |
| 跨事务重放 | expected transactionId | 拒绝 |
| 重复收据凑数 | distinct replicaId | 拒绝 |
