# V0.5 事件索引 loss 连接：独立 Node 候选 v1

2026-10-08。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。承接[Python 合同与反例](../rdinp-v05-indexed-flow-loss-candidate-v1/README.md)，不是正式协议冻结或网络资格。

`auditIndexedFlowLossBytes(planBuffer, flowBuffer, lossBuffer, expectedPlanSha256, expectedFlowSha256, expectedLossSha256)` 六参数必需；CLI 恰有 planBase64/flowBase64/lossBase64 和对应三个 expected SHA 字段。复用固定独立 Node negotiation-flow、phase-flow、消息 Schema、plan/JSON/JCS 工具；**不启动或调用 Python**。在加载前和每次调用前检查 19 个参考/依赖文件 SHA。

独立实现闭合 loss 对象、每条发送一个严格 boolean、无网络复制的请求发送索引→arrival 次数、responderEgress 顺序→丢包位→原 bytes SHA、所选 response egress 的具体送达位，以及各方向实际发送/不同 attempt/额外同 attempt 次数、最大连续丢包长度和本段界状态。固定组合检查已经限制单个 phase/operation/direction，因此这一输入中的 aggregate/operation/phase 三种子序列相同；没有将此计算推广到混合操作实际捕获。

沿用 Python 输出字段便于完整比较。`originalPhaseLossAudits`、`originalNegotiationFlowAudit` 在 Node 内独立产生，**不是执行原 Python helper 的证明**；其中 Python SHA 是共用合同版本引用。所有 19 项根资格 false，嵌套 capture、验签、时限、资源/硬界等资格也保持原合同 false。

解析防护同 Python 输入大小合同；Node 使用固定严格重复键/UTF-8/安全整数/Unicode scalar/深度解析器。Python JSON 接受的所有数字写法或 Unicode 输入并未证明与 Node 等价，不声称全 JSON 语言互操作性，也没有把大小上限认作 MTU/WCET。

## 新的有限验证

[实际运行](local-run-v1-20261008.json)：7 unit / 19.984829 s / exit 0，failure/error/skip 全部 0。86 个实际 Node 进程调用（76 exit 0、10 CLI exit 2），stdin/stdout/stderr 完整 bytes、SHA、命令、cwd 和退出码全部归档；266 来源 pins 前后相同。

- 51 输入比较：16 成功完整排序 JSON 输出一致（包括所有嵌套 loss/flow）；35 拒绝决定、三个连接门禁、版本/状态与 19 false 字段一致，不比较诊断措辞。
- 33 条上一版普通 bytes 记录（8 接受/25 拒绝）保留；上一版 8 条私有 Python 文件读入漂移不误作普通输入。
- 不同响应 bytes 的两/四阶段重排：每阶段两次不同 attempt，response send 顺序为 arrival [1,0]，drop 位 [false,true]；所选 arrival 1 对应 response egress 0，独立输出逐条绑定相异 bytes SHA。反转 drop 位则拒绝所选事件丢失。
- 9 次同 attempt 实际请求/响应发送，response drops 为 TTFTTFTTF；最大连续丢包为 2，不同 attempt 数为 1，额外发送 8，阶段数据报 18，拒绝/提交分支共 36/72。只是一组有限边界观测，不是有界丢包的穷举或未来硬界证明。
- 两分支 flow/loss JSON 排版变体、8 项附加闭合/位类型负例；19 项加载后私有 fs.readFileSync 漂移、10 项 CLI 错误、6 项直接 API 参数错误明确拒绝。未编辑任何真实依赖文件。

复核脚本不启动 Node，也不运行任何旧单元套件或实验；从保存的 86 个进程 byte journal 复核输出与命令，重新计算 51 个 Python 候选输出，核对特定重排与边界、全部来源及 7 份历史报告。

## 剩余工作

当前仍没有把新 indexed-flow-loss 连接到 trace 时限、签名信任、真实 capture completeness 或 SQLite 资源效果/lease 尾部；未覆盖 pending COMMIT / RECOVERY_REQUIRED，不替换那些旧接口。下一项本地推进是将具体 selected message/event 与 trace 身份/时限合同连接，并保留“提供的时间戳自洽”与“真实时钟资格”之间的区别；资源尾部问题仍依赖 qualified Tcommit 证据，不能从合成参数冻结安全余量。

D7 的新操作域桥接仍停在[负责人决定卡](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md)。D1–D11、真实 D/Rmax/C、正式跨主机资格未取得；D7 v2/v3 仅候选，不是获批冻结。V0.4 单方向初始丢包的勘误继续有效。没有生产 Schema/枚举改动、远端、正式实验、部署、sudo 或 namespace；完整目标未完成。
