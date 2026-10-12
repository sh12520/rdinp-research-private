# RDINP V3-B0.1：冻结前一致性审计

日期：2026-09-23  
状态：本地设计审计及固定向量/结构/语义检查；未运行 V3 协议端点、Linux 服务器运行时或正式远程实验；V3 参数未冻结。

本文是 V3 接口和预注册草案的审计记录。V2 文件、归档和既有 V3-B 预注册均保持原样。

待研究负责人确认的协议语义、主张层级、统计参数和决策依赖已集中登记于 `outputs/rdinp-v3b0-freeze-decision-register-v1-20260924.md`。该表为非绑定候选，所有条目仍是开放项；它不构成参数选择、冻结审批或运行授权。

**新增独立计时冻结阻塞：本机执行/调度余量没有可辩护的上界。** 只读核对 Day55 的22个清单文件哈希并从176条原始JSONL记录复算后，结果与两份保存摘要一致：安全不变量176/176，但精确预期结局168/176；最大观察到的发送回调抖动46.515 ms、最终守卫分发抖动76.850 ms，确定性计时门禁仍为`BLOCKED_LOCAL_SCHEDULER_BOUND`。V3-B0候选MID freshness仅有54.8255 ms的准入余量；在同一整数漂移公式下，可额外加入的最大单次年龄reserve为54.820017 ms，再多1 ns即失败。Day55与V3-B0在运行时、协议、网络和定时语义上不同，其有限样本最大值不是V3-B0的执行上界，不能直接代入、相加或充当证明；它只足以否定“仅凭80-ms候选RTO和抽象loss-word模型就已证明确定性运行”的推断。必须将本机执行/年龄门禁、overrun失败语义及reserve来源分别预注册；若无法建立目标host profile的可辩护上界，资格主张应收窄为该host profile下的条件符合性。host-run evidence候选Schema现能区分`LOCAL_SCHEDULER_OVERRUN`、`OBSERVATION_WINDOW_MISSED`和`CLIENT_VALIDATION_FAILED`，并通过10/10合成Schema/语义交叉检查；这关闭的是证据编码缺口，不是调度上界，也不是host runner证据。复算程序与机器快照见`outputs/reconcile_rdinp_day55_scheduler_with_v3b0_freshness.py`及`outputs/rdinp-day55-v3b0-scheduler-freshness-reconciliation-20260923.json`；host-evidence交叉检查见`outputs/rdinp-v3b0-clock-qualification-v3-host-evidence-schema-semantic-crosscheck-v4-20260923.json`；完整解释见`outputs/rdinp-v3b0-day55-scheduler-sensitivity-audit.md`。

**当前最高优先级冻结阻塞：** PROBE same-attempt 不同字节冲突现已在本地模型中锁存 `TRIAL_INVALID`、拒绝后续重放并导致 modeled TRIAL_FINISH 拒绝；但当前 completion Schema 的拒绝原因枚举没有 `PROBE_ATTEMPT_CONTENT_COLLISION`，PROBE Schema 也没有 peer-visible reject。非绑定分析现倾向复用 `B0_TRIAL_FINISH_ACK` 返回冲突原因（除非需求明确要求立即通知），但“仅保证双方本地有界终止”还是“双方确认同一拒绝原因”仍须需求负责人确认。还须定义终态ACK后的迟到包不得改写终态及其证据处理。独立 PROBE 模型没有持久化 FINISH latch；新增的6例组合模型提出了“终态ACK不改写、矛盾迟到证据使资格包失败”的候选处理，但尚非冻结规则。候选信封尺寸/重试预算盘点见 `outputs/rdinp-v3b0-clock-qualification-v3-collision-terminal-options-v1-20260923.json`；6例组合模型见 `outputs/rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v1-20260923.json`；纯内存候选Schema复核见 `outputs/rdinp-v3b0-clock-qualification-v3-collision-candidate-schema-check-v2-20260923.json`（10/10）。这些都不是 endpoint 资格或协议冻结。正式改动前要冻结所选语义、重试/截止时间/终态，再重做生产 Schema、wire/CJSON 向量。V2到V3只读差异和选项分析见 `outputs/rdinp-v3b0-probe-attempt-implementation-audit.md`。在这一语义决定前，不创建/运行新的正式远程资格包。

### 2026-09-23 PROBE fresh-anchor 重试模型更新

**当前版本：v4（v1–v3结果保留作历史）。** 模型通过10/10 focused semantic cases；改变同一 attempt 的原始字节会锁存 trial-invalid、拒绝后续重放，并导致 modeled TRIAL_FINISH 拒绝。它继续区分跨 attempt 摘要错配（`RESPONSE_ATTEMPT_MISMATCH`）与未知摘要（`EVIDENCE_DIGEST_MISMATCH`），并覆盖 attempt 2 已发出后才抵达的 attempt 1 响应仍使用原始锚点。B=2/A=9 的10,812条合法双向丢包轨迹全部成功，A=8保留1条未完成轨迹。当前快照 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-model-result-v4-20260923.json`，SHA-256 `d0200b2b1eab67f4a57c4f1fb2dac08b47c86bced5a3325330db659821bc703c`，checker SHA-256 `4d0c1610486cdff5280e9e607837480285108ebcd4d0864e43c2dedf77059548`。

生成报文的 Draft 2020-12 Schema 复核通过11/11（4个正例、7个负例），当前快照 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-schema-check-v4-20260923.json`，SHA-256 `cd8d9fa48b0206ed138e906d8718506a633beda113e0953cf2fe25a4f2a15b3e`；checker SHA-256 `83546ab3fa5d519f211eca9cd84a89fb404e067871fbf15de78086181a021f8a`。当前 completion schema 没有 `PROBE_ATTEMPT_CONTENT_COLLISION`，故语义锁存与 peer-visible terminal reason 尚未对齐。仍是参考模型与本地 schema 实例检查，不是双端实现、实际网络或正式资格结果。

- 新增 `outputs/verify_rdinp_v3b0_probe_attempt_model.py`：以候选 profile 的 `maxAttempts=9`、`rtoNs=80,000,000` 和既有 `BURST_BOUND=2` 为输入，逐 attempt 产生新的客户端 wall/monotonic 锚点；同一 `messageAttempt` 的重传必须与原始字节一致，服务端按完整 identity+sequence+attempt 缓存首个响应，变锚点碰撞 fail closed。客户端必须校验响应完整身份、序号、`responseToAttempt` 与原请求摘要，并对绝对 deadline 采用严格小于判定。
- 8/8 focused semantic cases 通过。独立枚举 A=1..9 的请求/响应有界连续丢包词；A=9 得到 10,812 条合法组合，10,812 条均构成与对应 attempt 锚点一致的样本，未完成 0 条；A=8 保留 1 条未完成合法组合。
- 快照：`outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-model-result-v1-20260923.json`，SHA-256 `fa7eb767692c6e44b7d6282d1b07b9af5dd61674be60d23a111b9cb9b2e7425f`；checker SHA-256 `3e30290cc714e64afdedd53141fe0d7e735b095439e33cb4e923080e483d674f`。候选 profile 和 retry-model input SHA-256 分别为 `fbe10edb6eaa9fb646413b7ba041f66481b54746ead1ac5bf9fbdbc95a0b33c6`、`ef035cfcbef7d329de5cb7bee3290bcefb95459d72b3eb2ea05e52a2db13bb65`。
- 边界：这是单序号、离散丢包词和理想“有效请求/响应在2ms内返回”条件下的参考模型，不是实际 UDP 定时器、生产端点、磁盘持久缓存、进程重启、PCAP 或任意无线链路保证。实际试验尚未重跑；V2 Attempt 3 分片失败证据不变。
- PROBE 报文另外由 `outputs/validate_rdinp_v3b0_probe_attempt_schema.py` 对现有 START/PROBE Schema 执行正反实例检查：4/4个生成的请求/响应实例有效；未知属性、缺锚点、非规范十进制时间戳、越界或布尔 attempt、越界 `responseToAttempt` 与响应未知属性共7/7被拒绝。结果快照 `outputs/rdinp-v3b0-clock-qualification-v3-probe-attempt-schema-check-v1-20260923.json` 的 SHA-256 为 `669b95a42df944c63a5730e366c9b45a37d201f08d398f729b7e8a05a3dd163c`；校验器 SHA-256 `83546ab3fa5d519f211eca9cd84a89fb404e067871fbf15de78086181a021f8a`；PROBE Schema SHA-256 `93b0f4bbe408e0ff9f9a032039be219ca79581aea578cc68a63fcc681f3f766b`。这是本地 wire-shaped fixture 校验，不代表双端序列化实现或运行时 `sendto` 测量。

### 2026-09-23 trial/matrix FINISH 本地语义模型更新

- 新增 `outputs/verify_rdinp_v3b0_finish_semantics.py`，对 synthetic trial/matrix FINISH 语义、集合门禁、计划/候选绑定和进程生命周期内的幂等重放执行正反例检查：trial 12/12、matrix 9/9；另外 12 个合法/非法 wire-shaped 请求与 ACK 由 Draft 2020-12 Schema 实例校验通过/拒绝，全部通过。覆盖四个检查点与三次 lifecycle RPC 的区分、activation ISSUE 记录、精确 probe/trial 集合、相同请求 ID 同语义重放、同 ID 改内容、终态后第二个 FINISH ID，以及不完整/重复/错序身份、计划摘要和 ACK 条件组合。
- 最新可复核快照：`outputs/rdinp-v3b0-clock-qualification-v3-finish-semantics-check-v2-20260923.json`，SHA-256 `8567d5149120de68db3767e4210cd546b3ea6c13d55bd339e713bf6cd955a7e7`。输入 control/completion Schema SHA-256 分别为 `72e97243a0a21c1925ba266aa1931fd77591aa753a79d949c88a815d8ccc9697` / `6a238067a8e250cd3079a484e0f2ddb03850314259f5f3b88b259a03aa13a0e8`；checker SHA-256 为 `f8df451d47e662b63c1c8affec36314ce4539b1c2028b8aa3d110a890208b4f7`。v1 semantic-only snapshot remains preserved as history.
- 严格边界：这是合成身份/状态模型及Schema实例测试，不运行生产服务器 cache/ledger；FINISH latch 只证明进程存活期间的模型不变性，不证明持久化或崩溃重启重放；本地错误类别尚未与生产 endpoint 的精确 reason-code 映射绑定。因此它不构成 V3 endpoint 实现验证、正式资格结果或参数冻结。

### 2026-09-23 FINISH SQLite 持久化边界模型更新

- 新增 `outputs/verify_rdinp_v3b0_finish_durable_replay.py`，使用自动清理的临时 SQLite 文件检查 FINISH 终态写入、事务边界和 close/reopen replay：8/8 cases 通过。覆盖“提交后、ACK发送前崩溃”恢复缓存终态；同请求ID改语义与终态后第二ID拒绝；拒绝终态持久重放；提交前异常回滚后由重试重新评估并仅留下一个终态行；非法 boolean `messageAttempt` 不写行；`PRAGMA integrity_check=ok`。
- 可复核结果：`outputs/rdinp-v3b0-clock-qualification-v3-finish-durable-replay-check-v1-20260923.json`，SHA-256 `e259ca60f7a4377df4e0e9cf4483d8f1c487a2947a31fc245b817e4a74d5c0be`；checker SHA-256 `7481a9bc1d732fa5f5c207cd11585a8b7f51d1edf214498ee92dc8acad0532a8`。
- 这只是本地 reference store 与确定性异常点，不是服务器数据库、操作系统进程终止或断电恢复。正式实现仍需把 terminal record 与语义副作用同事务化或保证副作用幂等，并实测真实 ACK 发送顺序、并发写、数据库恢复及磁盘持久性。

### 2026-09-23 host-evidence Schema/语义交叉检查可复现化

- 新增 `outputs/crosscheck_rdinp_v3b0_host_evidence_schema.py`，复用 synthetic host-evidence semantic fixtures，并使用 workspace-local `jsonschema==4.26.0` Draft 2020-12 engine 校验同一批实例：6/6 cases 通过；其中成功/失败与“计数矛盾”3例结构合法，计数矛盾在语义层被拒绝；额外属性、非法十进制纳秒和未知 eventType 三个负例被 Schema 拒绝。
- 可复核快照：`outputs/rdinp-v3b0-clock-qualification-v3-host-evidence-schema-semantic-crosscheck-v2-20260923.json`，SHA-256 `788378f981ad9c2b8bf81516070a7684589abd3773e38b172d848a0ec829fe3f`；checker SHA-256 `0e45132c7e32629c582dde797ddf2ae569a1afd3cb9d023b194dcbcd13a42180`。
- 这让既有手工交叉检查可一键复跑，但仍仅使用合成事件；实际 server/client/relay PID、tcpdump完整分片、namespace清理及真实runner输出尚未验证。

### 2026-09-23 已保存 lifecycle oracle 的独立整数复算

