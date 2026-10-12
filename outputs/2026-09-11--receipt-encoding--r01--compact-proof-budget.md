---
type: results-report
date: 2026-09-11
experiment_line: receipt-encoding
round: 1
purpose: compact-proof-budget
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/experiments/day34/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/experiments/day34/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/experiments/day34/analysis-output/study-summary.json
linked_experiments:
  - 2026-09-11--signed-accept-receipt--r01--offline-quorum-proof.md
  - 2026-09-09--security-profile--r01--jcs-jws-cose-benchmark.md
linked_results:
  - 6g-rdinp-v0.4-draft/accept-receipt-compact.cddl
  - 6g-rdinp-v0.4-draft/replica-proof-budget.schema.json
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Receipt Encoding / Round 1 / Compact Proof Budget / 2026-09-11

## 1. Executive Summary

Day34在九个逻辑认证字段和五个受保护元数据完全相同的条件下，比较JSON-JWS、JSON-COSE和紧凑CBOR-COSE三种ES256 `ACCEPT_RECEIPT`绑定。紧凑CBOR将单收据从1,333降至454 bytes，将两收据法定人数证明从2,669降至909 bytes，相对JWS减少65.94%。

全部900个处理样本完成验签与语义round-trip，紧凑载荷篡改被拒绝。候选1,024-byte单收据和2,048-byte证明门禁只允许紧凑CBOR通过。结论是保留JSON-JWS作为互联网兼容绑定，受限副本链路采用紧凑CBOR + detached COSE_Sign1。

## 2. Experiment Identity and Decision Context

Day33解决了LEARN依赖签发副本在线的问题，但两份JSON-JWS收据约2.7 KiB。Day34的问题不是“能否删字段”，而是能否在不改变事务、epoch、决定值、成员身份和成员集认证语义的前提下减少证明线长和分片。

预注册研究问题、指标和淘汰规则见`experiments/day34/research-question.md`。比较只使用ES256，避免把算法差异误当成编码差异。

## 3. Setup and Evaluation Protocol

固定逻辑收据包含`protocol`、`version`、`messageType`、`transactionId`、ballot、两个SHA-256摘要、`replicaId`和`acceptedAt`。三种方法均绑定算法、JCS、`kid`、确定性nonce和`RDINP-REPLICA-ACCEPT-V0.4-DRAFT` scope。

每种方法执行300个时间配对样本，每个样本为10次内部操作均值，共900行。方法顺序按样本轮换。线长使用最终编码字节数；分片数在256、512、1024和1280-byte应用载荷预算下按向上取整计算。两收据证明由两个不同副本签发。

## 4. Main Findings

| 绑定 | 单收据 | 两收据证明 | 相对JWS证明缩减 | 1024/2048门禁 |
|---|---:|---:|---:|---|
| JSON-JWS-ES256 | 1,333 B | 2,669 B | 0.00% | 失败/失败 |
| JSON-COSE-ES256 | 1,168 B | 2,339 B | 12.36% | 失败/失败 |
| CBOR-COSE-ES256 | 454 B | 909 B | 65.94% | 通过/通过 |

在512-byte载荷预算下，两收据证明分别需要6、5和2片。若连续丢片上界`B_frag=2`且采用逐片保守重传，相应发送次数上界为18、15和6次。全部900个样本验签成功，紧凑格式没有通过删除安全字段获得优势。

## 5. Statistical Validation

字节与分片结果是一个固定逻辑向量的确定值，不进行无意义的显著性检验。处理时间每组n=300：JWS、JSON-COSE和CBOR-COSE的总路径经验均值分别为0.196696、0.206018和0.219327 ms；P95分别为0.287164、0.301092和0.330834 ms。

相对JWS，JSON-COSE的配对均值差为+0.009322 ms，2,000次配对bootstrap 95%区间为[+0.002890,+0.016011] ms，Holm校正sign-test p=0.03249；CBOR-COSE差为+0.022631 ms，区间[+0.015062,+0.030184] ms，Holm p<1e-8。该主机上存在小的编码处理代价，但远小于线长收益；这些经验时间不是WCET。

## 6. Figure-by-Figure Interpretation

![收据与证明线长](6g-rdinp-v0.4-draft/experiments/day34/analysis-output/figures/figure-01-receipt-proof-bytes.svg)

图1用于区分“只换签名容器”和“同时压缩外层表示”。JSON-COSE只减少约12.36%，紧凑CBOR减少65.94%，表明主要冗余还来自字段名、十六进制摘要、base64url和重复信封字段。

![证明分片数](6g-rdinp-v0.4-draft/experiments/day34/analysis-output/figures/figure-02-proof-fragments.svg)

图2把线长转换为不同应用载荷预算下的分片数。紧凑证明在1024 bytes时可单片传输，在512 bytes时只需2片，因此下一阶段应围绕字段长度和分片边界建立有限网格。

![本机处理时间](6g-rdinp-v0.4-draft/experiments/day34/analysis-output/figures/figure-03-processing-time.svg)

图3显示均值与P95。紧凑解码引入可测但很小的本机处理增加；它只支持“当前实现可运行”，不支持确定性时延保证，后者仍需认证WCET合同。

## 7. Failure Cases / Negative Results / Limitations

JSON-COSE没有通过候选1,024/2,048-byte门禁，说明只把JWS替换成COSE不足以满足本轮受限链路目标。紧凑载荷字节篡改被拒绝，错误媒体类型必须失败关闭而不能自动猜测或降级。

线长只来自一个固定事务ID、`kid`和成员名组合；未扫描字段最大长度。载荷预算不含无线协议头、FEC、分片重组超时和缓存压力。主机计时也未覆盖证书链、撤销、公钥发现、HSM或真实UE/边缘硬件。

## 8. What Changed Our Belief

Day33之后可以认为签名法定人数证明是安全上必要但资源上昂贵的。Day34进一步表明，开销主体不仅是密码签名，而是互联网JSON表示。保持相同认证语义的固定CDDL映射可以把证明压缩到原来的34.06%，因此资源感知协议需要把“安全表示选择”提升为Profile合同，而不是实现细节。

## 9. Next Actions

1. Day35扫描事务ID、`kid`、副本名、法定人数大小和载荷预算的有限边界网格。
2. 对每个Profile验证字节等号、加1字节、分片等号和加1分片门禁。
3. 把分片数、`B_frag`和逐片重传代入恢复截止时间预算，区分线长可行与时延可行。
4. 加入错误媒体类型、截断CBOR、非最短CBOR及重复map key的负向互操作向量。
5. 边界网格稳定后，再进入真实网络仿真；动态发现继续延后。

## 10. Artifact and Reproducibility Index

- 紧凑接口：`6g-rdinp-v0.4-draft/accept-receipt-compact.cddl`
- 资源合同：`6g-rdinp-v0.4-draft/replica-proof-budget.schema.json`
- 协议正文：`6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md`第21章
- 原始数据：`6g-rdinp-v0.4-draft/experiments/day34/data/encoding-benchmark-raw.csv`
- 机器结果：`6g-rdinp-v0.4-draft/experiments/day34/analysis-output/study-summary.json`
- 统计附录：`6g-rdinp-v0.4-draft/experiments/day34/analysis-output/stats-appendix.md`
- 自动门禁：`6g-rdinp-v0.4-draft/experiments/day34/test_encoding_study.py`
- SHA-256清单：`6g-rdinp-v0.4-draft/experiments/day34/study-manifest.json`
- 复现命令：`pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\experiments\day34\Test-ReceiptEncodingStudy.ps1'`

当前目录未绑定Obsidian项目知识库，因此未进行外部知识库回写。
