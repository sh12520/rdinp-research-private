---
type: results-report
date: 2026-09-09
experiment_line: security-profile
round: 1
purpose: jcs-jws-cose-benchmark
status: complete
source_artifacts:
  - 6g-rdinp-v0.4-draft/security/analysis-output/analysis-report.md
  - 6g-rdinp-v0.4-draft/security/analysis-output/stats-appendix.md
  - 6g-rdinp-v0.4-draft/security/analysis-output/figure-catalog.md
  - 6g-rdinp-v0.4-draft/security/data/security-benchmark-raw.csv
linked_experiments:
  - 2026-09-09--deterministic-bound--r01--finite-grid-verification.md
  - 2026-09-09--concurrent-resource--r01--mechanism-separation.md
linked_results:
  - 6g-rdinp-v0.4-draft/PROFILE生命周期与漂移处理规范_V0.4草案.md
---

# Security Profile / Round 1 / JCS–JWS–COSE Benchmark / 2026-09-09

## 1. 执行摘要

本轮把V0.4的开发占位签名替换为可执行的RFC 8785 JCS、真实非对称签名、Detached JWS Compact和Detached COSE_Sign1，完成安全正确性与成本测量。

实验比较`JWS/COSE × ES256/Ed25519`四种Profile，覆盖1,432字节PROFILE_UPDATE、1,354字节OFFER及17,765字节规模压力对象。每个条件300个测量样本，每样本20次内部操作，共3,600行数据；所有验签成功。另有29项规范化、重排、篡改、scope、nonce和算法混淆断言，以及4个带公开密钥的真实签名向量。

对OFFER，COSE分离制品比同算法JWS平均减少228.00字节（ES256）和231.67字节（Ed25519）；嵌回JSON后分别减少167.33和170.67字节。COSE与JWS的双端处理时延差异没有统计支持。当前主机上，JWS-Ed25519相对JWS-ES256的发送签名路径减少0.1143 ms，验签路径减少0.0590 ms。

四种Profile的OFFER双端P99均低于1.30 ms，即320 ms截止预算的0.41%以内。但这些只是主机实测分布，不是WCET。最重要的协议修订是加入发送前安全处理界`S_X`和消息大小界`M_X`：

```text
H_X^secure = S_X + B_X × R_X + D_X + P_X + 2ε
```

决策：ES256继续作为必选互操作算法；按RFC 9864增加完全指定的`Ed25519`可选Profile并停止新用`EdDSA`标识；JWS用于JSON/HTTP兼容，COSE用于受限无线绑定。

## 2. 实验身份与决策背景

- 实验线：security-profile；
- 轮次：r01；
- 目的：验证真实签名语义并量化时延、字节与确定性预算影响；
- 上游状态：V0.4已有签名字段和scope，但参考实现仍是SHA-512占位值；
- 决策问题：选择必须支持的安全Profile，并判断原确定性时延公式是否完整。

本仓库未绑定Obsidian知识库，报告写入本地`outputs`；未执行Daily、项目记忆或外部知识库回写。

## 3. 设置与评价协议

### 3.1 签名格式

所有Profile首先对“移除顶层`signature`后的完整逻辑消息”执行RFC 8785 JCS。格式、算法、`kid`、JCS标识、RDINP scope和nonce都进入受保护头。

| Profile | 规范化 | 签名结构 | 算法 |
|---|---|---|---|
| JWS-ES256 | JCS | Detached JWS Compact | P-256/SHA-256 |
| JWS-Ed25519 | JCS | Detached JWS Compact | Ed25519 |
| COSE-ES256 | JCS | Tagged Detached COSE_Sign1 | P-256/SHA-256 |
| COSE-Ed25519 | JCS | Tagged Detached COSE_Sign1 | Ed25519，COSE alg −19 |

JWS使用`protected..signature`，签名输入仍包含base64url后的外部分离载荷；COSE输出包含Tag 18、protected header、空unprotected map、`null`载荷和签名，Sig_structure使用外部分离JCS字节。

### 3.2 消息与运行环境

| 消息类 | JCS字节 | 状态 |
|---|---:|---|
| PROFILE_UPDATE | 1,432 | V0.4 Schema合法向量 |
| OFFER | 1,354 | V0.4 Schema合法向量 |
| OFFER_EVIDENCE_16K | 17,765 | 仅用于规模压力，不声明Schema合法 |

- Node.js v24.19.0；OpenSSL 3.5.7；
- Windows x64；Intel Core i5-11300H；
- 每Profile先预热400次签名—验签；
- 每条件300个时间配对样本，每个样本取20次内部操作均值；
- 密钥生成不计时；不包括网络、远程密钥获取及证书链验证。