- 新增 `outputs/recompute_rdinp_v3b0_saved_lifecycle_oracle.py`，不导入 V2 的 `clock_math.py`，只读加载三张已归档 V2 candidate certificate、client observation anchors、冻结 plan 与其保存的 full decision，独立计算双端各自的 monotonic age/remaining validity、ceiling drift、expanded offset interval、wall/monotonic residual 和 compact decision code。
- 结果为 3/3 trials、12/12 observations 完整决策字段匹配、12/12 frozen-plan flags/outcome 匹配：`outputs/rdinp-v3b0-clock-qualification-v3-independent-saved-oracle-check-v1-20260923.json`，SHA-256 `1b8c9121447f2a823993c813319116afadb9206bdb4a80a2409fbde278aea737`；checker SHA-256 `a5d7bc8f7d28bbdb82028a8e132ee31f90ff66901cb637a7d509548f9f0c2adf`。
- 这是一份独立编写的本地复算器对历史记录做一致性核验，不是重新运行实验或原oracle，也未运行V3端点。它只覆盖保存的有效候选证书/时间记录，不包含全部恶意输入的reason-path；候选证书原始evidence digest也未在此脚本中从原始PCAP/全事件重建。Linux/Windows端点仍须共用这些golden cases并独立重算，V3 ACK/runtime/network资格仍未形成。

### 2026-09-23 实际观察窗口候选更新（优先于下文旧算术快照）

