# Day50 — independent-client cross-runtime interoperability

第二客户端使用Node.js实现，不导入Python参考模型。服务侧时延和资源Oracle使用Python，签名验收使用既有独立验签模块。

主要输出：

- `independent-client/rdinp_client.mjs`及`.d.ts`：第二客户端实现与接口；
- `data/timing-interop-results.csv`：432个逐字段时延配对；
- `data/signature-interop-results.csv`：18个签名scope正负交互；
- `data/resource-flow-results.json`：6步资源副作用轨迹；
- `data/node-error-routing.json`：8条客户端错误路由；
- `analysis-output/`：严格分析、统计边界、三张图及解释；
- `study-manifest.json`：SHA-256完整性清单。

运行：

```powershell
pwsh -NoProfile -File .\Test-CrossRuntimeInterop.ps1
```

动态发现仍明确排除。本轮不把客户端测试对象加入生产消息或OpenAPI。
