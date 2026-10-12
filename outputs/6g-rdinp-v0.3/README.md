# 6G-RDINP V0.3 接口包

本目录是当前唯一的 V0.3 接口基线。V0.2 保留用于比较，不应再向其追加新字段。

## 内容

| 文件 | 用途 |
|---|---|
| `6g-rdinp-v0.3.schema.json` | JSON Schema Draft 2020-12 结构定义 |
| `openapi.yaml` | OpenAPI 3.1.1 HTTP+JSON 绑定 |
| `Validate-RdinpV03.ps1` | 跨消息、跨字段语义验证与回归入口 |
| `semantic-tests.json` | 1 条正例、6 条结构负例、18 条语义负例 |
| `examples/trace-valid.json` | PROPOSE→OFFER→COMMIT 合法关联轨迹 |
| `examples/propose.json` | 独立 PROPOSE 示例 |
| `examples/offer.json` | 独立 OFFER 示例 |
| `examples/commit.json` | 独立 COMMIT 示例 |
| `examples/profile.json` | 能力Profile示例 |
| `CHANGELOG.md` | V0.2 到 V0.3 的变化和兼容策略 |

## 验证

在仓库根目录运行：

```powershell
& '.\outputs\6g-rdinp-v0.3\Validate-RdinpV03.ps1'
```

预期结果：

```text
Cases: 25
Passed: 25
Failed: 0
```

## 两层验证

JSON Schema 只负责可局部判定的结构约束，例如字段存在、类型、枚举、UUID、时间格式和未知字段。实现还必须执行语义验证器，检查：

- 上下行 H 上界和准入时间预算；
- 轮次、查询、逻辑消息和方向发送预算；
- `commitBy`、预留有效期和 D 的关系；
- OFFER 与 COMMIT 的Profile摘要、消息摘要和对象ID绑定；
- sender/recipient角色方向；
- 同一 negotiation 的 deadline 一致性；
- COMMIT签发时间和最坏送达时间。

不能只用“Schema校验通过”声称消息可执行。

## 签名说明

所有定时Profile、`commitBy`、`reservation.validUntil`、`signedAt`、摘要和引用都位于逻辑消息签名覆盖范围内。示例中的摘要与签名值仅用于格式测试，不是真实密码学结果，不能用于安全测试或部署。

## 版本协商

V0.3 使用：

```text
version: 0.3
media type: application/vnd.6g-rdinp+json;version=0.3
extension URI: urn:6g-rdinp:extension:0.3
signature scope: RDINP-LOGICAL-MESSAGE-V0.3
```

V0.2节点不得忽略V0.3新增字段后继续处理COMMIT。双方必须先通过Profile或绑定层显式协商到同一版本，否则返回 `PROFILE_MISMATCH`。

## 可执行参考与故障实验

- `reference/`：SQLite事务资源账本和协议状态机；
- `experiments/`：虚拟时间下的时延、丢包、重复、重放、鉴权丢弃和资源变化实验。
- `experiments/day11/`：48组边界枚举、9000次网络配对运行、4000次资源竞争运行和严格统计分析包。
- `experiments/day12/`：Gilbert–Elliott突发丢包、Profile校准、60万次测试协商和校准证据Schema草案。

使用PowerShell 7运行无线故障回归：

```powershell
pwsh -NoProfile -File '.\experiments\Test-NetworkSimulator.ps1'
```