- 新增`outputs/rdinp-v3b0-clock-qualification-v3-observation-windows-draft.md`：MID/PRE_EXPIRY/POST_EXPIRY的client operation-start age窗分别为1,000–1,025/7,000–7,025/11,000–11,025ms；另记录send intent。窗口以首个`sendto`成功返回为RTO/deadline起点；server决策年龄按双端本地monotonic anchors、激活sendto返回延迟、A×RTO和rho漂移传播，不跨机相减时钟。
- 在候选窗口J=25ms、RTO=80ms、A=9、rho=100,000ppb和200-ms guard下，MID最坏server age=1,745.1745ms，guard后剩余8,054.8255ms，准入余量54.8255ms。仅按该公式的最大整数RTO降为86ms（余量仅0.8201ms），87ms首先失败；80ms仍只是候选。
- 把激活sendto返回延迟上限25ms也纳入anchor差后，POST_EXPIRY server最小age为10,253.9ms，超过证书有效期+200-ms expiry guard 53.9ms；client completion上界为11,745ms，server age upper rounded为11,747ms。
- 新增`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-20260923.json`和对应Python参考判定器；11个合成边界向量本地通过，覆盖含端点的窗口边界、超窗1ns、deadline恰等、单机时钟倒退和server-age envelope；带case IDs/profile/input hashes的结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-gate-vectors-result-v2-20260923.json`。它们仅验证参考谓词，不是Linux/Windows端点测试。
- 新增闭合主机本地年龄证据Schema与配对语义验证器：2个合法角色样例、9个Schema负例、5个合法client/server对（MID/PRE/POST、有界重试、以及attempt-9在固定deadline前以小于完整RTO余量成功）、17个配对语义负例均通过；最新结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v8-20260923.json`，已记录Schema、参考向量和验证器源码的SHA-256及共享候选profile。验证器检查计划目标年龄、actual sendto/per-attempt/global deadline、年龄传播区间、阶段策略、完整身份关联、客户端wall/monotonic重试锚点固定、每主机2-ms wall/monotonic年龄差、ACK锚点、服务端重放决策不变及responseToAttempt关联；它不再要求每次attempt都剩完整RTO。仍未注册 D/Rmax运行时上界，也未验证Linux/Windows端点实际发出的账本。
- 生命周期阶段边界已收敛：试验仍有四个有序年龄检查点`ISSUE→MID→PRE_EXPIRY→POST_EXPIRY`，但ISSUE由CANDIDATE_ACTIVATE/ACK及两端签发记录证明，不是`B0_LIFECYCLE_OBSERVE` RPC；生命周期Schema现只接受后三个 observationId，`B0_TRIAL_FINISH` 仍列出四个检查点，而 accepted ACK 的`observedLifecycleEvaluations`必须为3。更新后的35个最大线长实例经Python Draft 2020-12及Windows PowerShell CJSON复算通过，最大972 bytes；ISSUE-as-lifecycle与4次lifecycle-count负例均拒绝。向量/结果见`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors-v2-20260923.json`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-schema-validation-result-v3-20260923.json`和`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-cross-runtime-check-result-v3-20260923.json`。这修复的是规范内部一致性，不是Linux/Windows端点实现测试。
- trial候选上界更新为174,865ms（190,000ms deadline余15,135ms）；candidate state retention下界更新为57,747ms（60,000ms候选余2,253ms）。证据TTL/下载TTL候选仍为62,000/42,000ms。
- 算术结果：`outputs/rdinp-v3b0-clock-qualification-v3-observation-window-model-result-v3-20260923.json`，9/9候选算术门禁通过。所有内容仍是模型输出；未测试endpoint、服务器运行时、真实sendto长度或实际漂移。本文下面尚未逐项重写的旧算术仅作为历史过程，不能覆盖本段新值。

### 2026-09-23 本地最大报文向量验证更新

- 24 种 UDP 报文的 35 个最大字段实例已经由 Draft 2020-12 validator 对 9 份报文 Schema 逐一校验：35/35 有效。另对每个实例分别注入未知属性、移除必需 `type`，70/70 个变体均被拒绝；逐类最大字节数与账本相符。
- 最大线长向量已由 Python 3.14.4 与 Windows PowerShell 5.1.26100.6899 独立生成/规范化复算，所有 35 个 CJSON 字符串、UTF-8 长度及 SHA-256 一致；24 类最大值均与 ledger 一致。最大为 `B0_TRANSFER_CHUNK=972` bytes，低于 1,000-byte UDP payload cap。
- 可复核工件：`outputs/validate_rdinp_v3b0_wire_bound_vectors.py`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-max-vectors.json`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-schema-validation-result-20260923.json`、`outputs/Verify-RdinpV3B0-WireBoundVectors.ps1`、`outputs/rdinp-v3b0-clock-qualification-v3-wire-bound-cross-runtime-check-result-20260923.json`。
- SHA-256：validator=`636f87dfe343ff9b2c28326a87f2f5fd9037471d05e51191b757a4863c1345bc`；schema report=`ff0b7f6c2f9437bb1db7f1218cc6f82a73b4c6af870d1b29beb91296bf4d5b8d`；vectors=`17db4869dbb65fb24cbaf85d07c8df3b8130a112a5823117434fc628f3d29d4b`。
- 这只是 draft Schema 与固定向量的本地验证，不代表所有合法 JSON 实例、Linux/Python 服务器运行时、生产端点的 `sendto` 长度、真实网络路径或 V3-B0 qualification 已通过。仍需端点内运行长度断言、服务器运行时复算及覆盖非首 IP 分片的抓包证据。此更新取代本文较早的“尚未 Draft 验证/尚未 PowerShell 比对”状态描述。
- 重试/幂等子模型也已完成有限穷举：A=1..9 的有界丢失组合、974,724种请求到达次序、986,409种ACK到达次序、重复和语义冲突、未发attempt相关性及绝对截止边界均通过。模型与结果为 `outputs/rdinp-v3b0-retry-idempotency-model.py` 和 `outputs/rdinp-v3b0-clock-qualification-v3-retry-idempotency-model-result-20260923.json`；SHA-256 分别为 `ef035cfcbef7d329de5cb7bee3290bcefb95459d72b3eb2ea05e52a2db13bb65` 和 `80ff10bd7fe6c537c5cb5ce73ffc4be6083fd8c91850e5c72f0ba3cda7147dbb`。这只检查抽象的单个幂等 stop-and-wait operation；PROBE fresh-anchor 语义、跨阶段组合、进程崩溃/恢复和真实实现仍未建模或验证。
- 为验证实际 Linux server Python 的固定向量序列化，另行准备无第三方依赖的运行包 `outputs/rdinp-v3b0-server-runtime-vector-check-20260923.tar.gz`（8,553 bytes；SHA-256 `7c9d34e4203d441edb01a1dd53e9a02f69ff46203c5c6363a6f50a4626c6afd3`）。当前尚未上传或在服务器运行，不得标记为远端通过。

### 本轮后续一致性修订（2026-09-23）

- 重试接口统一为外层 `messageAttempt` / 响应 `responseToAttempt`，并定义本机 monotonic 固定操作 deadline、迟到 ACK、幂等缓存和终态边界；加入 `B0_CANDIDATE_GET_ACK`。
- 因 `messageAttempt` 字段增长，按最长合法 CHUNK JSON 信封重新核算：采用 512-byte raw chunk / 16 chunks，最坏负载 972 bytes，保留 28 bytes 余量；此前 536-byte 提案不再使用。
- 将 80-ms lifecycle MID 最晚 server decision age 从1,640ms修正为1,720ms，并在后续把相对 monotonic drift纳入上界：1,720.172ms（保守取整1,721ms）；不含观察发送抖动时200-ms guard后 admission margin为79.828ms。加入J=25ms窗口后采用新值1,745.1745ms / 54.8255ms。
- `candidateStateRetentionMs` 明确从服务器接受 COMMIT 起算，含 COMMIT/RESULT 往返；先前56,920ms下界已由双端anchor和post-expiry重排 supersede；J=25ms窗口下当前候选下界为57,747ms，60,000ms候选余2,253ms。
- 新增可复现的 B=2 directional loss-word 枚举器及机器可读结果：A=8 的3,930种合法组合中有1个失败，A=9 的10,812种组合全部成功；TTL、trial/matrix deadline 现由组件数和预算常量组合推导，而非手填 trial 前置阶段合计。
- 新增范围界限：B/RTO 假设内可以主张共同语义终态；越界且终止消息未确认时只能报告本地 `PEER_OUTCOME_UNCONFIRMED`，不能声称全局共识。
- 以上仅为设计和算术修订；model 输出 `DRAFT_MODEL_ONLY_NOT_IMPLEMENTED_NOT_TESTED_NOT_FROZEN`。该枚举只覆盖单个 stop-and-wait 操作，不是完整协议状态机、实现测试或网络实验。本轮未运行实现测试、修改 V2 证据、部署包或远程实验。

### 本轮继续修订：偏移 oracle 与时限表对齐（2026-09-23）

- 预注册 §5 旧候选排程曾为：截至 `CANDIDATE_PREPARED` 159,870ms；POST_EXPIRY@11,000ms、client completion age上界11,720ms；加入25-ms实际发送窗后该段更新为11,745ms，trial上界174,865ms，190,000-ms deadline算术余量15,135ms。新值仍是草案算术，不是运行时测量或资格结论。
- ISSUE为激活两端本地记录，MID/PRE_EXPIRY/POST_EXPIRY候选目标年龄为1,000/7,000/11,000ms；新窗口约束operation-start并分别允许最多25ms延后，同时另记send intent。旧POST_EXPIRY=10,200ms因server anchor相对client intent anchor最多晚745ms，不能保证服务器在决策时已到期；其保守server age仅9,453.98ms。纳入`rho=100,000 ppb`后，11,000ms目标下最小server age为10,253.9ms，超过10,000ms expiry与200-ms确认guard共53.9ms。加入25-ms MID发送窗后，80-ms RTO与200-ms freshness guard的admission余量为54.8255ms；仍未证明RTO、漂移或OS调度，因此80ms不得冻结。
- 新增机器可读 `outputs/rdinp-v3b0-clock-qualification-v3-clock-oracle-vectors.json`，包括有效双样本交集、单样本空区间、负发行年龄、墙钟/单调偏差超限和聚合交集为空。接口与预注册要求 ns 用十进制字符串无损解析、整数 ceiling drift 及 client/server/verifier 三方逐字段一致。该文件是未来实现的 golden-vector 输入，不是当前测试结果。
- 只读算术核对已逐字段复算 5 个 clock-oracle case，request/response/sample 区间、两样本 at-issue 交集、负年龄、wall-monotonic residual、空聚合交集和 expiry allowance 均与 JSON 预期一致（mismatches=0）。这是检查样例算术，不是 Python/PowerShell 协议实现测试。
- 新增闭合的单条 `clock-sample-record` JSON Schema 和 compact `B0_FINALIZE_SAMPLE` envelope schema，明确区分 probe `attempt` 与外层 transport `messageAttempt`，并将 ns 保留为最多20位十进制字符串；样本消息身份由已接受 BEGIN transfer descriptor 绑定。字段最大值的本地候选序列化长度是842 bytes，尚非 Python/PowerShell 双实现结果，也非运行证据。
- 固定候选 `RDINP-CJSON-1` wire bytes 规则（键排序、紧凑 JSON、ASCII 字符、整数无浮点、无 BOM/尾换行），新增 sampleVector、planIdentity、single-sample 和 finalize-message 四个 golden vectors。四个向量的 UTF-8 字节长度与 SHA-256 已由本机 Python 3.14.4 和 Windows PowerShell 5.1.26100.6899 独立复算并一致；详细输入摘要见 `outputs/rdinp-v3b0-clock-qualification-v3-python-cjson-check-result-20260923.json` 和 `outputs/rdinp-v3b0-clock-qualification-v3-powershell-cjson-check-result-20260923.json`。
- 本地只验证了标准库 canonicalizer 与固定 ASCII 向量；尚未在 Linux 服务器 Python 运行时、生产端点 serializer 或最大字段消息上验证，也未运行时断言 `sendto` 长度。仍需将夹具落实为两个端点及 verifier 的自动化实现测试，并为生命周期目标年龄冻结经实测支持的 guard/window。

### 本地归档复核与预算快照同步（2026-09-23）

- 对本地失败归档 `rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz` 重新校验 SHA-256：`1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`。只在内存中解析 tar member；未解包、改写或删除原证据。
- PCAP 为143,458 bytes、204 records、DLT_LINUX_SLL；6个IPv4 records为MF=1首片，未含非首片。UDP declared length分别为client→server 14,413/14,429/14,433 bytes和server→client 2,948/2,972/2,978 bytes；响应首片显示内嵌`candidateCertificate`。204/204 captured与0 dropped不能证明UDP数据报完整；UDP端口BPF可能排除无端口头的非首片。
- 重新运行两个纯算术模型（不是实现测试或实验），并与机器可读结果快照核对10项：loss-word枚举、RTO漂移门限、生命周期年龄边界、TTL/trial/matrix预算和842/972-byte候选线长全部一致（mismatches=0）。5个时钟oracle向量独立整数复算mismatches=0；样本/消息canonical golden bytes、长度和摘要相符。
- 同步修正过期快照：无send-window条件时RTO=88 ms曾是最大整数候选；加入J=25ms后最大整数候选为86ms、87ms首个失败；POST_EXPIRY由10,200改为11,000 ms；candidate-state-retention下界57,747 ms；trial bound 174,865 ms。它们仍依赖未实测的rho、RTO和处理/调度guard。
- 新增闭合 `B0_TRANSFER_CHUNK` Schema 草案，并复核512 raw bytes→684 base64 chars→972-byte CJSON envelope；sample+envelope仍为842 bytes。两者只完成最大wire-size候选，不替代其他消息的Schema和最坏线长证明。
- 新增 finalize/candidate 控制面10种消息、SAMPLE/CHUNK请求与ACK，以及 START/challenge/PROBE 四种消息的闭合 Schema；机器可读线长估算先覆盖18种类型。START_ACK和PROBE_RESPONSE首次估算分别为1,148和1,002 bytes，已改为 descriptor/request-digest 关联的紧凑形状；在将 PROBE 单计数器定为 `messageAttempt` 后，最新候选分别为559和896 bytes，且同尝试同 bytes、每个新尝试使用新时间锚点。既有表最大为 `B0_TRANSFER_CHUNK=972` bytes。最长既有拒绝 reason 下最大 ACK 为808 bytes。尺寸账本保存在 `outputs/rdinp-v3b0-clock-qualification-v3-wire-size-estimates.json`。
- 新增闭合 lifecycle request/ACK Schema 草案：`B0_LIFECYCLE_OBSERVE` 候选最大829 bytes；紧凑 `B0_LIFECYCLE_ACK` accepted/rejected 最大分别452/290 bytes。ACK 回传 server wall/monotonic decision anchors、两个结果标志和五值 `decisionCode`，不携带长 diagnostic arrays；client/verifier 需要用证书和双方时间锚点重算完整 oracle。新增本地可执行投影检查后，六个抽象正例、两个 fail-closed 负例通过；它把 V2 Attempt 3 的12个已保存完整 oracle decision 映射为 V3 `decisionCode`，均与 plan 的 flags/primary reason 一致。结果是兼容性检查，不是重跑 V2 oracle、V3 client/server 实现测试或资格结论；端侧完整 oracle 重算和幂等行为仍未证明。
- 生命周期 schema 接入后的中间尺寸检查覆盖20 types、154 refs resolved、mismatches=0；该检查已被下方加入完成消息后的24类型复算更新。
- 新增 trial/matrix completion 四种 UDP 消息的闭合 Schema 草案，并扩展最大值计算器支持 `maxItems`/`uniqueItems`/`prefixItems` 数组；trial-finish request/ACK候选为849/324 bytes，matrix-finish request/ACK为685/398 bytes。当前24 types、183 refs resolved、recomputation mismatches=0，最大候选仍972 bytes (`B0_TRANSFER_CHUNK`，1000-byte cap)。数组最大值构造属于本地单端 CJSON 算术，不证明 JSON Schema/语义顺序、跨实现字节或运行时长度。
- 新增本机 host-run evidence Schema 草案，覆盖端口门禁、namespace 进入/退出、tcpdump launcher 与实际 PID、capture filter/profile、bounded drain、client/server/relay 退出与 host 终态；将其作为本地事件而非 UDP 类型。历史 v1 的 fragment-safe 布尔声明已在 2026-09-24 的候选 v2 中替换；当时的结构、hash-chain与跨事件 HOST_SUCCESS verifier 后续补齐，但过滤器目标机编译及实际 argv 观察仍未完成。
- 只读严格 JSON 解析覆盖13份相关 schema/ledger/vector 文件，重复键=0；对全部 Schema 做本地 `$ref` 目标解析共236处，均解析成功。此检查不等价于 Draft 2020-12 meta-schema/instance validation。
- 新增 START `planIdentitySha256` golden vector，预像343 bytes、SHA-256=`44118f6f4815f8bc365e0e6d840ccd00e7ecd31018e9fadfbf3d918ce54f3206`；本机 Python 3.14.4 与 Windows PowerShell 5.1.26100.6899 均重算一致，Linux 服务器运行时仍未复算。
- 首次按全身份和双端锚点构造的完整 `B0_CANDIDATE_ACTIVATE_ACK` 估算为1,058 bytes，超过1,000-byte门限。现改为只回显 `candidateTransferId`、`responseToAttempt`、四个发行时间锚点及候选证书摘要的 descriptor-bound 紧凑 ACK，候选最大493 bytes；完整身份依赖当前run/trial下唯一被接受的候选描述符和幂等激活记录关联。该尺寸与语义仍是草案，须在实现中验证无歧义匹配。
- B5 仍未关闭：24种已识别 UDP 消息现有闭合 Schema 与本地线长估算草案；生命周期decisionCode 已有独立V2历史数据复算（12/12）但V3端点完整oracle仍未实现。trial/matrix FINISH 的synthetic语义与Schema实例检查已通过，另有SQLite close/reopen reference model；生产endpoint集合门禁、reason-code映射及durable cache/ledger仍未验证。host-run process-control evidence Schema/semantic交叉检查现已可复跑，合成成功/失败/计数矛盾与三个Schema负例均通过；但实际host-run输出、真实进程与PCAP尚未验证。PROBE 单一 `messageAttempt` 仍须有限状态模型核实 A=9/RTO、fresh-anchor 与同尝试重复幂等语义。固定 CJSON vectors 已在本机 Python/PowerShell 比对，但服务器运行时、生产端点序列化及 `sendto` 长度未验证；24类型账本仍只是字段上限下的 Python CJSON 构造结果。
- 明确wire-size冻结门禁：所有direction/type均须闭合Schema和最坏线长；旧UDP端口capture filter不能单独证明无非首分片。
- 本轮只读/纯算术核对及文档修改；未运行项目测试、未修改V2归档/证据、未部署或启动远程实验。

## 1. 需要先处理的五个门禁

### B1. 证据/候选 transfer TTL 短于合法的重试序列

V3 接口草案原先把 transfer TTL 写为 12,000 ms。以候选参数 `B=2, A=9, RTO=250 ms` 计算，一个 logical request/response 最坏预算是 `9×250=2,250 ms`。样本上传须经历 BEGIN、25 个 stop-and-wait SAMPLE、COMMIT；所需下界为：

```text
2,250 + 25×2,250 + 2,250 = 60,750 ms
```

候选下载须经历 GET、最多 16 个 stop-and-wait CHUNK/ACK、RECEIVED；所需下界为：

```text
2,250 + 16×2,250 + 2,250 = 40,500 ms
```

所以 12 秒 TTL 会在合法 attempt/deadline 序列完成前清掉传输状态。候选下限是：evidence upload transfer 62,000 ms、从 GET 接受起算的 candidate download transfer 42,000 ms（各含 1 秒处理/调度余量）。此外，候选 transfer 结束后还要保留 blueprint、激活后的证书状态和 lifecycle/trial ledger 至 B0_TRIAL_FINISH。加入25-ms生命周期发送窗后，从服务端接受 COMMIT 起的候选状态保留期下界为 `2,250 + 40,500 + 11,747 + 2,250 + 1,000 = 57,747 ms`；候选 `candidateStateRetentionMs=60,000` 算术余量为 2,253 ms。该预算假设候选本地校验及激活前处理、FINISH 后清理等非网络工作共用的处理/调度余量不超过 1,000 ms；此项尚待实现测量和明确分配。该 retention 不是42秒 candidate-transfer TTL 的别名。冻结值仍须与实际 TTL 起点、释放时点、清理周期和 phase deadline 对齐。

### B2. 十秒证书有效期与候选分块下载存在冲突

既有 V3-B 契约固定 `certificateValidity=10 s`，并要求 V3-B trial start 至少剩余 `8 s`；V3-B0计划有四个有序年龄检查点`ISSUE`、`MID`、`PRE_EXPIRY`、`POST_EXPIRY`。其中ISSUE由激活过程的双端签发锚点建立；后三个才是生命周期观察RPC。V3分块草案允许候选对象最多16块，按每块2.25秒计算，仅下载最坏预算已达36秒。若服务器在COMMIT时就开始10秒证书计时，完全合法的B=2轨迹可能在客户端收齐候选证书前就使其过期，因而不能产生预期的首次`ISSUE`接受状态。

这不是把 trial deadline 从 15 秒增至 190 秒就能解决的问题：trial 可以在 190 秒内有界结束，但“在 deadline 内结束”不等于“交付时仍有至少 8 秒证书有效期”。

**优先评估的接口修订（候选，不冻结）：** 分离 `candidate blueprint` 和有效期开始计时的 certificate：

1. COMMIT 后生成不带 `issued*`/`expires*` 的候选材料，按块下载、校验；此时不创建可供 V3-B 消费的证书。
2. 客户端完整校验后发送 `B0_CANDIDATE_ACTIVATE`，携带客户端 wall/monotonic 发行锚点和材料摘要；服务器以本机 wall/monotonic 接收时间为对应锚点，返回幂等 `B0_CANDIDATE_ACTIVATE_ACK`。
3. 双端由预注册的同一材料、身份和双端锚点确定性构造候选证书。激活 RPC 的完整上界必须留在 10 秒寿命内；在 V3-B 开始前至少保留 8 秒的保证，需要证明其最坏客户端年龄小于等于 2 秒（还应扣除实现 guard）。

按当前普通 RTO=250 ms，激活往返上界2.25秒已经大于2秒年龄预算。离线模型候选用激活和lifecycle `RTO=80 ms`：A=9时operation bound为720 ms；另要求首个激活`sendto`从意图锚点到成功返回不超过25 ms，因此激活ACK最迟在客户端年龄745 ms到达。MID operation-start窗是1,000–1,025 ms，服务器决策年龄上界为1,745.1745 ms；扣200-ms freshness guard后剩余有效期下界为8,054.8255 ms，比V3-B的8秒admission线多54.8255 ms。PRE_EXPIRY operation-start窗7,000–7,025 ms，服务器年龄上界7,745.7745 ms，扣guard后仍余2,054.2255 ms。旧 POST_EXPIRY@10,200 ms不安全：server anchor最晚可能比client activation-intent anchor晚745 ms，且`rho=100,000 ppb`时，服务器最小可能年龄仅9,453.98 ms。候选POST_EXPIRY operation-start窗11,000–11,025 ms；server最小年龄10,253.9 ms，比10,000-ms证书寿命加200-ms expiry guard多53.9 ms。此仍是算术候选，不是已采用配置；必须验证activation retry期间客户端锚点固定、两端单调年龄、服务端决策时点、观察窗口、实际RTO和rho均符合模型。

更一般地，MID freshness 必须满足 `targetAge + J + A×RTO + driftPad(targetAge + J + A×RTO) + guard <= validity - minimumRemaining`，其中`J=25ms`是候选发送延后上限，`driftPad(x)=ceil(x×rho/1e9)`。在`targetAge=1,000ms`、`A=9`、`rho=100,000ppb`、`guard=200ms`下，整数RTO=86ms的剩余有效期下界为8,000.8201ms（余量0.8201ms）；RTO=87ms时下界为7,991.8192ms，低于准入线8.1808ms。因此当前窗口条件下最大算术候选RTO为86ms，87ms首个失败；80ms候选MID余量54.8255ms。降低RTO会减少freshness消耗，但可能增加真实网络中的spurious retransmission；目标链路测量、时钟漂移profile和调度guard未冻结前，不能仅按代数选RTO。

对 V2 Attempt 3 的只读 client event ledger 重算得到 12 次 `CONSUME_*` request/response RTT：min=3.6283 ms、median=4.44225 ms、max=6.8754 ms；12/12 均为单 attempt。三次 MID 观测的 client age 为 1,000.2775–1,000.6073 ms、server age 为 986.929028–988.107996 ms。这是一个实际跨主机 attempt 的描述性测量，且该 attempt 因 PCAP 分片失败而无效；生命周期 fault schedule 没有注入丢包。它仅说明80-ms候选 RTO 与这12个既有 RTT 相容，不能证明未来运行最大 RTT、目标无线链路时延、OS调度上界或B=2损失模型。

按该80-ms候选和25-ms发送窗，三次观察串行完成：MID发送窗1,000–1,025ms、PRE_EXPIRY 7,000–7,025ms、POST_EXPIRY 11,000–11,025ms；ISSUE在激活ACK两端本地验收。POST最晚client completion age为11,745ms，rounded server decision age upper为11,747ms。V3-B0 trial候选上界为`159,870 + 11,745 + 2,250 + 1,000 = 174,865 ms`，低于190,000-ms deadline 15,135ms；candidate state retention下界为57,747ms，60,000-ms候选余2,253ms。159,870ms是截至CANDIDATE_PREPARED的阶段和；2,250ms是TRIAL_FINISH；1,000ms是尚未单独建模处理/调度工作的共享guard。以上只是候选算术，不证明RTO80ms、rho界、处理guard、runner退出或跨端年龄oracle已成立；额外RPC或未界定处理时间必须先纳入预算。

替代方案是定义带有界 `notBefore` 的双端未来激活锚点并将其误差/墙钟跳变纳入验证，或新开版本重新协商证书寿命与 V3-B 契约。不得改写已冻结的 V3-B v1，也不得把未验证的候选证书直接当正式资格证书。

### B3. 生命周期门禁检查请求标签，不检查实际观测年龄

V2 `clock_client.py` 在证书签发后按 `targetAgeMs` sleep，然后记录发请求前的 `clientNowMonotonicNs`；服务器记录自己收到请求时的单调时钟。V2 `analyze_qualification.py::_validate_lifecycle` 检查客户端记录的 `targetAgeMs` 等于计划值及决策结果，但没有检查 `clientNowMonotonicNs - issuedClientMonotonicNs`、`serverNowMonotonicNs - issuedServerMonotonicNs` 是否落在冻结观察窗口。消息延迟、前一观察的重试或进程调度可使实际观察偏离目标年龄，而 JSON 仍然写着原 `targetAgeMs`。

V3 每个观察必须记录并门禁：`targetAgeMs`、`clientActualAgeNs`、`serverActualAgeNs`、本机发送/接收时间、重试次数，以及由 plan 固定的 `[minAgeNs,maxAgeNs]` 窗口。年龄各自仅在本机 monotonic clock 上计算；不得跨主机直接相减。窗口外必须得到唯一 `OBSERVATION_WINDOW_MISSED`，不得仅凭业务结果吻合视为有效观察。

Age oracle 应拆成可核查时间点：客户端send intent年龄、首个`sendto`成功返回后的operation-start年龄、服务器决策年龄 `serverDecisionMono - serverIssuedMonotonic`、客户端完成年龄 `clientReceiveMono - clientIssuedMonotonic`。operation-start是RTO/deadline起点，计划target window核对该年龄；send intent单独记录以检查sendto返回延迟。服务端语义结果须按server决策年龄验收；响应完成还须符合operation deadline。V3-B admission 必须由client/server各自本地判断其剩余有效期减去实现guard后仍不少于8,000 ms，验证器分别核验两个证据，不跨主机相减单调时钟。

修正后的候选最坏年龄预算（RTO=80 ms，A=9，guard=200 ms）为：

| observation | client operation-start-age window | server decision age window | 剩余有效期下界（扣guard） | 语义 |
|---|---:|---:|---:|---|
| MID | 1,000–1,025 ms | 254.900–1,745.1745 ms | ≥8,054.8255 ms | 满足V3-B 8,000-ms admission线，算术余量54.8255 ms |
| PRE_EXPIRY | 7,000–7,025 ms | 6,254.300–7,745.7745 ms | ≥2,054.2255 ms | 未过期，但不可用于8秒admission |
| POST_EXPIRY | 11,000–11,025 ms | 10,253.900–11,746.1745 ms | 已过期 | 最小年龄超过有效期+200-ms expiry guard 53.9 ms |

该表对应一个明确的候选发送窗，整数无损公式、时间戳采样位置和机器结果见`outputs/rdinp-v3b0-clock-qualification-v3-observation-windows-draft.md`。它仍只是有界漂移与RTO假设下的理论传播；尚无两端实现或运行验证。MID剩余54.8255ms需覆盖其余实现误差/守护预算；若真实 `rho`、RTO或可执行实际年龄超界，试验必须无效，不能事后放宽窗口。表中server age区间还以`rho`是双端monotonic时钟pairwise最大相对频率差为前提，profile测量资格未解决。

串行窗口的算术已核对：激活ACK最晚745ms，MID operation-start窗1,000–1,025ms、完成上界1,745ms；PRE_EXPIRY窗7,000–7,025ms、完成上界7,745ms；POST_EXPIRY窗11,000–11,025ms、完成上界11,745ms。因此在RTO=80ms且每个lifecycle operation不超过720ms的候选模型内，前一观察不会挤出后一观察窗口。该项只关闭算术排程歧义；B=2/RTO假设、sendto延迟限制、实际窗口执行、OS延迟、server cleanup和endpoint行为仍未验证。

### B4. host capture PID 必须指向真实 tcpdump

V2 `linux/run-host-once.sh` 启动 `sudo -n tcpdump ... &` 后把 `$!` 存入 `CAPTURE_PID`，之后对它执行 `sudo -n kill -INT` 并 `wait`。Attempt 3 现场进程树显示 wrapper 的子进程是 `sudo -n tcpdump`，其下另有实际 root-owned `tcpdump`。因此 `$!` 可能代表 sudo launcher 而非真实 tcpdump；向 launcher 发信号并等待它不能证明实际抓包进程已停止。现有源码与现场树足以把它列为风险，尚不足以单独断言它是唯一卡住原因。

V3 host runner 应记录 launcher PID 和 tcpdump PID 两者；真实 PID 由有权限控制的启动器在 `exec tcpdump` 前写入专用 pidfile，启动后再以进程命令行/身份核验 PID；对真实 tcpdump 发送 SIGINT；分别等待真实进程及 sudo launcher；每一步有界并记录退出码。超时升级信号、残留进程、pidfile 不匹配、缺 capture summary、无退出码或任何服务子进程仍存活都只产生失败 marker 和归档，绝不产生 `HOST-SUCCESS`。

### B5. 所有外发消息都必须有闭合 Schema 和最坏线长预算

Attempt 3 归档PCAP的204条记录中，6条MF=1首片分别携带client→server UDP declared length 14,413/14,429/14,433 bytes，以及server→client 2,948/2,972/2,978 bytes；均为offset=0的1,500-byte IPv4首片，未捕获任何非首片。专属客户端事件账本中三次 `B0_FINALIZE_REQUEST` 的应用负载为14,405/14,421/14,425 bytes，三次 `B0_FINALIZE_ACK` 为2,940/2,964/2,970 bytes，与相应PCAP首片的UDP长度减8逐一相等；`client-run.meta` 记录 `clientExitCode=0` 且package manifest摘要匹配。按观察到的1,500-byte IP分片大小和20-byte IPv4头计算，三次请求各至少10片、三次ACK为2/3/3片，共至少38片；PCAP仅有6片，至少32个非首片未记录。整体host capture仍无效：V2严格解码器在首个分片即失败，`udp port 46071` BPF filter与非首片缺少UDP端口头的情况相符。75个client probe RTT的median=4.2609ms、p95=7.31141ms、max=10.1497ms，均未超过候选80ms，但这是一个相关样本的单次客户端诊断，不能当成RTO上界或有效资格结果。详细统计、逐包与事件账本交叉核对及图表见 `outputs/rdinp-v3b0-v2-attempt3-rtt-diagnostic-analysis-v3/`。当前已有 START/challenge/PROBE、lifecycle、SAMPLE/CHUNK、紧凑 ACK、trial/matrix finish 和 finalize/candidate 控制面的24种 UDP 消息 Schema 草案与候选线长账本，最大估算为972 bytes；它们仍非跨实现或运行时测量。另有非UDP runner-evidence Schema 草案，但其hash chain、事件顺序和终态条件尚无语义验证。

冻结前必须为每个 direction/type 给出闭合Schema、所有字符串/数组/整数的最大值、CJSON-1最坏合法对象和字节长度；机器逐类生成最大字段向量并分别由Python与PowerShell序列化比对。计划上限为UDP应用负载1,000 bytes，运行时每次 `sendto` 前也必须断言长度。capture filter 不得仅依赖 `udp port` 来证明无分片：V2非首IPv4片没有UDP端口头，可能被BPF过滤掉；V3应以足以保留全部相关IP片段的capture范围抓包，再在用户态按方向/协议/端口解析并拒绝任一 `MF=1` 或fragment offset非零记录。此项是尚未完成的协议冻结门禁；现有18类型估算仅覆盖所列消息且无跨实现/运行时证明，不构成全局wire-size验收。

## 2. 摘要对象必须跨实现唯一

当前接口草案同时出现“单条 SAMPLE 摘要”“aggregate object 摘要”“实际传输 bytes 摘要”和“JSON 对象 canonicalization”几种说法，容易令 Windows 与 Python 3.6 server 各自算出不同的 aggregate hash。建议把 V3 样本上传对象唯一规定为：

```text
sampleVector = [sample(sequence=1), ..., sample(sequence=25)]
sampleBytes = UTF8(canonical_json(sampleVector))
objectByteLength = len(sampleBytes)
objectSha256 = SHA256(sampleBytes)
```

`canonical_json` 必须冻结为键按 Unicode 码点升序、无空白分隔符、UTF-8、非 ASCII 字符不转义、时间戳为十进制字符串、禁止 NaN/Infinity；数组严格按 sequence 排序，末尾无换行。单 sample 的 `sampleSha256` 同理定义为 `SHA256(UTF8(canonical_json(sample)))`。部署包须提供跨 Python/PowerShell 的固定测试向量与预期字节十六进制/SHA-256。身份与 boot/nonce 由 BEGIN envelope 独立绑定，不混入 sampleVector digest。

## 3. 截止时间的当前算术状态

先前176,820ms、179,070ms及不含观察send window的174,840ms草案估算均已被新版窗口模型更新。当前候选算术为：截至`CANDIDATE_PREPARED` 159,870ms；POST_EXPIRY前client completion age上界11,745ms；`TRIAL_FINISH` 2,250ms；共享非网络处理/清理guard1,000ms。合计174,865ms，低于候选190,000-ms per-certificate deadline 15,135ms。矩阵上界602,250ms，低于630,000-ms候选矩阵deadline；host-session timeout候选660,000ms。它们都只是算术预算，前提是新增阶段和非网络工作不超出已列组件/共享guard，不构成运行时保证。证书新鲜度另需独立满足：

```text
certificate age at V3-B start <= 10,000 - 8,000 = 2,000 ms
```

任何候选传输/激活/观察延迟都必须从这个2秒预算扣除。MID@1,000–1,025ms在候选RTO=80ms、A=9、rho=100,000ppb及200-ms guard下，server remaining-validity下界为8,054.8255ms，只比admission线多54.8255ms；这是在J=25ms之后的算术值。矩阵630,000ms和host session660,000ms仍是候选值，须与新增阶段、失败关闭、capture drain及清理上界共同核实。

## 4. A=9 推导可以复用的范围

本地已有的 V3-A2 证明给出：request 方向与 response 方向分别对每个逻辑操作满足“最多连续丢 B 个数据报”，且无丢失、处理有效的完整 request/response 往返在 RTO 内完成，并且操作 stop-and-wait 时，`A=(B+1)^2` 个发送 attempt 足以获得一个响应。对 B=2，把 9 次 attempt 划分成三个长度为3的块；每块至少有一个 request 到达服务器，所以至少产生3个 response，response 连续丢失不超过2，故至少有一个响应返回。8 次反例为 request `LLDLLDLL`（L=丢失、D=送达），仅第3和第6次到达；这两个 response 都可丢失且不违反 B=2。

新增纯计算有限 trace enumerator `outputs/rdinp-v3b0-clock-qualification-v3-bounded-loss-model.py`，对每个 attempt 数穷举请求方向所有连续丢失不超过2的 D/L 字符串，以及每种对应响应丢失字符串。其建模结果如下；`trace pairs` 是合法 request loss word 与该词所产生 response loss word 的组合数：

| A | request loss words | trace pairs | fail pairs | 模型内保证 |
|---:|---:|---:|---:|---|
| 1 | 2 | 3 | 2 | 否 |
| 2 | 4 | 9 | 4 | 否 |
| 3 | 7 | 25 | 6 | 否 |
| 4 | 13 | 69 | 8 | 否 |
| 5 | 24 | 189 | 8 | 否 |
| 6 | 44 | 519 | 6 | 否 |
| 7 | 81 | 1,428 | 3 | 否 |
| 8 | 149 | 3,930 | 1 | 否 |
| 9 | 274 | 10,812 | 0 | 是 |

八次的唯一失败组合正是请求 `LLDLLDLL`，两个抵达服务器的响应 `LL` 都丢失；九次的 10,812 个组合全成功，且最少有三个请求抵达服务器。该枚举只验证单个 stop-and-wait message/ACK 的 B/RTO loss-word 子模型，不验证完整协议状态机、消息冲突、late packet、进程崩溃、TTL 回收或服务器进程退出。边界规则候选为“响应严格早于 per-attempt RTO deadline 才成功；等于 deadline 视为 timeout”，以消除 timer/socket 事件竞态。模型输出不是实现测试或远程实验结果。

**新增A=9调度时序缺口：丢包词充分性没有给超时回调延迟留白。** 最坏合法轨迹为请求`LLDLLDLLD`，成功到达server的attempt为3、6、9，前两次响应丢失，attempt 9的响应成功；发送端须经历8次timeout→下次发送的本机调度转移。若每次转移最多迟到`δ`，完整最坏完成时间为`8×(RTO+δ)+Rmax`；固定operation deadline仍是`9×RTO`，因此正确条件是`8×(RTO+δ)+Rmax < 9×RTO`，等价于`8×δ+Rmax < RTO`（不是`9×RTO`）。现有“成功响应严格早于RTO”只给出`Rmax < RTO`，没有正的最小余量；因此它不能证明任意正的`δ`都能保住A=9与固定deadline。一个整数边界反例是response slack仅1ns且每次timeout回调迟1ns，attempt 9完成时间比deadline晚7ns。若额外给出`S=RTO−Rmax`，无deadline扩展时须`8×δ<S`；或明示deadline extension `E`并证明`8×(RTO+δ)+Rmax < 9×RTO+E`。任一`E`都必须计入freshness、trial、transfer和matrix预算，不能默认免费。机器复算`outputs/analyze_rdinp_v3b0_retry_dispatch_slack.py`及当前快照`outputs/rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json`（13/13 checks）只验证整数公式与边界fixture，不是OS定时器/端点证据。冻结前必须给每个操作类注册可辩护的`maxRetryDispatchLagNs`与`maxSuccessfulResponseLatencyNs`（或等价正slack）及验证来源，或将A=9明确限定为理想定时模型结论；不能把纯丢包词枚举宣称为真实scheduler下的确定完成保证。

**同一复核发现并更正了一项候选规范内部矛盾（仍未冻结）**：旧接口句“每次attempt前必须还剩完整RTO”比A=9固定deadline证明所需条件更强，会拒绝一些有界成功RTT实际可在全局deadline前完成的 attempt 9。候选修订明确每 attempt 截止点取`min(sendtoReturn+RTO, operationDeadline)`，全局deadline优先；attempt `j` 发出后剩余预算须严格大于`(A−j)×(RTO+D)+Rmax`，timeout后准备发 attempt `j` 时另给本次dispatch留出`D`。在RTO=80ms、response slack=1ms、D=124,999ns的严格边界例中，attempt 9距全局deadline尚79,000,008ns；Rmax=79ms，可在全局deadline前成功，但剩余量小于完整80ms RTO。逐attempt synthetic语义复核`outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v8-20260923.json`通过5个正例、17个负例，但不构成endpoint/runtime资格证据。候选逐attempt整数复算快照`outputs/rdinp-v3b0-clock-qualification-v3-retry-dispatch-slack-check-v3-20260923.json`；新检查仍不能代替host scheduler或endpoint证据。接口与预注册草案已同步改写，尚待独立逻辑/模型审查及两端实现测试。

这不是任意流水协议的自动证明。每个 SAMPLE、控制 RPC、CANDIDATE_ACTIVATE 与 server→client CHUNK/ACK 都须定义自己的 logical operation key、message attempt、配对 responseToAttempt、迟到包处理和 idempotency cache；若多个块并发或跨块共享损失序列，必须另证公平性，不能直接调用 A=9 结论。每类 RTO 可以不同，但 attempt 计数与“完整的有效往返在 attempt 窗口内完成”的前提须在同一类消息中明确。

## 5. “确定终止”必须区分本机退出与跨端共同终态

有界重试与本机 deadline 可以保证单个端点在本机期限内停止等待；但若实际网络超出 B/RTO 假设，截止前的 ABORT/拒绝消息也可能无法送达。客户端写下 `DEADLINE_EXCEEDED` 并不证明服务器已记录相同拒绝，反之亦然。故协议只能在预注册的丢失/时延假设成立时主张跨端共同语义终态；超出假设时须报 `PEER_OUTCOME_UNCONFIRMED`（本地诊断终态），服务器依独立 TTL 有界清理。若项目必须主张任意分区情况下全球一致的拒绝，就必须先重新限定同步/可达性假设，不能把本机 timeout 当共识。

## 6. 下一步冻结顺序

1. 需求负责人选择 PROBE same-attempt 不同字节冲突的 peer-visible 语义，并定义 FINISH latch、迟到响应和失败包处理；未选定前不改生产 reason enum/Schema。
2. 确定候选材料/候选证书生命周期：采用激活握手、未来锚点、调整寿命并重新版本化 V3-B，或缩小本阶段资格主张；不得并用互相冲突的方案。
3. 明确研究终态保证的假设边界：B/RTO 内语义拒绝如何两端确认；超界时接受 `PEER_OUTCOME_UNCONFIRMED` 与 TTL 回收，还是进一步缩窄资格结论。
4. 对每种 stop-and-wait 操作分别冻结 `RTO`、最大重试 dispatch `D`、成功 RTT `Rmax`、来源/验证范围和 per-attempt 残余预算；要求`(A−1)×(RTO+D)+Rmax < A×RTO`（有明确deadline reserve时另计），不能把有限运行中的观测最大值直接当平台上界。
5. 按上述时序配置冻结 transfer TTL 起点、phase deadline、最大 attempt 和每阶段 RTO；重算 evidence TTL、candidate TTL、per-trial、matrix 与 host-session 上界。给每个生命周期观察规定实际年龄窗口与本机计时语义；若要纳入 B=2，有限状态模型必须覆盖串行/并行调度。
6. 冻结规范 JSON 算法、跨语言向量、wire-size 上限和 capture PID 监管接口；为 D/Rmax 注册值增加计划 identity 与验证证据门禁。
7. 再创建独立 V3 源码包，先做双端本地/合成实现测试，再经运行前门禁做新的跨主机资格实验。本轮已运行本地算术与 synthetic schema/语义检查，但未生成新源码包、未运行 Linux/Windows V3 端点或正式远程实验。

## 7. 2026-09-23 追加：D/Rmax已进入证据契约，但仍未获得主机资格

本地增加了一个哈希绑定的**合成候选时序配置** `outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile-candidate-v1-20260923.json`，以及闭合对象 schema `outputs/rdinp-v3b0-clock-qualification-v3-retry-timing-profile.schema.json`。当前合成参数为 `RTO=80ms`、`A=9`、`D=100us`、`Rmax=70ms`，满足严格条件 `8D+Rmax<RTO`，推得最坏完成时间710.8ms、固定操作期限720ms、算术余量9.2ms。配置显式标记 `SYNTHETIC_ONLY` / `NOT_HOST_QUALIFIED`，只允许用于本地 schema 与语义夹具，不是 Linux/Windows 的调度或网络上界。

证据契约现要求 client/server 记录携带 `retryTimingProfileSha256`，并要求逐次 dispatch lag 与匹配响应延迟不超过该 profile 声明的 D/Rmax；validator 同时检查 profile feasibility、派生预算、两端 profile identity 一致，以及 synthetic 配置不得被标成 host-qualified。最新只读快照为 `outputs/rdinp-v3b0-clock-qualification-v3-observation-age-evidence-schema-check-v9-20260923.json`：2个正向 schema 实例、10/10 schema 负向变异被拒、5个正向配对语义场景、20/20语义负向变异被拒、0个失败。validator、schema 与 profile 的身份摘要记录在该快照内，须以文件当前 SHA-256复核，不应手抄替代。

**证据边界：**这些检查证明候选文档/validator 对已列 fixtures 的一致性，不证明实际主机一定满足 D≤100us 或 `Rmax≤70ms`。一轮或有限轮实验只能给出观测分布与最大样本值；它不能单独建立调度/网络的确定性上界。因此原第6节第4、7项仍未解除：需要两端实现记录可重建的本机单调时钟时间戳，以独立主机资格证据说明上界来源、范围和失效条件，并将被批准的 profile 哈希绑定进冻结计划。PROBE冲突语义、候选证书生命周期与跨端超界终态选择也仍待需求负责人决定；在该选择到达前不得冻结生产 reason enum/schema。

此追加只改变 blocker 的“当前证据状态”，不改写旧实验结论；没有新增主机样本、置信区间或统计推断，因而不报告 inferential statistics，也不把合成夹具画成性能图。当前决策仍是：可继续完成 V3 候选契约与实现测试；**不得宣称时钟/跨主机确定性资格已通过，也不得开始 V3-B composition 正式矩阵**。

另增统计路线方案 `outputs/rdinp-v3b0-clock-qualification-v3-runtime-timing-statistical-plan-v1-20260923.md`，说明如何在用户选择目标后，对指定运行域做零违反样本量设计与单侧二项上界；这只支持有明确定义范围的概率性运行资格。对24类wire消息逐对审计后发现，原10类client发起+1类server发起CHUNK漏计了已定义的`MATRIX_FINISH`。当前正确基线为12个逻辑操作家族（11个client发起、1个server发起）；联合(D,Rmax)声明 M=12，分开声明 M=24。按95% family-wise confidence、零违反、99%目标通过率，对应每类最少546或615个独立单元；99.9%目标时为5,478或6,171个。此段当时使用的目录v1及其历史SHA保留在`outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v1-20260924.json`。2026-09-24更新后应使用目录v3（SHA-256 `c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a`），其零违反样本量结果一致，并绑定共享统计数学模块。来源wire ledger SHA-256 `faaa139dcaf32ab5dbbec5923179e273f086f054cac4d2a43cc9d619f95ebf3a`。以上仅是分类和样本量算术，不含主机样本或资格结论。p、置信度、额外运行域/生命周期分层及独立抽样单元仍未选择，所以它不是预注册结果，不改变硬界 blocker，也不授权正式运行。

截至此段记录时发现profile provenance schema blocker：时序 profile schema 有`OBSERVED_HOST_PROFILE`/`CONDITIONAL_OBSERVED_ENVELOPE`标签，但对象没有统计计划/原始账本哈希/运行域/样本单位/置信上界字段；v9 verifier 的`hostBoundQualified`固定为false。报告信封历史快照v6为14/14（SHA-256 `17fceca3094e5be97840f2d280bb261d909ac5b1a5633dd19c1f16a998f432c6`）。其后续状态及对 v6 描述的更正见本文件§8：v8 已对合成记录重算精确区间并通过16/16，但不解析真实账本、不审查外部硬界、不授予主机资格。当前候选仍为`SYNTHETIC_ONLY`。

PROBE冲突路径方面，现已把推荐但未获确认的`B0_TRIAL_FINISH_ACK(reason=PROBE_ATTEMPT_CONTENT_COLLISION)`方案另存为闭合候选 Schema `outputs/rdinp-v3b0-clock-qualification-v3-trial-finish-collision-ack-candidate.schema.json`，checker v4 对其 Draft 2020-12 schema本身、四种非法 ACK 变异、另一候选`B0_PROBE_REJECT`等共16项均通过。候选 ACK 最大样例320字节；生产 completion/control Schema 未改变，`selectedOption`仍为空；故第6节第1项仍是待需求负责人确认的 blocker。

PROBE→collision latch→FINISH 的本地交错模型也已直接组合该候选 wire ACK：模型产出的冲突终态 ACK 含完整字段和64位请求ID，通过候选 Schema；最新 v4 交错语义 7/7 通过，并显式检查 ACK 重放时只将`responseToAttempt`从1改为2、其余终态语义不变；结果含 checker 自身 SHA-256 并与当前脚本复核匹配，见`outputs/rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v4-20260923.json`。该组合仍为参考模型证据，不是端点/网络验证，不代表已选择此选项。

2026-09-23 后续边界检查：交错模型 v5 新增 `messageAttempt` 域测试，拒绝0、10、负数、布尔、浮点、字符串和null；这些拒绝不会消耗 FINISH 终态；合法上界9的冲突 ACK 通过候选 Schema，随后以attempt 1重放时仅相关字段重绑定，终态语义保持不变。v5 为8/8通过，快照 `outputs/rdinp-v3b0-clock-qualification-v3-probe-finish-interleaving-check-v5-20260923.json`，SHA-256 `f0958516d38fa17c8bc89ed3186fb73bb013ba84850f9b3aa0acf4355fe63384`；checker SHA-256 `39328f7388c8158af5ca9896e41bd17cbd28ef10a3ee74a13483bbbbbe90f0fb`。该结果仍不构成双端实现、主机时钟上界或网络资格；生产 Schema未变，碰撞策略仍待需求负责人选择，正式远端资格实验仍未授权/未运行。

## 8. 2026-09-24 本地统计和证据字节校验推进（不解除主机资格阻塞）

本节更新并取代上文中“操作目录 v1 / 报告检查 14/14 且不重算区间”的旧状态描述；旧快照仍保留作历史，不覆盖。

- 操作目录生成器改为调用共享整数输入的统计模块；最新目录 `outputs/rdinp-v3b0-clock-qualification-v3-timing-claim-inventory-v3-20260924.json` SHA-256 `c28a64417c376521895f816d46bca8e3908ffa925989eda15161fa74722a495a`。24种wire消息完整配成12个操作家族（11 client发起、1 server发起CHUNK），M=12/24 零违反示例为 546/5478 与 615/6171。目录状态仍为 `INVENTORY_ONLY_NOT_QUALIFICATION`。
- `outputs/rdinp_v3b0_statistical_math.py` 实现 Bonferroni 单侧 Clopper–Pearson 精确上限的 log-space 反演与保守ppm上取整；零违反最小N通过精确整数不等式、指数搜索和二分确定。`outputs/rdinp-v3b0-clock-qualification-v3-statistical-math-check-v2-20260924.json` 为12/12通过，并与 SciPy Beta 分位数做5个数值参考对照；这仅验证计算实现，不验证抽样独立性、代表性或主机表现。
- 非生产报告-envelope checker更新为操作目录v3输入；`outputs/rdinp-v3b0-clock-qualification-v3-timing-report-schema-check-v8-20260924.json` 为16/16通过。它对合成fixture重新计算精确上限、拒绝上限数字或置信度被改动却未重算，并继续拒绝host evidence资格。v7曾有1个fixture设计检查失败：当fixture恰好全部失败(k=n)时，精确上限恒为1，改置信度不会改变结果；该失败快照保留，v8改用非退化合成计数并通过。报告JSON Schema未作为生产协议修改。
- 新增 `outputs/rdinp-v3b0-timing-evidence-manifest-contract-draft-v1-20260924.md`、闭合manifest候选Schema及本地字节校验器。测试快照 `outputs/rdinp-v3b0-clock-qualification-v3-evidence-manifest-check-v3-20260924.json` 记录15项、0失败/0错误、1项symlink测试因当前Windows环境不能创建链接而跳过。校验范围仅包括规范清单字节、外部摘要绑定、路径安全、精确文件集合、字节数与SHA-256；清单通过仍不是协议语义或时钟资格。

未读取或生成真实 V3-B0 host 计时证据；未运行 Windows/Linux 端点、远程实验或正式矩阵；未使用 sudo。仍待解决的关键事项包括真实 ledger/PCAP 语义复核器、独立采样单位及 `p/c/M/N` 预注册、运行域/故障分层、PROBE 冲突与候选证书生命周期决策、外部调度/网络硬界审查，以及跨端真实实现和平台测试。故当前 V3-B0 资格状态仍为 `BLOCKED_NOT_QUALIFIED`，不得启动正式资格运行或宣称6G时钟确定性已证明。

### 11. 2026-09-24 追加：分片捕获声明改为候选过滤器契约（synthetic only）

V2 attempt3 中 `udp port 46071` 过滤器与续片缺失相符：非首IPv4片不含UDP端口字段。为避免仅记录 `fragmentSafeCapture=true` 就误把声明当验证，host evidence schema 现为 v2：CAPTURE_STARTED 必须带固定 `captureFilterProfile=IPV4_UDP_PORTS_PLUS_NONINITIAL_FRAGMENTS_V1`、候选表达式 `ip proto 17 and (udp port 46071 or udp port 46072 or (ip[6:2] & 0x1fff != 0))`，以及 `CAPTURE_NONINITIAL_IPV4_UDP_FRAGMENTS_AND_REJECT_FRAGMENTED_TRIAL` 政策。另要求带出从 `LINUX_PROC_PID_CMDLINE` 观察的 tcpdump argv、对应 PID 和观测时间，语义层核对实际参数尾部确为登记过滤器；合成负例拒绝端口-only过滤器、错误 profile、argv/filter 不一致和 PID 错配。

合成语义测试12个负例全部拒绝；Draft 2020-12 schema + semantic crosscheck v9 为15/15通过（8个结构正例、7个结构负例）。快照：`outputs/rdinp-v3b0-clock-qualification-v3-host-evidence-schema-semantic-crosscheck-v9-20260924.json`（SHA-256 `e4a94e2e949c80a3881a7807e7bd60e4b0c68d1049af036c693c847324db8789`）；独立语义快照 `outputs/rdinp-v3b0-clock-qualification-v3-host-evidence-semantic-check-v5-20260924.json`（SHA-256 `11a797e93562a7c23d766b5485dd7d9063607e71e7cc82655e83dde54c9d9690`）。v8交叉检查快照保留了一个检查器预期错误：PCAP分片数为1时Schema的`const: 0`先行拒绝，该用例曾误设为结构合法；v9修正预期后通过。

此项仍是候选证据契约，不是过滤器运行验证。官方 [libpcap `pcap-filter(7)` 文档](https://github.com/the-tcpdump-group/libpcap/blob/master/pcap-filter.manmisc.in)说明 `port` 原语对IPv4只匹配首片或未分片包，而 `ip proto` 可不依赖传输头识别IPv4协议字段；候选表达式再用 fragment-offset 位掩码显式覆盖IPv4 UDP非首片。真实运行前仍须在目标 tcpdump 4.9.3/libpcap 1.8.1 用 `tcpdump -d` 编译此字符串、从实际 tcpdump PID 的 `/proc/<pid>/cmdline` 观察参数，并用可复现的分片PCAP证明首片/续片均被捕获，随后验证严格解析器拒绝分片。本地合成通过不解除 D9；当前资格仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

为使该门禁不触碰 live network，已准备服务器只读离线检查包 `outputs/rdinp-v3b0-fragment-filter-runtime-check-v1-20260924.tar.gz`（4,495 bytes，SHA-256 `92277c0be65122ed3e6cb7fbab109cf45d9c59d7bbdcfa07cb0529a97875c6f1`；摘要文件为同名 `.tar.gz.sha256`）。它会生成 SLL/DLT 113 合成 PCAP，先以 `tcpdump -d -r` 编译，再按过滤器离线读取并逐条校验命中的IPv4 ID；不需要sudo/namespace/socket。Windows本地仅验证了 PCAP builder（7条、464 bytes、预期5命中），本机没有 tcpdump，故目标机检查仍未执行。tcpdump手册说明 `-d` 可输出编译后的过滤器，而 `-r` 输入PCAP决定编译时使用的链路类型；这正是该 bundle 选择 SLL fixture 的原因：[tcpdump(1) `-d` 文档](https://www.man7.org/linux/man-pages/man1/tcpdump.1.html)。

### 9. 2026-09-24 追加：单操作时序块候选（synthetic only）

新增 `outputs/rdinp-v3b0-operation-timing-block-contract-draft-v1-20260924.md`、Draft 2020-12 Schema `outputs/rdinp-v3b0-operation-timing-block-evidence.schema.json`、单块本机时序复算器 `outputs/verify_rdinp_v3b0_operation_timing_block.py` 和合成测试 `outputs/test_rdinp_v3b0_operation_timing_block.py`。候选记录粒度为一个独立 block × claim；复算 `D_i = sendtoReturn_i − (sendtoReturn_(i−1)+RTO)`、匹配响应的本机 `R_i`、严格 attempt/global deadline，并以预注册 `minimumRetryTransitions` 防止把“无 retry”冒充 `D=0`。若意图逐 block 覆盖 A=9 最坏 retry 路径，候选值需评估为8；研究负责人尚未冻结。快照 `outputs/rdinp-v3b0-clock-qualification-v3-operation-timing-block-check-v3-20260924.json` SHA-256 `1cca7c442063b31dcf4caef7e0183ce999d17aaf3fd0068dd08723e9792eccc6`：13/13合成测试，0失败、0错误；所有输入源摘要复核匹配。

本候选验证器仅核查 JSON、计时算术、某些 identity/hash 字段及派生记录声明的 ledger 文件引用是否对应到字节验证 manifest。它**未解析原始 ledger 行**、未检查引用 event ID 是否真实存在于 ledger 内容、未把调用者传入的 claim JSON 从 preregistration 提取/校验、未确认 manifest run identity 与事件行相符、未聚合缺失 block，也不检验独立抽样或外部调度/网络保证。合成测试即使全通过，仍不能升级 `SYNTHETIC_ONLY`、`NOT_HOST_QUALIFIED` 或 `BLOCKED_NOT_QUALIFIED` 状态，不能授权 Windows/Linux 端点或正式矩阵运行。

为显式定义未来账本格式，新增带外原始 event 候选契约 `outputs/rdinp-v3b0-operation-timing-ledger-event-contract-draft-v1-20260924.md` 与闭合 Schema v2。事件 Schema v2 形状测试快照 `outputs/rdinp-v3b0-clock-qualification-v3-timing-ledger-event-schema-check-v3-20260924.json` 为10/10；strict JSONL/hash-chain parser 快照 `outputs/rdinp-v3b0-clock-qualification-v3-timing-ledger-verifier-check-v3-20260924.json` 为11/11，SHA-256 `e57a466a93bafa15c5a6078b0e66dd675fcf74addc5bddcbdd5ddd3fff3cd582`。新事件 `RTO_EXPIRED` 记录 timer callback；现有 parser 验证 callback 不早于行内 deadline，profile-aware reducer 进一步要求 deadline = 前一 send-return + RTO，且下次 `sendto` 调用不得早于 callback。reducer 快照 `outputs/rdinp-v3b0-clock-qualification-v3-operation-ledger-reducer-check-v1-20260924.json` 为12/12。单块证据对象升级为 v2：`Rmax` 截止统一按 semantic decision 而非仅 socket receive 判断，block 合成测试 v4 为14/14。上述全部为 synthetic only；不证明真实程序采样位置、双端 join、PCAP/relay、预注册 claim 绑定或主机资格，也未授权远程运行。旧 V2 attempt3 源码未写入精确的 sendto-return 时间，不能事后从旧 ledger 精确补算 D。

回看 V2 attempt3 的客户端实现又确认一个不可事后修补的数据采集缺口：`common/clock_client.py` 在 `sock.sendto` 前保存 `clientSendMonotonicNs`，之后才记录通用事件时间；该实现没有将 sendto 成功返回后的精确 monotonic 时间写入事件。因此即使之后成功解包旧 PCAP 和两端 ledger，也不能从旧 ledger 精确复算本契约定义的 retry dispatch `D_i`。V3 的每个发送事件必须显式写入 `sendtoReturnMonoNs`，并由原始账本解析器核验，不能把 call-intent 时间或事后 logger 时间静默冒充成功返回时间。

## 10. 2026-09-24 追加：固定最大字段向量跨运行时通过；生产 wire gate 仍开放

在不运行端点或远程实验的前提下，完成了本地线长候选的独立复核。35个最大字段固定实例覆盖当前登记的24种UDP消息类型；9份闭合 Draft 2020-12 消息Schema全部通过，35个未知属性负例与35个缺失 `type` 负例全部拒绝。CPython 3.13.9 与 Windows PowerShell 5.1 对全部向量得到相同 CJSON UTF-8 长度和 SHA-256，24种逐类最大值均匹配 wire ledger；最大为 `B0_TRANSFER_CHUNK` 的972字节，低于1000字节应用UDP payload候选限制28字节。向量 SHA-256 为 `463593e3c614e3a98b4232647cefb9e69c97af698f37f1dce28855249443408d`；v3向量、v4 Schema校验、v4 PowerShell交叉校验和本地Python运行结果四个快照均绑定此向量，calculator、ledger、9份schema、validator及PowerShell复核器的记录摘要已逐项与当前文件复核匹配。详见 message coverage 文档及四个结果文件。

**证据边界：**这只关闭本地固定向量、Schema和两个本地运行时对这些向量的一致性检查；不是全部合法JSON值的证明，也未运行Linux服务器 Python 3.12.4、生产客户端/服务器序列化器、实际 UDP `sendto`、relay或PCAP。1000字节约束只针对规范化应用UDP payload，不等于路径MTU保证。B5仍开放：下一步必须由用户在服务器端复核其Python运行时，再由未来实现对每个实际发送执行长度断言并使用能保留非首片的抓包方案。未使用sudo，未启动Windows/Linux端点或正式实验；V3-B0仍为`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

