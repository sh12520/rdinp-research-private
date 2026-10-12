# Day26：安全处理与消息大小边界

本目录验证从发送端开始规范化/签名到接收处理完成的方向界：

`H_X_secure = S_X + B_X * R_X + D_X + P_X + 2 * epsilon`

运行：

```powershell
python -m unittest discover -s . -p 'test_*.py' -v
python .\run_secure_bound_study.py
```

输出：

- `data/secure-bound-cases.csv`：51,759 条逐用例证据；
- `analysis-output/profile-summary.csv`：2,916 个 Profile 汇总；
- `analysis-output/class-summary.csv`：边界类别汇总；
- `analysis-output/study-summary.json`：关键结果；
- `analysis-output/figures/`：三张 SVG 图；
- `study-manifest.json`：产物 SHA-256 清单。

该实验为有限模型验证。第25天实测 P99 不等同于确定性 WCET，不能单独支持 `LOWER_LAYER_DETERMINISTIC` 声明。
