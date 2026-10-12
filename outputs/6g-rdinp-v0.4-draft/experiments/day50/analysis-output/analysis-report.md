# Day50 strict analysis — independent-client cross-runtime interoperability

## Comparison question and unit

不导入Python参考模型的Node.js客户端，能否从冻结注册表构造请求，并与服务侧实现形成完全一致的时延、签名、资源和错误语义？主单位是一次预注册的配对检查；四个检查家族语义不同，不把464项合并成随机重复样本。

## Integrity and result

| Family | expected/total | unit |
|---|---:|---|
| timing responses | 432/432 | one paired response/decision/operation/route |
| signature decisions | 18/18 | one paired response/decision/operation/route |
| resource operations | 6/6 | one paired response/decision/operation/route |
| error routes | 8/8 | one paired response/decision/operation/route |

全部464/464项满足预言机。432个时延响应不仅决定相同，Profile摘要和全部响应字段也逐项相同。截止等号与多1毫秒各144/144准入，少1毫秒144/144在PREPARE前拒绝。

## Security and state semantics

6个冻结签名scope的合法detached JWS均被既有验签器接受；6个载荷篡改和6个错误scope均被拒绝。资源流程中，完全重放返回同一Reservation且不重复预留；幂等键冲突和资源不可行均无状态副作用；在`reservationUntil`等号提交成功，提交重放不重复计账。

## Statistical scope

这是预设有限域的确定性互操作检查，不做随机总体推断，因而不报告p值、置信区间或效应量。464是不同契约检查的总数，不代表464个独立样本；100%通过不等价于现场故障概率为0。

## Decision and limits

冻结接口足以支持一个独立客户端实现当前核心路径，可以进入第二实现HTTP化与受控网络实验。当前客户端仍在同一主机运行，签名服务侧复用既有Node/OpenSSL提供者，资源服务侧使用Python/SQLite；未覆盖完整RFC 8785官方数值语料、真实HTTP序列化差异、证书路径、并发多客户端或无线链路。
