# Statistical appendix

本研究是固定有限测试域的确定性配对验证，不存在随机抽样、种子或受试者。故不适用均值±标准差、置信区间、显著性检验、效应量和多重比较校正。

| Family | expected/total | unit |
|---|---:|---|
| timing responses | 432/432 | one paired response/decision/operation/route |
| signature decisions | 18/18 | one paired response/decision/operation/route |
| resource operations | 6/6 | one paired response/decision/operation/route |
| error routes | 8/8 | one paired response/decision/operation/route |

- 时延单位：一个Profile—截止边界配对，144×3=432。
- 签名单位：一个scope—攻击类型配对，6×3=18。
- 资源单位：一个顺序事务操作，共6步；这些步骤有因果依赖，不是独立重复。
- 错误单位：一条冻结结果—错误映射，共8条。
- 负向控制：载荷篡改6/6拒绝、scope错误6/6拒绝、截止少1毫秒144/144拒绝、两类资源失败均无副作用。
- “全部通过”仅覆盖公开的固定测试域，不提供未见实现或现场网络的概率保证。
