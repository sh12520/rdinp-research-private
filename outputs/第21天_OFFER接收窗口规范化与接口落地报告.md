# 第21天：OFFER接收窗口规范化与接口落地报告

日期：2026-09-09  
阶段：V0.4草案——把实验结论转化为可执行协议契约

## 1. 今日结论

第20天回答了“不同突发信道下需要多大经验松弛量”；第21天回答“确定性实现怎样从当前固定Profile计算并验证这个窗口”。最终没有把实验中的`65 ms`硬编码进协议，而是把V0.3已经隐含采用的方向性公式提升为V0.4显式契约：

```text
H_X = B_X × R_X + D_X + P_X + 2ε

reservationUntil >= commitBy + H_IR
reservationUntil <= deadline - H_RI
```

默认示例Profile得到：

- `H_IR = 2×25+20+10+2×1 = 82 ms`；
- `H_RI = 2×30+25+12+2×1 = 99 ms`。

因此，协议常量不是65 ms、82 ms或99 ms；协议规定的是推导规则，具体值由协商固定的Profile决定。

## 2. 解决的规范缺口

原V0.4 Profile只描述丢包、重传和链路时延，缺少接收处理时间与时钟偏差，无法复现完整确定性上界；OFFER也未携带窗口来源，接收方只能信任发送方给出的截止时间。

本次补齐：

1. Profile新增`maxReceiverProcessingTimeMsIR`、`maxReceiverProcessingTimeMsRI`和`maxClockSkewMs`；
2. OFFER新增签名覆盖的`remainingPathBound`，包含公式标识、方向、五个输入和计算结果；
3. 接收方依据固定Profile独立重算，字段或结果不一致时返回`WINDOW_DERIVATION_MISMATCH`；
4. 接收窗口不足或没有给终局响应留下`H_RI`时返回`RESERVATION_WINDOW_INVALID`；
5. `OFFER.expiresAt=commitBy`且`reservation.validUntil=reservationUntil`，消除重复时间字段歧义；
6. 数据库持久化`remaining_path_bound_ms`，重启和撤销竞态继续使用原窗口，而不随新Profile重算。

## 3. 交付物

| 类别 | 文件 | 作用 |
|---|---|---|
| 规范 | `6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md` | P9方向性上界与四个时间不变量 |
| Profile Schema | `6g-rdinp-v0.4-draft/profile-control.schema.json` | 补充处理时间和时钟偏差 |
| OFFER Schema | `6g-rdinp-v0.4-draft/negotiation-offer.schema.json` | 定义可签名的推导证据 |
| 回执 Schema | `6g-rdinp-v0.4-draft/negotiation-offer-receipt.schema.json` | 返回已接受窗口和上界 |
| 接口 | `6g-rdinp-v0.4-draft/openapi.yaml` | 新增OFFER接收端点及400/409/410语义 |
| 可执行语义 | `6g-rdinp-v0.4-draft/reference/offer_window.py` | 构造、重算和验证OFFER |
| 持久模型 | `6g-rdinp-v0.4-draft/reference/profile_lifecycle.py` | 准入推导并保存窗口上界 |
| 状态矩阵 | `6g-rdinp-v0.4-draft/OFFER窗口状态转移矩阵_V0.4.csv` | 状态、守卫、输出和资源副作用 |
| 测试向量 | `6g-rdinp-v0.4-draft/negotiation-examples/` | 2个合法向量、1个缺字段负例 |

HTTP端点：

```text
POST /rdinp/v0.4/negotiations/{negotiationId}/offers
Content-Type: application/vnd.6g-rdinp.negotiation-offer+json;version=0.4-draft
```

## 4. 验证结果

本次新增并通过：

- Profile生命周期单元测试：20/20；
- OFFER窗口单元测试：8/8；
- 接口/OpenAPI单元测试：20/20；
- Profile控制向量：14个；
- OFFER Schema向量：3个。

全量回归还覆盖进程崩溃恢复、Profile撤销与在途COMMIT竞态、Day19竞态仿真及Day20突发信道仿真。最终结果以本报告第6节执行记录为准。

## 5. 当前研究意义

这一改动把“建议预留多久”从经验参数变成可审计的协议证据：发送方不能任意缩短窗口，接收方不需要共享实现内部状态，只需持有协商开始时固定的Profile就能确定性验证。它连接了三条原本分开的工作线：无线故障假设、协议截止时间语义、资源预留生命周期。

确定性与经验保障仍严格隔离：第20天得到的30/50/65 ms是给定随机模型与覆盖率目标下的经验折中，只能用于`EMPIRICAL_PROBABILISTIC` Profile；确定性准入必须使用有效下层契约给出的有界参数和本日公式。

## 6. 回归执行记录

2026-09-09完成全量回归，全部通过：

| 回归组 | 结果 |
|---|---|
| Profile生命周期 | 20/20单元测试、4/4场景、Schema正反例通过 |
| OFFER窗口 | 8/8单元测试、2个合法Schema向量、1个缺推导负例通过 |
| 接口一致性 | 20/20 API/OpenAPI测试、14个Profile控制向量、3个OFFER向量通过 |
| 崩溃恢复 | 14/14进程崩溃与重放测试通过 |
| Profile形式模型 | 1个正向配置通过，4个注入缺陷均被不变量捕获 |
| 无线时序+Profile组合模型 | 2个正向配置通过，4个注入缺陷均被不变量捕获 |
| 第19天竞态基线 | 4/4测试；57,600次方法运行；完整RDINP在可准入条件下超卖0次 |
| 第20天突发信道基线 | 5/5测试；27,000次策略运行；65 ms仿真上界覆盖全部三个实验Profile |

注意：第20天的65 ms仍只表示该仿真模型中的`2×20+25`，它不含第21天Profile示例规定的处理时间和时钟偏差。两者数值不同是模型输入不同，而非实现矛盾。

本日验证边界：JSON Schema已由PowerShell验证器执行正反例，OpenAPI路径、媒体类型和Schema引用已进入20项接口回归；本机没有独立OpenAPI/YAML lint依赖，因此尚未执行第三方规范级lint。示例签名仍为开发占位实现，尚不能作为密码学互操作测试结果。

## 7. 下一步（第22天）

研究自适应经验Profile，而不修改确定性主线：根据最近GOOD/BAD观测估计状态后验，在30/50/65 ms中选择松弛量，并与固定策略做同种子配对实验。评价覆盖率、P95阻塞成本、切换次数和错误保障声明。最终目标是明确“自适应经验模式节省多少资源代价”，以及它为什么仍不能冒充确定性保障。
