# RDINP 跨主机时钟校准 V2：第 1 次运行严格分析包

本目录冻结并分析 2026-09-21 完成的 Windows 客户端—Ubuntu 服务器跨主机校准证据。结论分为两层：

- **校准运行成功**：25/25 个逻辑样本完成，客户端、服务器和离线分析器均判定有效；
- **尚未获得正式资格**：本次自然链路没有触发重传，且两端时钟同步/有效期锚点仍不满足确定性协议的资格门禁。

建议阅读顺序：

1. `analysis-report.md`：结论、证据链与研究含义；
2. `stats-appendix.md`：统计口径与完整数值；
3. `figure-catalog.md`：两幅图的解释与限制；
4. `V3-QUALIFICATION-REQUIREMENTS.md`：下一阶段的可执行门禁；
5. `data-summary.json`：机器可读摘要；
6. `analysis-validation.json`：分析包门禁结果；
7. `source-hashes.json`：所有输入证据的 SHA-256。

`sources/` 保留客户端、服务器、V1 对照和 V2 协议预注册材料；`figures/` 中的 SVG 由 `generate_analysis.py` 从冻结证据确定性生成。