### 3.3 指标

- `artifactBytes`：分离JWS ASCII或原始COSE CBOR制品字节；
- `signedWireBytes`：签名对象嵌回JSON后的JCS报文字节；
- `signerPathMs`：发送方JCS、受保护结构构造和真实签名；
- `verifierPathMs`：接收方JCS、受保护结构解析和真实验签；
- `twoEndpointProcessingMs`：发送与接收安全路径之和；
- `deadlineBudgetPercent`：双端处理相对320 ms预算的比例。

## 4. 主要发现

### 4.1 OFFER焦点结果

| Profile | 分离制品 | 签名后JSON | 膨胀倍数 | 签名均值/P99 | 验签均值/P99 | 双端均值/P99 | P99预算占比 |
|---|---:|---:|---:|---:|---:|---:|---:|
| JWS-ES256 | 411.64 B | 1,976.28 B | 1.4596× | 0.2799/0.5780 ms | 0.3656/0.8584 ms | 0.6454/1.2980 ms | 0.4056% |
| JWS-Ed25519 | 417.31 B | 1,985.95 B | 1.4667× | 0.1656/0.3634 ms | 0.3066/0.6672 ms | 0.4722/0.9861 ms | 0.3082% |
| COSE-ES256 | 183.64 B | 1,808.95 B | 1.3360× | 0.2993/0.5971 ms | 0.3591/0.6878 ms | 0.6584/1.2528 ms | 0.3915% |
| COSE-Ed25519 | 185.64 B | 1,815.28 B | 1.3407× | 0.1780/0.3913 ms | 0.2950/0.6792 ms | 0.4730/0.9554 ms | 0.2986% |

COSE的优势是字节，不是已证实的计算加速。ES256下COSE减JWS的双端均值差为+0.0129 ms，95% CI `[−0.0112, +0.0371]`，Holm `p=0.773`；Ed25519下为+0.0008 ms，CI `[−0.0194, +0.0204]`，Holm `p=0.773`。

### 4.2 算法差异

在JWS绑定中，Ed25519减ES256：

- 发送签名路径：−0.1143 ms，95% CI `[−0.1284, −0.0996]`；
- 接收验签路径：−0.0590 ms，95% CI `[−0.0739, −0.0445]`。

两项均通过精确配对符号检验及Holm校正。该结果只描述当前Node/OpenSSL/CPU组合，不能推出所有UE、边缘节点或HSM上Ed25519必然更快。

### 4.3 消息规模与确定性公式

当JCS输入由约1.4 KiB增至17.8 KiB时，四种Profile的双端P99升至1.623–1.850 ms。签名制品本体只随受保护元数据长度小幅变化，增长主要来自重复的规范化和载荷哈希。

因此仅声明`alg`不足以建立处理界。确定性Profile还必须固定最大规范消息字节`M_X`、发送安全处理界`S_X`、接收总处理界`P_X`、密钥解析模式及计时证据。

## 5. 统计验证

时间数据受调度抖动影响并呈右偏，因此不使用依赖正态差值的配对t检验。8项预声明OFFER比较使用精确配对符号检验；效应量为配对均值差及2,000次配对bootstrap 95%区间；全部比较使用Holm校正。

字节数对给定元数据长度是确定性工程量，其极小p值没有推断价值，主要看绝对字节差。完整比较见统计附录。

所有3,600个测量样本验签成功。正确性测试额外验证：

- RFC 8785数字、字符串和递归排序示例；
- JSON成员重排不改变验签结果；
- 修改业务载荷必然验签失败；
- 修改外层nonce或alg与受保护头不一致时失败；
- 错误scope失败；
- JWS和COSE四种Profile均可由导出的SPKI公钥验证。

## 6. 逐图解释

### 图1：发送签名路径

![发送签名路径](6g-rdinp-v0.4-draft/security/analysis-output/figures/figure-01-signer-path.svg)

目的在于比较包含JCS的真实发送端处理，而不是只测裸密码学API。小消息上算法差异清晰，17.8 KiB时规范化成本使差距缩小。决策含义是算法和最大消息大小必须共同进入Profile。

### 图2：分离签名制品大小

![分离签名制品大小](6g-rdinp-v0.4-draft/security/analysis-output/figures/figure-02-signature-artifact-bytes.svg)

COSE制品约为JWS的一半以下，原因是确定性CBOR保护头和二进制结构避免了JSON头的base64url膨胀。该结果支持在受限无线绑定中保留COSE。

