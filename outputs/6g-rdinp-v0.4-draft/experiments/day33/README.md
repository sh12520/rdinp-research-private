# Day33：签名ACCEPT收据

本阶段将Day32的在线accepted状态回查替换为可离线验证的真实ES256收据。每个副本在持久ACCEPT时签发`ACCEPT_RECEIPT`；LEARN必须携带至少两个不同固定成员、同事务、同ballot、同证书摘要和同成员集摘要的有效收据。

密码配置复用Day25：RFC 8785 JCS、detached JWS Compact、ES256，并使用独立scope `RDINP-REPLICA-ACCEPT-V0.4-DRAFT`。相同ACCEPT重传返回同一份已持久收据。

运行：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day33\Test-AcceptReceiptStudy.ps1'
```

12项测试覆盖公开向量、RPC真实签名、幂等重传、签发者离线学习、字段篡改、身份/密钥替换、成员集替换、跨事务重放、重复收据凑数和学习者重启。

当前密钥由测试harness生成并通过本地文件建立信任，不代表生产PKI。私钥泄露、拜占庭副本、证书撤销和成员重配置留待后续研究。