V2 attempt3 PCAP 的保存归档现可独立复核此门槛的重要性：归档 `outputs/rdinp-v3b0-attempt3-pcap-fragment-failure-20260923.tar.gz` 的 SHA-256 为 `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`；只读审计快照 `outputs/rdinp-v3b0-attempt3-pcap-fragment-archive-audit-v2-20260923.json` 通过12项结构/关联检查，实际PCAP含204条记录，其中6条为首片、非首片为0；6个UDP datagram的应用负载为14,405 / 2,940 / 14,421 / 2,964 / 14,425 / 2,970字节。按MTU=1500和观察到的IPv4头长度估算为38个总片、至少32个续片缺失；此续片数量明确是条件估算，不应当作无条件观测。该PCAP capture filter 仅按UDP端口46071筛选，严格解码器随后正确拒绝 fragmented IPv4。v3固定最大向量将单个应用UDP payload降到972字节，但仍必须决定运行域Path-MTU与捕获规则，不能仅凭这个上限宣称“绝不分片”。

本阶段已发现的设计性改进是把 `minimumRetryTransitions` 显式列为 claim 输入，并明确 Rmax 结束于语义接受。更新至2026-09-24：原始单端 reducer、双端 exact identity/content join、manifest-bound raw-ledger-to-block builder 已接线；计划键集 reconciliation candidate v2 的历史快照为15/15。新增聚合器 v2 要求输入独立哈希固定的 claim registry、plan/registry claims逐对象完全相等，并由聚合器核验 builder 输出的 `claimInputSha256`，拒绝旧式 `registeredClaimBoundToPreregistration: true` 自我声明；集成 aggregator/builder 的最新 v13 synthetic suite 为33/33，快照为 `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v13-20260924.json`，SHA-256：`F1E39130B666F850DC73B818187EA2560DBFF9DE4A714DBFEC0952E1A70CF095`。快照绑定 plan/claim/block/event/manifest/profile schemas 与 profile、claim inventory、preregistration draft、聚合器、builder、verifier、manifest/ledger verifier、reducer、joiner、测试和生成器，并记录 Python 3.13.9 / jsonschema 4.25.0。claim schema 现包含 verifier 实际读取的 `allowedTerminalSemantics`，但允许的语义集合仍由研究负责人决定；聚合器还要求 manifest 的 run identity 与 source bindings 均明确匹配。另有 builder `build_block_from_registered_registry` 严格从 hash-pinned `FROZEN` registry 按 claimId 解析后构造，并输出 registry 与 claim-input digest。此改进仅解决接口内容绑定，不代表真实预注册已冻结、审批主体已认证或 evaluation 由可信源码实际生成。合并回归107项（1项因当前平台不支持创建 symlink 而跳过），join/ledger/reducer/build相关结果均为 synthetic-only，不能推出真实主机资格。v10（内部版本字段误标）、v11（未记录快照生成器摘要）和 v12（未完整绑定传递依赖）均保留作历史检查记录，由 v13 取代。仍待做的是研究负责人确认并外部固定真实 machine-readable claim registry、将真实 block evaluation rows 接入冻结完整键集、PCAP/relay多重集关联、真实采样点与独立实现审查，以及研究负责人对 `p/c/M/N`、分层、retry覆盖规则、硬界或统计资格路线的决定。未完成这些门槛前，状态继续为`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`，不得据此运行下一次服务器或Windows正式资格矩阵。