### 图3：签名后JSON膨胀

![签名后JSON膨胀](6g-rdinp-v0.4-draft/security/analysis-output/figures/figure-03-wire-expansion.svg)

固定签名开销对约1.4 KiB消息最显著；消息变大后比例下降。即使COSE制品需要base64url放回JSON，其总报文仍比同算法JWS更小。

### 图4：P99截止预算占比

![P99截止预算占比](6g-rdinp-v0.4-draft/security/analysis-output/figures/figure-04-deadline-budget-p99.svg)

所有本机P99低于320 ms预算的0.60%，说明真实签名在当前平台可行。但图中数值不能充当确定性保证；它改变的是“是否值得继续”的判断，而不是直接给出`S_X/P_X`。

## 7. 失败、负向结果与局限

- 没有证据表明COSE比JWS计算更快；COSE只获得明确的字节收益；
- 没有测量UE/ARM、边缘服务器、实时操作系统、可信执行环境或HSM；
- P95、P99和观测最大值都不能证明WCET；
- 17.8 KiB对象不是当前OFFER Schema合法消息，只是大小敏感性试验；
- 未计入密钥生成、证书链、DID/JWKS获取、撤销检查、持久化防重放及网络发送；
- 当前JCS函数接收已解析对象；生产解析器还必须在解析阶段拒绝重复JSON成员；
- 真实签名模块尚未替换SQLite参考状态机中的所有开发占位调用。

## 8. 本轮改变了什么认识

第一，签名并非只增加一个固定验签延迟：JCS成本受消息大小影响，因此资源/时序Profile需要`M_X`。

第二，原`H_X=B_XR_X+D_X+P_X+2ε`只在“签名消息已准备完成、首次发送开始计时”的口径下完整。从意图准入开始的端到端保证必须显式加入`S_X`。

第三，安全兼容性应分两层表达：ES256/JWS保证最低互操作，Ed25519和COSE分别提供实现/无线绑定选项，不能依据消息内容自动降级或猜测格式。

## 9. 后续动作

1. 第26天把`S_X`、`M_X`和安全Profile字段加入Profile Schema、OpenAPI及参考状态机；
2. 将第23天边界扫描扩展为`H_X^secure`，增加`S_X`恰好等于边界和`S_X+1 ms`负例；
3. 用真实签名替换PROFILE_UPDATE、OFFER和COMMIT处理入口的占位认证；
4. 增加重复成员、超大消息、旧`kid`、密钥轮换、已认证重放和算法降级一致性向量；
5. 完成安全时序闭环后，再进入双资源联合约束实验。

## 10. 成果与复现索引

- 安全实现：[rdinp_crypto.js](6g-rdinp-v0.4-draft/security/rdinp_crypto.js)
- 安全Envelope Schema：[security-envelope.schema.json](6g-rdinp-v0.4-draft/security/security-envelope.schema.json)
- 真实签名向量：[real-signature-vectors.json](6g-rdinp-v0.4-draft/security/vectors/real-signature-vectors.json)
- 原始基准数据：[security-benchmark-raw.csv](6g-rdinp-v0.4-draft/security/data/security-benchmark-raw.csv)
- 条件汇总：[security-benchmark-summary.csv](6g-rdinp-v0.4-draft/security/data/security-benchmark-summary.csv)
- 配对统计：[paired-contrasts.csv](6g-rdinp-v0.4-draft/security/data/paired-contrasts.csv)
- 严格分析：[analysis-report.md](6g-rdinp-v0.4-draft/security/analysis-output/analysis-report.md)
- 统计附录：[stats-appendix.md](6g-rdinp-v0.4-draft/security/analysis-output/stats-appendix.md)
- 图目录：[figure-catalog.md](6g-rdinp-v0.4-draft/security/analysis-output/figure-catalog.md)
- 一键复现：[Test-SecurityBenchmark.ps1](6g-rdinp-v0.4-draft/security/Test-SecurityBenchmark.ps1)

规范依据：[RFC 8785](https://www.rfc-editor.org/rfc/rfc8785.html)、[RFC 7515](https://www.rfc-editor.org/rfc/rfc7515.html)、[RFC 9052](https://www.rfc-editor.org/rfc/rfc9052.html)、[RFC 9053](https://www.rfc-editor.org/rfc/rfc9053.html)、[RFC 9864](https://www.rfc-editor.org/rfc/rfc9864.html)。

复现命令：

```powershell
pwsh -NoProfile -File '.\outputs\6g-rdinp-v0.4-draft\security\Test-SecurityBenchmark.ps1'
```
