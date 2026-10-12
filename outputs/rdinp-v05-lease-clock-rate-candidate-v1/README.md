# V0.5 跨时钟租约余量反例与候选算术门禁

状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。此隔离侧车不修改 V0.5 phase plan、生产 Schema/枚举或原始实验资料，也不把现有 `SHARED_MONOTONIC_CANDIDATE` 计划批准为跨主机计划。

现有示例只检查 `resourceLeaseMs=2100 > terminalDeadlineMs=2000`。服务器以自己的单调时钟计量租约，客户端以自己的单调时钟计量终态截止；跨主机时，这个标量比较本身不能保证租约在客户端截止前一直有效。例如纯合成地令服务器时钟比物理时间快 10%、客户端时钟速率正常，租约最早在物理时间约 1909 ms 后到期，早于 2000 ms 截止。此反例不是设备测量或主机资格。

设客户端计划起点为真实时刻 `t0`，服务器保守租约锚点 `ta ≥ t0`；客户端时钟对真实时间的速率始终至少为 `1−εc`，服务器时钟速率始终至多为 `1+εs`，其中两者都是事前有来源的上界。若客户端终态截止为 `T` 个本机毫秒、服务器租约为 `L` 个本机毫秒，则一个**保守且充分、非必要**的重叠条件是：

```text
L / (1+εs) > T / (1−εc)
```

以整数 ppm 表示，严格门禁为 `L×(1,000,000−clientClockSlowPpm) > T×(1,000,000+serverClockFastPpm)`。等号不够，因为 COMMIT 在线性化点等于到期点时应按过期处理。此条件保守地要求租约覆盖**整个**客户端终态截止；仅覆盖服务端 COMMIT 的真实线性化上界可能需要更短的租约，但那个界目前没有资格证据。跨时钟绝对 offset 不直接进入上述持续时间不等式，前提是 `ta ≥ t0` 的因果关系和两端速率界都成立；不能用未经证明的壁钟时间戳替代这些前提。

[`lease-clock-rate-candidate.schema.json`](lease-clock-rate-candidate.schema.json) 是闭合候选侧车，按原始字节 SHA-256 绑定 phase plan，并固定批准/速率已证明标志为 false。[`lease_clock_rate.py`](lease_clock_rate.py) 严格解析、校验现有 phase plan Schema 与算术，执行大整数不等式；结果只表示**输入数值下的算术充分性**。`causalAnchorVerified`、`clockRateBoundsProven`、`crossHostTimingDomainQualified`、`leaseEffectTimingVerified`、`hostQualified` 和 `fullProtocolQualified` 恒为 false。还需要证明服务器 anchor 因果关系、时钟速率硬界、COMMIT 持久线性化与资源控制器效果、释放调度，以及通过研究负责人决策建立新的跨主机 Profile。释放截止 `J+X≤G` 是另一项独立证明义务，不被此不等式覆盖。

本地执行 `D:\Anaconda3\python.exe -B -m unittest -q test_lease_clock_rate`。6 个合成测试覆盖零速率误差下的算术、服务器快钟、客户端慢钟、严格等号、字节 pin/闭合字段/伪资格及重复 JSON key。结果与文件哈希见 [`test-report-v1-20260927.json`](test-report-v1-20260927.json)。

## 2026-09-27 独立 Node 算术交叉检查

新增 [`verify_lease_clock_rate_node.js`](verify_lease_clock_rate_node.js)，接收调用方提供的精确 plan/contract 字节的 canonical base64，复用现有独立 Node phase-plan 算术门禁、拒绝重复 JSON key 和错误 pin，再以 `BigInt` 计算严格租约不等式。五组边界/反例参数的左右整数与 Python 一致，错误 pin 和重复 key 均拒绝；现有 6 项加新增 2 项共 8/8 本地通过，详见 [`test-report-v2-20260927.json`](test-report-v2-20260927.json)。Node 手工检查候选字段，不实现 Draft 2020-12 Schema；结果明确保持 `sourcePlanSchemaValidated=false` 与 `contractSchemaValidated=false`，不能单独用作 Schema、时钟或跨主机资格证据。v1 测试报告保留供追溯。

## 2026-09-27 跨主机证明义务与有理数对照

新增[证明义务稿](CROSS-HOST-LEASE-OVERLAP-PROOF-v1.md)，把因果锚点、两端计时器速率界及严格不等式的量词范围写明，并区分租约覆盖与 COMMIT 线性化/释放。Python `Fraction` 有理数模型另对照 25 组速率组合，避免只依赖同一整数乘法实现。9/9 本地合成测试结果与精确文件哈希见 [`test-report-v3-20260927.json`](test-report-v3-20260927.json)；v1/v2 报告保留。没有实际两端速率硬界或跨主机资格，状态不变。