### 12. 2026-09-24 追加：claim registry 内容绑定门禁（synthetic only）

复核旧 block-plan 聚合器时发现其 `PASS` 路径只要求 evaluation 中 `registeredClaimBoundToPreregistration == true`，却没有读取 preregistration bytes；调用方可以仅通过设置该布尔值声称已绑定。为消除此接口信任缺口，新增 `outputs/rdinp-v3b0-registered-claim-registry.schema.json`，并将 `outputs/aggregate_rdinp_v3b0_block_plan.py` 更新为 v2 输入契约：必须给入闭合、`FROZEN` 的 machine-readable registry 原始字节、由外部冻结审批账本取得的 SHA-256 pin、闭合 plan 和 evaluation JSONL；`plan.claimRegistrySha256` 必须等于 registry 精确字节摘要，registry 的 `sourcePreregistrationSha256` 必须等于 plan 的原始 preregistration 文档摘要，plan claims 必须与 registry claims 完全相等。新增 builder `build_block_from_registered_registry` 从外部hash-pinned registry解析claim、核对原始预注册文档摘要，并输出 `claimInputSha256` 与 `claimRegistrySha256`，聚合器对两者独立复核；claim 完整对象现在也包含 verifier 使用的 `allowedTerminalSemantics`，实际集合未替研究负责人选择。并新增跨字段算术校验，重新计算 `strictA9MarginNs = RTO−8D−Rmax`，拒绝非正余量或不一致声明；manifest run identity 与 source binding flags 也必须确认为真。旧布尔 attest 被闭合 evaluation schema 拒绝。最新 snapshot `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v13-20260924.json` 为33/33，记录全部关键传递源码、schema/data输入及快照生成器摘要，运行环境为 Python 3.13.9 / jsonschema 4.25.0；快照 SHA-256 为 `F1E39130B666F850DC73B818187EA2560DBFF9DE4A714DBFEC0952E1A70CF095`。v10（内部版本字段误标）、v11（未记录快照生成器摘要）与 v12（未完整绑定传递依赖）均保留作历史；v13 为当前快照。

