# V0.5 单操作阶段三流字节连接 v1

2026-10-08，隔离候选本地接口。`SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`。
不修改原协议、生产 Schema/枚举、B0 inventory 或 D7 registry。它不是前轮尚待决定的 V0.5→D7 正向登记桥接，也不关闭 D1–D11。

## 为什么新增此层

原 [negotiation_message.py](../6g-rdinp-v0.5-reliability-candidate/negotiation_message.py) 的逐到达响应 helper 检查每对消息有效且属于同一 phase，并没有承诺整个列表属于同一 negotiation/operation。新测试构造两个各自结构有效、相同 phase 但不同 negotiationId/intentId/requestId/operationId 的消息对：旧 helper valid=true。该局部 helper 不能独立作为“同一操作每个请求都发出响应”的证据；这是组合使用边界，不冒称旧合同已提供该保证。

原候选已经测试了幂等去重不能静默不回复、同 attempt 额外实际发送也耗数据报预算；本次不重新运行那些历史套件，而组合提供发送/到达/响应发送三流的精确关联。

## 四参数接口与闭合输入

[audit_phase_flow_bytes](phase_flow_link_v1.py) 接收 plan 原始 bytes、flow 原始 bytes、外部 plan SHA256、外部 flow SHA256，四项必填。plan 必须匹配现有固定候选代际；JSON 重排后自己重算 plan SHA 不能批准新代际。原 message auditor、消息 Schema、phase validator、retry validator、JCS 共五项依赖在模块加载及每次审计时核对固定文件 pins；这仍不是运行时执行认证或负责人批准。

flow 为闭合的 `recordVersion/qualificationStatus/sourcePhasePlanSha256/initiatorEgress/arrivalResponseMappings/responderEgress` 对象，各流非空且最多 289 条。消息为规范 Base64、每条最多 128 KiB，整份源 bytes 最多 16 MiB；这些是本候选输入防护上限，不是获批 MTU 或线长。

1. initiatorEgress 为调用方提供的完整请求 bytes 序列；原 helper 检查同一阶段/稳定请求身份、attempt 顺序、幂等重发和原有实际数据报上限。
2. 每条 arrivalResponseMappings 用 sourceEgressIndex 指向发送条目，request bytes 必须精确相同，并有一条结构/逻辑摘要绑定有效的 response。相同请求 bytes 的重复到达保留为不同 arrivalIndex；不压成 distinct attempt。
3. responderEgress 的 sourceArrivalIndex 对每个到达条目恰覆盖一次；其 response bytes 必须与该条映射精确相同。不能用一条记录满足两个重复到达，也不能接受缺项、索引复用、额外发送或 boolean index。

结果保留实际提供的 request egress 条数、到达条数、response egress 条数、distinct attempt、每个事件的 wire SHA 和索引映射。提供端点数据报数为 requestEgressCount+responseEgressCount，并检查原阶段 2*A 预算；不把不同 attempt 数当作实际发送数。原 arrival helper 的 arrivalCount<=A 限制仍保留，未擅自选择网络复制/放大模型。无到达输入不返回空集的资格成功。

wire SHA 只对调用方提供的那份原 bytes 计算，与 response 的 requestPayloadSha256 所绑定的完整已签名逻辑对象 JCS SHA 是不同证据域。即使 pretty JSON 的 pair audit 合法，声称它是另一份发送 bytes 的原样到达/发送仍拒绝；若承载层允许转换，须另给转换合同，不能隐式忽略 bytes 差异。

`flowAuditValid=true` 和 `callerSuppliedThreeStreamBindingValid=true` 只证明提供记录自洽，13 项来源完整性、真实收发、签名、deadline、资源、执行认证、硬时域、完整协议资格、参数冻结和实验许可恒 false。提供列表可漏记或伪造，其哈希链也不能自行认证捕获来源。未运行网络或密码学验证，签名为旧 fixture 占位符。

## 本地证据

[最终运行 v2](local-run-v2-20261008.json)：10 tests / 0.305645 s / exit 0，failure/error/skip 均 0；192 历史与本次来源 pins 前后相同。保存 32 条有明确标签的 flow 向量（7 自洽、25 拒绝），包括 5 项纯受控文件读入漂移负控，不是实际修改文件。

记录 36 次真实原 Python helper 调用：request history 20、arrival mapping 16。观察包装器委托给原函数，不替换其结果；这是同运行时函数调用证据，不是 Node 跨实现对照或 36 个科学样本。保存每份 flow 的完整 Base64/SHA、结果和原调用 journal；正/负例覆盖四种 phase 形状，但不是四阶段协商或已签名网络执行。

[初次运行 v1](local-run-v1-20261008.json) 的 9 / 0.235300 s、27 向量保留。随后添加五项依赖 pins 与漂移负例，两份改变的本次源码均存 [接口原快照](source-snapshots/phase_flow_link_v1-before-dependency-pins.py)、[测试原快照](source-snapshots/test_phase_flow_link_v1-before-dependency-pins.py)；SHA 须与 v1 原记录匹配。两个运行计数不合并，旧协议源码不变。

在本目录运行 `D:\Anaconda3\python.exe -B run_local_phase_flow_v1.py --evidence-output <新的版本化文件名>`，只运行本次有限 unit，独占创建新生成证据，不覆盖旧记录。

完整条件式活性仍依赖 [每有效到达请求及时产生可关联响应的前提](../rdinp-v05-four-stage-conditional-proof-v1-20260925.md)。本审计无时间戳、capture completeness 或已验签来源，因此不能证明这一真实前提，不能把“列表逐条有回复”提升为“端点从不漏回且满足 C”。
[独立操作域选择](../rdinp-v3b0-v05-domain-compatibility-candidate-v1/OWNER-DOMAIN-DECISION-v1-20261008.md) 仍待负责人；原资格状态和最终完整目标均未完成。
