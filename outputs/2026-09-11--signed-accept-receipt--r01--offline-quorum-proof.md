---
type: results-report
date: 2026-09-11
experiment_line: signed-accept-receipt
round: 1
purpose: offline-quorum-proof
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day33/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day33/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day33/analysis-output/study-summary.json
linked_experiments:
  - 2026-09-10--model-implementation-refinement--r01--evidence-gap-closure.md
  - 2026-09-10--multiprocess-recovery--r01--crash-injection.md
linked_results:
  - 6g-rdinp-v0.4-draft/accept-receipt.schema.json
  - 6g-rdinp-v0.4-draft/replica-rpc.openapi.yaml
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Signed ACCEPT Receipt / Round 1 / Offline Quorum Proof / 2026-09-11

## 1. Executive Summary

Day33把Day32依赖在线回查的LEARN证据替换为真实ES256签名、持久化且可离线验证的`ACCEPT_RECEIPT`。两个签发副本均停止后，学习者仍可仅凭随LEARN携带的两份收据验证2-of-3法定人数并持久学习。

12项收据安全与边界测试全部通过，Day29复制日志10项回归也全部通过；既有Day32 8项、Day30 RPC 7项和36次多进程故障回归未发现退化。公开向量显示两份JSON收据约2.7 KiB，说明可用性解耦产生了必须纳入6G消息预算的真实开销。

## 2. Experiment Identity and Decision Context

本轮回答的问题是：不联系签发副本的情况下，学习者能否验证“至少两个固定成员已经持久ACCEPT同一事务、同一ballot、同一证书摘要”，并对篡改、替换、跨事务重放和重复证明失败关闭。

机制选择为RFC 8785 JCS规范化、ES256签名和detached JWS Compact；独立签名scope固定为`RDINP-REPLICA-ACCEPT-V0.4-DRAFT`。研究问题与证伪门槛见`experiments/day33/research-question.md`。

## 3. Setup and Evaluation Protocol

测试使用三个独立localhost HTTP副本进程和三份独立SQLite数据库。harness为每个副本生成P-256密钥对并建立`replicaId → kid → public key`固定信任配置。ACCEPT在同一数据库事务中写入accepted值和签名收据；LEARN只读取本地信任配置与请求携带的收据，不在线查询签发副本。

12项命名测试覆盖公开向量Schema与密码验签、RPC真实签发、重传幂等、签发者离线、事务/ballot/证书摘要/成员集篡改、身份与密钥替换、跨事务重放、重复收据凑数，以及学习者重启后的证据保持。

## 4. Main Findings

| 证据组 | 结果 |
|---|---:|
| Day33签名收据门禁 | 12/12 |
| 签发者离线LEARN | 通过 |
| Day29复制日志回归 | 10/10 |
| Day32精化义务 | 8/8 |
| Day30 RPC回归 | 7/7 |
| Day30多进程故障执行 | 36/36 |

最重要的变化是证据从“学习者在线询问两个副本”变为“LEARN消息自带两个不同固定成员的可验签持久证明”。相同ACCEPT重传返回首次保存的完全相同收据，避免因重新签名或重新计时破坏幂等语义。

## 5. Statistical Validation

这是确定性功能和攻击门禁，不是随机抽样实验。12/12表示声明的12条路径全部满足预设oracle；没有适用的显著性检验、置信区间或效应量。测试总耗时包含Python、Node密码CLI、HTTP进程和Windows调度开销，不能解释为协商WCET。

公开向量的精确编码尺寸为：完整收据1,339 bytes、未签名对象359 bytes、detached-JWS artifact 616 bytes、两收据JSON数组2,681 bytes。该尺寸是固定向量观测，不是业务分布的均值或最大值。

## 6. Figure-by-Figure Interpretation

![攻击与边界覆盖](6g-rdinp-v0.4-draft/experiments/day33/analysis-output/figures/figure-01-attack-coverage.svg)

图1汇总12项命名门禁的通过情况。它支持“已测试攻击路径均失败关闭”，但柱高不能外推为未测试攻击的安全概率。

![签名收据线长](6g-rdinp-v0.4-draft/experiments/day33/analysis-output/figures/figure-02-receipt-wire-bytes.svg)

图2显示签名元数据和证明集合造成的线长增长。两份相同收据仅用于结构性尺寸计算，绝不构成两个不同签名者的法定人数；图的用途是确定下一阶段必须研究紧凑编码和分片预算。

## 7. Failure Cases / Negative Results / Limitations

所有预设负向输入均被拒绝且没有写入learned状态：事务、ballot、证书摘要和成员集绑定篡改，副本身份/公钥替换，跨事务重放，以及复制同一副本收据冒充两票。

当前信任配置由测试harness生成且未被上层证书链认证；没有密钥撤销、成员重配置、拜占庭容错或硬件密钥保护。两个恶意副本仍可共同签错误值。密码操作通过Node子进程完成，因此本轮不提供生产性能或确定性时延结论。

## 8. What Changed Our Belief

Day32证明在线状态回查能阻止伪造`acceptedBy`，但仍把LEARN可用性绑定到签发副本在线。Day33证明同一安全绑定可以随消息携带并离线验证，消除了这一可用性依赖；同时量化出两份JSON证明约2.7 KiB，使“安全证明开销必须进入资源感知与确定性预算”从概念要求变成可测对象。

## 9. Next Actions

1. Day34比较保持相同字段绑定的JWS-ES256、COSE_Sign1-ES256和紧凑字段编码。
2. 计算不同MTU下的分片数、重传放大和`M_X/H_X`预算，并设置最大消息尺寸门禁。
3. 分离冷启动、签名、验签、SQLite提交和HTTP传输耗时，避免把进程启动当作密码成本。
4. 在编码选择固定后，单独研究密钥撤销与固定成员配置认证；动态成员发现继续延后。

## 10. Artifact and Reproducibility Index

- 协议Schema：`6g-rdinp-v0.4-draft/accept-receipt.schema.json`
- RPC接口：`6g-rdinp-v0.4-draft/replica-rpc.openapi.yaml`
- 密码实现：`6g-rdinp-v0.4-draft/security/accept_receipt_crypto.js`
- 公开向量：`6g-rdinp-v0.4-draft/experiments/day33/vectors/accept-receipt-vector.json`
- 实现测试：`6g-rdinp-v0.4-draft/experiments/day33/test_accept_receipt.py`
- 机器结果：`6g-rdinp-v0.4-draft/experiments/day33/analysis-output/study-summary.json`
- 严格分析：`6g-rdinp-v0.4-draft/experiments/day33/analysis-output/`
- SHA-256清单：`6g-rdinp-v0.4-draft/experiments/day33/study-manifest.json`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day33\Test-AcceptReceiptStudy.ps1'`

当前目录未绑定Obsidian项目知识库，因此未进行外部知识库回写。