**限制：**该测试使用 synthetic `FROZEN` fixture，不是研究负责人批准的实际冻结注册表。SHA-256只提供字节完整性，不认证审批人身份；`claimInputSha256`也不是 builder 执行证明。真实使用前仍须外部固定 registry pin、builder/verifier 源码和 evaluation manifest，并审计生成路径；当前 `p/c/M/N`、独立 block、strata、A=9覆盖规则及硬界/统计路线均未选择。旧 v1 contract/check snapshots 保留作历史记录，v2契约见 `outputs/rdinp-v3b0-operation-block-plan-aggregation-contract-draft-v2-20260924.md`。状态仍为`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`；未运行任何服务器/Windows正式实验。

### 13. 2026-09-24 追加：迟到响应的协议终态与时序资格必须分层（D11 OPEN）

核对 `outputs/verify_rdinp_v3b0_probe_attempt_model.py`、`outputs/rdinp-v3b0-retry-idempotency-model.py` 与 `outputs/verify_rdinp_v3b0_operation_timing_block.py` 后，发现预注册曾同时写“匹配响应在绝对 operation deadline 前可完成”与“响应必须严格早于本 attempt 的 RTO cutoff”，但没有说明这是协议接收规则还是 qualification-claim 门槛。代码也尚未完全对齐：probe 参考模型以 `receiveMonoNs` 对绝对 deadline 做检查，覆盖 attempt 2 已发出后接受 attempt 1 响应；operation timing block verifier 以 `semanticDecisionMonoNs` 比较 `min(matchedSendtoReturnMonoNs + RTO, operationDeadlineMonoNs)`，把相等/越界标为 claim violation，并独立核验 `Rmax`。因此模型目前不能回答接收后语义校验耗时是否计入操作 deadline，也不能证明 qualification violation 必须导致 wire-level reject。

