# RDINP V3-B0 relay observed-fault ledger：实现差距审计

状态：只读代码审计 + 本地候选参考模型；不是正式实现、主机试验或资格结论。审计没有修改既有 v2-attempt3 包、已保存证据或服务器文件。

## 结论

当前 V3-B0 资料已给出24种消息的 Schema-derived attempt 字段映射，并在本地 reference model 中校验原始 `observedFaultEvents`；但可审阅的最近一份主机实现仍是历史包 `outputs/rdinp-v3b0-clock-qualification-v2-attempt3/`。该包的 relay 只对 PROBE_REQUEST / PROBE_RESPONSE 做故障注入，其账本和 PCAP 对账使用旧字段 `attempt`，不是当前候选协议的 `messageAttempt` / `responseToAttempt` 映射合同。因此，reference model 的 93/93 本地回归不能被描述为 relay 已遵循新合同；目前尚无可审阅的 V3-B0 relay 实现来产生所需原始 fault-event 证据。

## 只读代码证据

| 文件 | 观察 | 含义 |
|---|---|---|
| `outputs/rdinp-v3b0-clock-qualification-v2-attempt3/common/loss_relay.py`，约第208行 | relay 从 wire JSON 读 `message.get("attempt")`；第258–289行和301–339行分别处理 PROBE_REQUEST / PROBE_RESPONSE；日志是 `RELAY_REQUEST_DECISION` / `RELAY_RESPONSE_DECISION`，记录通用 `attempt` 与 DROP/FORWARD。 | 这是该历史协议的字段/消息分支，不是 v3 消息字段映射。决策日志没有 `attemptField`、`attemptReference`、`faultClass` 或 `logicalOperationId`。 |
| 同上，约第275–283、319–327行 | 两个分支均按预注册 attempt 列表决定 DROP，并记录计划执行的决定。 | 旧逻辑没有一份独立的实际-drop event multiset，再与计划、outcome 三方对账。 |
| `outputs/rdinp-v3b0-clock-qualification-v2-attempt3/common/pcap_evidence.py`，约第215–227行 | PCAP identity tuple 取 `type`、`sequence`、`attempt`、`controlAttempt` 和 payload hash。 | 解析器依赖旧 wire 字段，尚不能对全部24种当前消息类型按 Schema 选择 attempt 字段。 |
| `outputs/rdinp-v3b0-clock-qualification-v2-attempt3/analyze_qualification.py`，约第621–645行 | 分别抽取两类 relay decision，并按固定请求/响应 drop 计数做验收。 | 与新的 planned-drop identity `(trialId, logicalOperationId, messageType, direction, attemptReference)` 不等价，也没有对 `observedFaultEvents` 执行分类多重集对账。 |
| `outputs/rdinp-v3b0-clock-qualification-v2-attempt3/common/plan.py`，约第91–112行 | 计划按 requestDropAttempts / responseDropAttempts 及固定预期数量表示。 | 这是旧 probe 场景专用表达，不能直接承载 transfer chunk 等方向反转的消息对。 |

历史源文件 SHA-256（仅用于识别审计输入）：

- `common/loss_relay.py`: `876b35fe852c42b8b0d11ecab09573591a05f4ef875736c5fff023f405d95807`
- `common/pcap_evidence.py`: `40b28c87da1f7e65f72975dc78fe45ca46f034841f656dfc78a30bdacfe8a9a2`
- `analyze_qualification.py`: `d9a48c1a74211ba8437149a9d12c0c07311b57bf6ddf9acac765681d55942896`
- `common/plan.py`: `03eea394b8c97d5de295d1c189fe686d8d293f54e6595b1de37deb358358a3f9`

## V3 relay 的最小 ledger 事件合同

对每个实际 DROP，单独写一条原始观测行；不能从 plan 或 attempt outcome 生成。建议字段：

```json
{
  "event": "RELAY_FAULT_EVENT",
  "studyRunId": "<run>",
  "attemptOrdinal": 1,
  "planSha256": "<plan digest>",
  "trialId": "<trial>",
  "logicalOperationId": "transfer:<transferId>:chunk:<chunkIndex>",
  "messageType": "B0_TRANSFER_CHUNK",
  "direction": "SERVER_TO_CLIENT",
  "attemptField": "messageAttempt",
  "rawAttemptValue": 3,
  "attemptReference": 3,
  "faultClass": "PLANNED",
  "decision": "DROP",
  "payloadSha256": "<raw UDP payload digest>",
  "payloadBytes": 972
}
```

要点：wire 字段名由当前 `messageType` 的 pinned Schema 查出；方向从 relay 实际 socket ingress 端判定，再与 map 的 direction 核对；`rawAttemptValue` 必须是实际解析出的 plain integer，`attemptReference` 在当前规范化规则下等于该值；`logicalOperationId` 由该消息家族定义的精确业务键构成，不能靠“最近一条消息”推断。

验证时使用三个互相独立的数据源：

1. frozen `plannedDrops` 多重集；
2. relay 原始 `faultClass=PLANNED|UNPLANNED` event 多重集；
3. client/server attempt outcome ledger。

计划与 observed `PLANNED` 必须按完整 fault identity 精确相等；observed events 再与每条 attempt 的 DROP outcome 对齐。额外 `UNPLANNED` 丢包独立计数并纳入方向连续丢失界。缺事件、重复事件、字段名/类型/方向/attempt/class 不一致，或无法绑定逻辑 operation 时，资格失败且该 operation 留在分母。PCAP 对已捕获报文提供 wire evidence；PCAP 中“没看到包”本身不能替代 relay 的 drop event 证明。

## 下一实施门

正式候选 runner 进入 Windows/服务器前，须在一份新的、独立版本化的实现包中完成：

1. 所有24种消息用 Schema/map 驱动解析；至少覆盖 client→server、server→client 和 chunk/ACK 方向反转；
2. relay 原始事件 schema、hash-chain ledger 和计划/实际/outcome 三方独立 validator；
3. PCAP、relay event、两端发送账本按完整 identity 多重集 join，重复不能被 set projection 隐藏；
4. positive/negative fixtures：错误 attempt 字段、错误 wire direction、错误 messageType、跨 operation、缺失/重复/误分类事件都须 fail closed；
5. 运行前先用离线 fixture 和 loopback harness 验证，不调用 sudo、不触碰历史正式证据；确认新包 hash 与目录门禁后，才由用户分别协调服务器和 Windows 的人工预检。

当前研究状态仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。本审计没有运行任何服务器命令、sudo、network namespace、relay、端点或正式矩阵。
