# Day49 — first-stage protocol interface freeze

本目录从Schema、OpenAPI和CDDL自动生成V0.4第一阶段唯一注册表，并执行九个冻结门禁。

关键输出：

- 根目录`protocol-registry-v0.4-draft.json`：规范注册表；
- `data/message-type-registry.csv`：消息类型；
- `data/endpoint-registry.csv`：HTTP/RPC端点；
- `data/schema-binding-registry.csv`：Schema绑定或非HTTP处置；
- `data/error-code-registry.csv`与`outcome-error-mapping.csv`：错误闭包；
- `data/state-value-registry.csv`与`signature-scope-registry.csv`：状态和签名scope索引。
- `data/remediation-log.csv`：首次审计发现的4类11个问题及修复后状态；
- `analysis-output/`：严格分析、统计边界、三张清单/修复图及解释；
- `study-manifest.json`：本研究目录的SHA-256完整性清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-ProtocolRegistry.ps1
```

动态智能体发现明确排除。`TIMING_ABLATION_COUNTEREXAMPLE`等研究内部对象不进入生产消息注册表。