新增决策项 D11，仍为 OPEN。当前非绑定建议是：RTO 到期只触发重传资格，不自动退役旧 attempt；任何已发送 attempt 的身份/摘要正确响应可在语义判定严格早于绝对 deadline 时完成协议操作；更严格的 per-attempt cutoff 与 Rmax 独立决定时序 claim 是否通过，越界保留在预注册分母并计 violation。研究负责人也可选择 attempt 到期即退役，或以接收时刻为协议截止并另外冻结验证余量。冻结前必须确定 deadline 判定时点、相等边界、旧 attempt 晚到响应、终态吸收以及 protocol result / qualification claim 的双重记录，并同步参考模型、事件 Schema、端点状态机与测试。

更新了候选 preregistration 与操作级 timing-block contract，明确冲突尚未裁决，不作 wire protocol 冻结。旧 v13 snapshot 保留为历史；新 v14 快照 `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v14-20260924.json` 已生成并通过 33/33 aggregator/builder 测试，SHA-256 为 `D23146F24B2DED94BF7C0EE71F8D0A6498EE7820F9A9D45FEE8580C24A65CDF9`，绑定更新后的 preregistration SHA-256 `bd631c59febeac78c01740967ca1dc749f88906712a548f0570c268be46f5c58`；对快照声明的19项依赖逐项复算，摘要不匹配数为0。运行环境为 Python 3.13.9 / jsonschema 4.25.0。此更新只做本地文档一致性和合成测试；无服务器/Windows端点、sudo或正式矩阵运行，也未授权任何远程运行。

### 14. 2026-09-24 追加：D11并发响应线性化与FINISH因果次序（synthetic only）

单响应 D11 比较器和既有 PROBE/FINISH 交错检查都按顺序调用参考方法；FINISH durable-replay 检查覆盖关闭/重开与提交前后异常，但没有证明真实 endpoint 的并发 worker、锁竞争或原子终态更新。为补足这一模型空白，新增 `outputs/analyze_rdinp_v3b0_d11_linearization_races.py` 与 `outputs/test_rdinp_v3b0_d11_linearization_races.py`，独立构造 semantic-decision / terminal-latch 两个候选线性化点，并分别与 A（已发送 attempt 在固定 operation deadline 前仍可响应）/B（RTO 到期退役 attempt）组合比较；另检查 duplicate equal-time response 的唯一 winner、identity fail-closed、RTO/deadline 严格边界与服务端 PROBE/FINISH 因果序列。

本地14/14测试通过。机器快照 `outputs/rdinp-v3b0-d11-linearization-race-analysis-v1-20260924.json` SHA-256 `F0FA94B345E14E53E9B1960B49F6BA82B91ABFDCF7864F5008BBDD2694D17237`，checker SHA-256 `A2E9EF5796C18F74AD3C6E0BAC94A1CB81D00194BC7AA40D7DB6F2971B4C1619`。区分性结果：竞争响应在A下按 semantic decision 排序时 attempt 2 胜出、按 terminal latch 排序时迟到的 attempt 1 反而胜出；B下 attempt 1 被退役，两个点都由 attempt 2 胜出。另有 semantic decision 严格早于 deadline、但 terminal latch 等于 deadline 的轨迹，L1接受而L2拒绝。服务端反例中 response 已发送且客户端已收到，但 PROBE 记录晚于 FINISH 决策，FINISH 会看到不完整样本。

