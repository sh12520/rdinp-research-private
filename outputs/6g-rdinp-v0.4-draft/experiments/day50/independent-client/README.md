# Independent Node.js client

这是不导入Python参考实现的第二客户端。`rdinp_client.mjs`独立实现：

- RFC 8785所需的I-JSON值规范化路径；
- 复制决定—多资源确定性时延公式与准入；
- Ed25519 detached JWS客户端签名；
- 冻结注册表驱动的端点和错误路由消费。

`rdinp_client.d.ts`给出客户端接口类型。研究驱动程序先从冻结注册表确认`admitReplicatedResourceTiming`与`reserveAtomicResourceBundle`的HTTP绑定，再生成请求。Python只在服务侧Oracle脚本中使用；既有`security/rdinp_crypto.js`只在独立验签进程中使用，客户端库本身不导入二者。

本客户端是互操作研究实现，不是通用SDK。其JCS路径覆盖本研究I-JSON向量，但尚未跑RFC 8785完整官方数值测试集。
