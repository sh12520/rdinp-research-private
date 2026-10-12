# 第33天研究问题锁定

## 主问题

在不依赖ACCEPT副本继续在线的条件下，两个不同固定副本签发的ES256收据能否让学习者离线验证法定人数，并确定性拒绝跨事务、跨ballot、跨成员集、身份/密钥替换和重复收据攻击？

## 消息与攻击模型

`ACCEPT_RECEIPT`必须签名绑定：

```text
transactionId + ballot + certificateDigest + replicaId
+ replicaSetDigest + acceptedAt + signature scope
```

攻击者可以读取和重放合法收据、修改任意JSON字段、交换两个副本的签名、复制同一收据凑数，或在签发副本离线后提交LEARN。攻击者不能获得诚实副本私钥；拜占庭副本和私钥泄露不在本轮范围内。

## 判定门槛

- 12项Day33安全/边界测试全部通过；
- 合法两收据在签发副本离线时仍可完成LEARN；
- 9类篡改、替换、重放或计数绕过全部失败关闭且无learned副作用；
- 收据与LEARN证明重启后保持不变；
- Day29、Day30、Day32和接口一致性回归不退化。