由此增加一组待冻结合同：明确 `receiveMonoNs`、`semanticDecisionMonoNs`、`terminalLatchMonoNs` 与 response Rmax 的终点；最多一个并发响应可原子锁存成功，等时由 operation-local 唯一 ordinal 稳定裁决；若最终采用 attempt 退役策略，RTO 边界须使用同一个注册的线性化点；服务端须证明 PROBE 样本持久化先于响应发送，且 FINISH 读取/终态 latch 与 PROBE 更新可串行化。上述是模型发现与候选接口要求，不是选定协议语义。检查器仍未运行真实线程、数据库事务、socket/PCAP或双端；资格仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`，远程正式运行继续等待用户协调及对 D11 的明确决定。随后针对双 PROBE 可见性更新 preregistration SHA-256 为 `E0419374D92C13F6FCE3915F43E53FF6FE4B44440B98B291180CF9BA7DC48843`；聚合器/builder snapshot v17 为33/33，SHA-256 `0398F4A38E6239EE68B35588150559AD0BB9ADE0FE5E532DBFC097C4004E4FEC`，绑定该预注册与当前 reducer，替代 v16 作为当前内容绑定快照。v14–v16 均保留为历史快照。该 v17 仍只验证 synthetic registry 接口。

同轮将候选 event ledger reducer 更新为 v2，依现有 `OPERATION_TERMINAL.eventMonoNs`（只有实现经审查证明在原子 latch 临界区采样时才是 latch 时刻）导出 terminal latch candidate latency 与 BEFORE/AT/AFTER operation-deadline 关系；不把它们自动判作拒绝或资格违反。v2快照 `outputs/rdinp-v3b0-clock-qualification-v3-operation-ledger-reducer-check-v2-20260924.json` SHA-256 `CA9E43E43EB1D6819BFFB79F85F91DC6D37C7F7FFB913F9F6EB0B12F991DABB3`，14/14测试通过。一个合成样例中语义R=70,000,000ns，但terminal-latch候选延迟=70,001,000ns，显示采样终点选择可能改变 Rmax 结论。此修订不改 UDP wire Schema，也不声称真实 endpoint 的 CAS、线程安全或事件采样有效。

### 15. 2026-09-24 追加：PROBE提交与FINISH读可见性偏序（synthetic only）

新增有限交错模型 `outputs/analyze_rdinp_v3b0_finish_visibility_interleavings.py`，枚举 PROBE 验证、状态提交、响应发送、客户端接收/FINISH发送、服务端 FINISH接收/状态读取/终态锁存的偏序。结果 `outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v1-20260924.json`；分析器 SHA-256 `C5C460691397725EC57CA7005127D12157A7FC510E924B622D2CF5B1251C9DA7`，结果 SHA-256 `51E599F58F8D58C7380F8489C798F2ED18EC951D4F4B0B7392100842DD5D0390`，focused tests 4/4 通过。

在该单 PROBE 模型里，若成功响应先于状态提交，27 个合法交错有 13 个出现“客户端已收到成功响应、FINISH读取仍不可见”的假拒绝窗口。将状态 commit 排在响应发送之前，并让 FINISH 对同一线性一致状态读取后，该窗口为0/1；但若 FINISH 从最终一致副本读，仍有2/7个交错读到陈旧状态。候选设计因此要同时保证“提交先于成功响应”和“FINISH读具备有界 read-your-writes/线性一致性”，或等待提交水位、超时 fail closed；完整状态快照与终态 latch 对并发更新的串行化仍须单独实现与验证。此有限偏序模型不是服务端存储、端点线程或网络测试，D11及存储合同仍为 OPEN，未授权任何服务器/Windows运行。

其 v2 将模型扩大为两个相互独立的 PROBE 更新，并枚举各自的 validate/commit/response/receive 与 FINISH send/receive/read/latch 的所有偏序交错。分析器 `outputs/analyze_rdinp_v3b0_finish_visibility_interleavings_v2.py` 的 SHA-256 为 `47CAAD9E0C0FCCBDF28FDEFE820B64D8397ECCD873C5B24B4F5B968A50D908FC`；结果 `outputs/rdinp-v3b0-finish-visibility-interleaving-analysis-v2-20260924.json` 的 SHA-256 为 `8D2B04ACADB3A3EAC5002416843CFF6E8DB1B9D9137516024C8C8E18F5920443`，新增 focused tests 4/4。commit-before-send + 线性一致读的70个合法交错均在FINISH读到2/2；commit-before-send + 最终一致副本的6,692个交错中，2,492个读到少于2个已确认样本（可见0/1/2个的交错数分别为420/2,072/4,200）。在1,316个最终一致副本交错中，读到的可见样本数还会在读取与 terminal latch 之间改变。该数量只描述本模型拓扑调度，不是事件概率。它把 D11 进一步收窄为必须决定 FINISH 的状态快照到底在线性 read 还是 atomic terminal latch 点生效：若 read 是决策点，之后 latch 应不可变地保存该结果；若 latch 是决策点，则状态完整性读取与 PROBE 更新需要原子或可串行化。模型尚未实现真实锁/事务，不把任何候选变成已选协议语义。

### 16. 2026-09-24 追加：候选 profile 对齐及 v20 内容绑定快照（synthetic only；历史）

将 interface draft §5.1 的未决边界收敛为可评审语义：区分 RTO 重试触发与旧 attempt 退役；把 qualification cutoff 与 wire-level 接收规则分开记录；并将 receive、semantic decision、terminal latch 分为独立本机事件。每个逻辑操作只允许一个原子 terminal winner；迟到/重复/冲突证据按候选一致性规则处理。候选 B 在所选线性化点到达 RTO cutoff 时退役该 attempt；本候选配 L2，故由 terminal-latch monotonic timestamp 在同一锁临界区参与 cutoff/deadline 比较，等于或越界即不能胜出。客户端候选 L2 在同一 latch 锁临界区分配 operation-local ordinal；服务端候选 S1 要求 PROBE 持久提交先于成功响应，FINISH 的完整性读取与终态 latch 具备线性一致/可串行化语义。该措辞是审查候选，不表示 D11 已批准或真实并发实现已证明。

新增机器可读 profile `outputs/rdinp-v3b0-qualification-candidate-profile-v1-20260924.json` 及闭合 Draft 2020-12 schema、validator、9项 profile tests。profile 采用候选 B+L2+S1；它明确 `approved=false`、`formalHostRunAllowed=false`、`qualificationEligible=false`，且要求运行上界仍为空/未证明时 fail closed。候选还纳入 V2 四类失败修正：最终化报文过大、端口过滤漏掉 IPv4 非首片、tcpdump PID/退出/marker 生命周期不完整、固定发送数混淆设计发送与重试。分析器要求对 IPv4 非首片作显式捕获、拒绝任何观察到的分片，并限制应用负载；这些均未在目标 Linux tcpdump 上实测。

validator 报告结构有效、profile 状态为 `CANDIDATE_FOR_REVIEW`，但不授权主机运行。六模块本地聚焦回归共74/74通过；聚合器/builder/profile快照子集为42/42。v20 内容绑定快照及其校验结果现作为历史保留；v19及更早快照亦保留作历史。快照与全部测试仍是本地 synthetic/interface/schema 证据，不是主机、网络、统计或批准资格。

### 17. 2026-09-24 追加：V2 固定发送数缺陷与候选重试账本修正（synthetic only；历史）

对 V2 实现复核发现：冻结计划把 `expectedClientProbeSends` 固定总数作为精确门禁，但客户端实际上按 ACK 与 RTO 动态重试。若发生额外但仍处于注册丢失界内的传输丢失，客户端可以合法多发一次；固定总数门禁却会仅因发送数增加而拒绝该操作，混淆了“预注册注入故障”和“运行中实际重试”。V2 的正式证据因此不应套用新的重试语义作追溯重判。

新增本地参考模型 `outputs/rdinp_v3b0_attempt_accounting.py` 与 7 项基础测试 `outputs/test_rdinp_v3b0_attempt_accounting.py`，并把候选规则写入 profile 的 `retryAccounting` 及 preregistration draft：冻结故障注入以方向×attempt 多重集精确核验；实际发送从端点账本读取，attempt 从 1 连续且不超过冻结 maxAttempts，实际 retry 数由发送数减一导出；规划注入丢失与非规划丢失分开计数，并从实际账本重算每方向最长连续丢失；不设固定总发送数门禁；每个预注册逻辑操作始终贡献分母一项，包括 fail-closed、超时和证据不完整项。多出的重试仅在符合冻结 attempt cap、RTO、deadline 与方向连续丢失界时允许；超过 B 或无法关联的记录会使资格失败，但不得删出分母。该章节的 v21 快照现作为历史版本保留。

### 18. 2026-09-24 追加：B=2/A=9 有界重试穷举复核与 v22 快照（synthetic only；历史）

在 v21 账本模型上增加穷举测试：对每次尝试枚举请求丢失、请求交付但响应丢失、双向交付成功三种转移，并在第一次双向交付后终止；覆盖 1 至 9 次 attempt 共 1,533 条有限轨迹。每条轨迹均检查方向连续丢失上界、是否仅在成功 attempt 可报成功、attempt cap，以及无论轨迹有效与否分母贡献恒为一。B=2/A=9 条件下有 39 条合法成功轨迹，全部被接受；合法 attempt-9 fail-closed 轨迹为 0，所有超过 B 的成功声明均被拒绝。该有限模型结论仅针对其 stop-and-wait、单请求/响应 attempt 语义，不替代端点状态机、RTO/D/Rmax 时间证明或任意运行环境证明。

现有 8 项 attempt-accounting 测试（含该穷举用例）通过；七模块聚焦回归 83/83；aggregator/builder/profile/retry-accounting 内容绑定子集 51/51。v22 快照及其测试记录现作为历史版本保留。

### 19. 2026-09-24 追加：故障计划绑定 logical operation identity 与 v23 快照（synthetic only；历史）

复核发现 preregistration draft 已要求故障 schedule 以 `(logicalOperation, direction, attempt)` 精确绑定，但此前候选 profile 的枚举仅写方向×attempt，表达粒度不足。候选 profile/schema 现要求 `plannedFaultEventIdentity=LOGICAL_OPERATION_ID_DIRECTION_ATTEMPT` 及 `plannedFaultActivation=EXACT_LOGICAL_OPERATION_DIRECTION_ATTEMPT_MULTISET`。参考模型是按单一 `logicalOperationId` 调用；计划 fault rows、trace identity 与每条 attempt outcome 必须属于同一操作，否则 accounting/activation gates fail closed。新负例证明 operation-B 的同方向同 attempt 丢包不能满足 operation-A 的故障计划。故障注入与观察到的实际发送账本仍分开核验，不设固定总发送数门禁；所有预注册操作保留在分母。

本地 profile 与 attempt accounting 检查 19/19 通过；七模块聚焦回归 84/84；aggregator/builder/profile/retry-accounting 内容绑定子集 52/52。v23 快照及其检验现作为历史版本保留。

该改动仍是 synthetic-only 候选，没有在生产端点或 relay 中验证事件归属，也未编辑/重判历史 V2 数据。D/Rmax 运行上界、D1–D11 决策/审批、Linux/Windows 实现、终态存储、PCAP 和统计资格范围仍未解决；profile 仍为 `CANDIDATE_FOR_REVIEW`、`formalHostRunAllowed=false`。用户协调与必要决策完成前，不运行正式跨主机资格矩阵。

### 20. 2026-09-24 追加：故障事件全身份绑定与 v24 快照（synthetic only；历史）

继续将候选 profile 与 preregistration/interface 对齐：故障注入多重集键细化为 `(trialId, logicalOperationId, messageType, direction, attemptReference)`。请求包使用 `messageAttempt`，响应包使用 `responseToAttempt`；adapter 必须把二者归一到实际被丢弃报文所对应的 attempt，计划与观测账本均保留原字段以便复核。参考模型的每次调用限定到一个冻结 trial/逻辑操作及 request/response message type；不一致身份、跨 trial/操作或错消息类型均令 fault activation fail closed。对应 profile/schema/validator 和反例测试现已更新。

本地 profile 与 attempt accounting 检查 20/20 通过；七模块聚焦回归 85/85；aggregator/builder/profile/retry-accounting 内容绑定子集 53/53。v24 快照及其检验现作为历史版本保留。

此修正仍未落实到 Linux relay 或两端 wire schemas，亦未用真实 endpoint ledger/PCAP 验证；它只是把冻结前要实现的 fault key 显式化。运行时 `8×D+Rmax<RTO`、owner decisions、durable S1 storage、host cleanup and capture gates、预注册统计范围仍开放。profile 继续标记 `CANDIDATE_FOR_REVIEW`，禁止据此开启正式跨主机资格矩阵。

### 21. 2026-09-24 追加：预注册 fault key 完整对齐与 v25 快照（synthetic only；historical）

检查 profile 与 preregistration draft 的历史文字后发现，故障键虽已含 trial/operation/message type，但 preregistration 的前置规则仍写成缩略三元组，且只要求方向×attempt 计数。现已修正预注册文字：在已固定的 run/attempt/plan 范围内，事件键为 `(trialId, logicalOperationId, messageType, direction, attemptReference)`；request 的 `messageAttempt` 和 response 的 `responseToAttempt` 必须映射到被丢弃的数据报 attempt，保留原字段，并对完整身份多重集做精确对账。

profile/schema/validator 和参考模型已同步该合同。profile/attempt-accounting focused tests 20/20；七模块聚焦回归 85/85；内容绑定子集 53/53。最新快照 `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v25-20260924.json` SHA-256 `3dddccb421d47d9cc49cde4aca0c4ccdbd971946cdc956460849d5fa2bf3ac88`，输入依赖复算不匹配为0；绑定的 preregistration draft SHA-256 `afeaad3e523b5c4cfa4c4fa7a09ea24e5a4ebb593e0227736d34526090b9b8c4`，运行时 Python 3.13.9 / jsonschema 4.25.0。v10–v24 均保留为历史快照。

这只解决候选规则的文字/机器约束一致性；还未实现 Linux relay 的完整故障事件日志与原始包字段映射，也未进行端点账本、pcap、存储崩溃恢复或 D/Rmax 上界验证。审批与执行环境门禁均未解除，禁止以该 synthetic 快照启动正式跨主机试验。

该改动仍是 synthetic-only 候选，没有编辑或重跑历史 V2 证据，也未在真实端点验证 ledger 行为。研究负责人仍须决定是否采纳此规则并裁决 D1–D11 与授权/来源证明；运行上界 `8×D + Rmax < RTO` 仍未证明，还需真实 Linux/Windows 双端实现、线性一致终态存储、PID/capture/drain 与完整 PCAP 验证，以及冻结抽样单位、运行域和统计/确定性声明范围。未完成这些门槛并经用户协调两端前，不得启动正式跨主机资格矩阵，V3-B0 仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。

### 22. 2026-09-24 追加：原始 relay-event 对账与总账本 fail-closed 门禁（v29；synthetic only）

继续核查 v25 的完整故障键后发现，其把 `messageAttempt`/`responseToAttempt` 分别概括为 request/response 字段，忽略了由 server 发送的 `B0_TRANSFER_CHUNK` 在其闭合 Schema 中仍使用 `messageAttempt`。现新增候选机器映射 `outputs/rdinp-v3b0-message-attempt-reference-map-v1-20260924.json`：覆盖全部24种注册消息类型，逐项绑定 direction、attempt 字段及来源 Schema SHA-256；规范化规则为从该 messageType 的 pinned Schema 字段读取原值，同时在原始证据中保留字段名和值。`B0_TRANSFER_CHUNK` 是方向不能推断 attempt 字段的显式反例。`outputs/test_rdinp_v3b0_message_attempt_reference_map.py` 对24种类型与8份来源 Schema 做覆盖、闭合必需字段、hash pin、接口方向和候选 profile 绑定检查；新增的测试没有解析真实运行时包。

预注册草案与接口草案已经同步：fault key 的 attempt 来源必须按具体消息 Schema，而不是仅按 request/response 或 sender direction 判断。reference accounting model 现会 hash-pin 映射文件与其所引8份Schema，校验 planned event 的原始 `attemptField` 和实际物理 direction；同时要求独立 `observedFaultEvents`，逐条保存 messageType、direction、attemptField、attemptReference 和 faultClass，分别将预注册计划、实际 observed PLANNED/UNPLANNED 事件与逐 attempt outcome 多重集对账。验证器不再从 planned schedule 或 abstract outcome 合成“实际 relay 已丢包”的记录；缺行、重复、改字段/方向/类型/attempt/classification 均 fail closed。v29 进一步修正总账本 valid 判定：原始事件缺失或任何激活对账失败时，`attemptAccountingValid` 也必须为 false，不能只让资格子门失败。测试还覆盖 S2C `B0_TRANSFER_CHUNK` 使用 `messageAttempt` 的完整故障路径。该功能仍只是候选参考模型，不是 Linux relay 或真实端点 ledger 实现。映射仍为 `CANDIDATE_FOR_REVIEW`，未冻结且尚未由 Linux/Windows 端点、relay event ledger 或 PCAP 验证。profile/schema/validator/test 继续绑定同一映射 ID 与规范化标识。

八模块本地聚焦回归为93/93；aggregator/builder/profile/retry-accounting/attempt-reference-map 内容绑定子集为61/61。当前 v29 快照 `outputs/rdinp-v3b0-clock-qualification-v3-block-plan-aggregation-check-v29-20260924.json` SHA-256 `a38ab65f15de056a47dca63655bf6dd7d5094efc1ceb08ea1d02ab53a09f797c`；其42项输入摘要复算全部匹配，明确绑定 raw-event accounting model/test、8份消息 Schema、映射表与映射测试。运行环境 Python 3.13.9 / jsonschema 4.25.0。当前 preregistration draft SHA-256 `7ede48506b7983c1eb177e236fb254ffb37756ad7ed6e42393da8108765ae3df`，interface draft SHA-256 `071bc12d456d9dffd7de7f468de8d8a518d311b706e9cdac7068b74249748893`。v10–v28均保留为历史快照；v29仍仅是本地 synthetic/schema 证据，不表示研究负责人批准、端点符合性、网络资格或时序资格。

继续阻塞：研究负责人须裁决 D1–D11 及授权/来源证明；须评估或证明严格条件 `8×D + Rmax < RTO` 的运行时上界；需真实 Linux/Windows 双端实现、线性一致终态存储、PID/capture/drain 与完整PCAP验证；还须冻结抽样单位、运行域和统计/确定性声明范围。未完成并经用户协调两端前，禁止以该候选启动正式跨主机资格矩阵，V3-B0仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
