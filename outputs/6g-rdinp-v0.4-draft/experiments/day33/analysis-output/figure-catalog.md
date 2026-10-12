# Day33图表目录

## Figure 01 — 攻击与边界覆盖矩阵

- 文件：`figures/figure-01-attack-coverage.svg`
- 目的：展示12项测试分别覆盖合法路径、可用性边界、篡改/替换/重放和持久性。
- 数据：`study-summary.json`和测试方法名。
- 观察：所有声明门禁均通过，离线签发者场景成功，非法路径均失败关闭。
- 解释：签名收据替代了在线状态查询，同时保留了quorum身份与值绑定。
- 决策：保留接口并进入开销压缩实验。
- 限制：不覆盖拜占庭签名者和私钥泄露。

## Figure 02 — 收据线长组成

- 文件：`figures/figure-02-receipt-wire-bytes.svg`
- 目的：量化离线quorum proof对受限链路的消息开销。
- 数据：公开向量UTF-8紧凑JSON精确字节数。
- 观察：单收据1,339 bytes，两收据数组2,681 bytes；JWS artifact本身616 bytes。
- 解释：安全改进显著增加LEARN载荷，必须进入资源感知准入预算。
- 决策：Day34比较COSE和紧凑编码。
- 限制：单一向量，无误差条和总体推断。
