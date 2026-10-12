# Day35研究问题：证明资源合同的有限边界网格

## SMART问题

对3种事务ID字节长度、3种`kid`字节长度、3种副本ID字节长度、3种法定人数、4种应用分片载荷、3种连续丢片上界和3种收据编码组成的2,916个有限Profile，验证最终编码线长、字段长度、法定人数规模与分片数的闭区间准入规则；对每个Profile分别执行等号接受和加1单位拒绝，不允许任何先写状态后报错的路径。

## 有限域

```text
transactionIdUtf8Bytes = {8, 32, 64}
kidUtf8Bytes           = {16, 64, 128}
replicaIdUtf8Bytes     = {2, 16, 32}
quorumReceipts         = {2, 3, 5}
fragmentPayloadBytes   = {256, 512, 1024, 1280}
B_frag                 = {0, 1, 2}
encoding               = {JSON-JWS, JSON-COSE, CBOR-COSE}
```

笛卡尔积大小为`3×3×3×3×4×3×3 = 2,916`。字符串长度按UTF-8字节而非字符计数。

## 主要oracle

- `actual == maximum`必须接受；
- `actual == maximum + 1`必须返回`SECURITY_PROOF_TOO_LARGE`；
- `F = ceil(proofWireBytes / fragmentPayloadBytes)`；
- `F == maxFragmentsPerProof`接受，`F == maxFragmentsPerProof + 1`拒绝；
- `T_proof = F × (B_frag + 1)`；
- 所有实际签名必须验签成功；
- 更大法定人数不得产生更小证明。

## 候选固定合同

同时评估Day34候选合同：单收据1,024 bytes、证明2,048 bytes、最多4片、字段上限64/128/32 bytes、最多5份收据。它不是普适默认值；本轮目的是找出在有限域中哪些组合可准入、哪些必须拒绝。

## 声明边界

本轮是声明有限域的完整枚举，不对域外长度、任意成员规模或任意编码作归纳证明。字节和分片是确定值，不做显著性检验；真实无线协议头、FEC、重组、能耗和WCET仍未覆盖。
