# G1–G6 候选语义研究与决策登记

状态：RESEARCH_DRAFT / OWNER_APPROVAL_REQUIRED；没有一个推荐在本轮被视为已批准。已批准的是双边/单权威/A优先/主张分层/冻结实验。下列包为相互兼容的最小候选；字母仅沿各自原卡，不把D11的A与完成等级A混淆。

## G1：重试、winner、截止

事实：总规范§4和四阶段证明令C从计划发送到可裁决；v30只把selected receive等于completed；迟到卡v2要求R2+L2但没有自动批准attempt退役。D11登记§A/B允许两种生命周期，§B+L2+S1只是旧建议。

反例CE1：每阶段R=50,C=70,A=9,D=480。请求k于50k发送、所有响应均于50k+70完成验证/latch，无丢包。若每attempt于发送+50退役，则9条响应全部无资格，最后470虽小于480也失败。丢包/原C界均成立。不能用旧乘积界证明这一退役策略活性。

推荐：RTO只触发下一个发送；已发送attempt保持候选至不可变phase截止，R2完整验证后L2唯一原子winner。C覆盖实际发送抖动、往返、验签和latch，或分项明确相加；总终态发布另计V。同timestamp必须串行ordinal，不能伪造事件真实次序。首个有效锁存者胜出，非首个物理收件者；冲突权威证据是审计/隔离事件，不改写已发布终态。

替代：即时退役+L2，必须重算或约束send-to-latch的硬界严格小于退役窗口（只增加attempt数不能解决CE1）；更长固定attempt窗口也是额外合同。Ingress admission reserve仅是优化，不代替实际latch检查。

额外反例CE2：ingress0/verify1/latch2/deadline2，验证及时但锁存不及时。CE3：timeout处理在deadline之后才获调度，原文“deadline前本机终止”不能由定时器设置推出。推荐区分成功latch截止、失败触发截止、终态发布截止，列J_fail和V_fail；不可用无界OS暂停隐藏CE3。

影响：保留原A=(Bq+1)(Br+1)计数证明的可用性，但C要包含所选事件；需要客户端串行器、事件字段和预算同版更新。Owner必须批准。可独立推进：本轮证明/伪代码/静态映射，不启动实现。

## G2：过期 INTENT 与幂等

事实：状态机输入段绝对MUST重放；resource_ledger.py handle_intent约380/399行在EXPIRED返回错误；EXPIRED也可由boot变化导致，故不能只用“lease比deadline长”排除。

反例CE4：第一次OFFER持久且客户端收；重启使预约EXPIRED；同逻辑REPLAY得到410。绝对原决定MUST与实现不相容。反例CE5：把410当RESOURCE_REJECTED，COMMIT曾发而已持久成功的另一路径可产生错误的未提交推论。

推荐原卡C的精化：REJECTED与CONFIRMED的历史决定/回执保持稳定；仍RESERVED时同业务fingerprint重放原决定，不能续租；EXPIRED的旧OFFER不得作为新承诺，返回非权威problem。过期/boot失效只限制仍tentative预约，不把已CONFIRMED历史回执也按lease抹掉。错误仅停止该阶段，不变成资源拒绝；是否COMMIT可能送出决定本地unknown类别。

统一错误草案：400结构/路由、401/403认证授权、409已认证幂等/绑定冲突、410过期线索、500内部损坏/可用性。均不能推进权威资源终态；未认证错误不得驱动新资源操作。只冻结稳定problem type/retryable分类，error detail不得泄露其它主体预约。HTTP认证本身也不等于业务未生效证明。

替代A始终返回历史OFFER：必须明确非新授权及COMMIT仍检查有效lease；会更容易误读、无额外活性。替代B新增签名失效状态：信息更清晰，但新增wire枚举和恢复合同。推荐C最小；Owner必选，独立可推进错误映射设计。

## G3：timingContractDigest

事实：主Schema必填、主入口timingContractDigestVerified=false、账本仅纳入fingerprint。已有timing-contract-b-candidate/timing_contract.py定义域+JCS的独立提案，但未接入上游验签/资源准入。故“已有前像候选”≠主合同已经定义或执行。

反例CE6：同plan及Profile、不同V_C或不同latch/retirement解释，两端均签署占位aaaaaaaa；主验签/Schema不会证明解释一致。反例CE7：Profile含timing digest而timing contract又含Profile digest，会产生循环前像。

推荐原卡B，版本化复用独立前像思想而不原样批准旧9字段：精确域分离、闭合对象、整数-only JCS、单位、plan原bytes SHA、独立policy/Profile digest、成功与失败publish预算、selected event/retirement及资源尾段/cleanup假设的绑定来源。policy/Profile定义这些项则合同只引用其digest，避免两个地方重复且不一致。前像图必须无环；配置信任通过独立release封套绑定，不让trust文件反向循环。

新增候选的确切前像见CANDIDATE-CONTRACT-DRAFT.md。qualified/approved之类不能由对端自报true构成认证；本地候选参数复算始终不是硬界资格。

替代A删字段并证明全部条件已被plan+Profile覆盖，wire兼容破坏但更小；C保留标签最易误读且没有额外一致性。Owner必选，已完成无环草案，可独立进行文档/人工校对，不能将新前像用于正式消息。

## G4：未知效果与恢复

事实：OpenAPI COMMIT 200含COMMIT_NOT_APPLIED；trace严格限原总deadline；当前lease2100>terminal2000，签名未提交回执在到期后可产生但不是按时业务拒绝。

反例CE8：COMMIT数据库已提交，响应丢失，客户端deadline；本地timeout与服务端CONFIRMED并存。反例CE9：原总deadline2000，等待2100租约后拿未提交回执并回填terminalAt1999，是补造及时性。

推荐原卡A：本版只承诺有界正常协商与本地UNKNOWN终止；不承诺自动在线关闭RECOVERY_REQUIRED。离线恢复证据单独append，不重写原终态，不倒填时间；不把原POST的恢复200描述当作互操作恢复协议。未提交回执还依赖单一权威无旁路与记录保留，不仅签名形状。

新增安全义务CE10：先发送COMMIT后才落盘commitPossible，崩溃后读到false可能错误重试独立提交。推荐在网络egress之前durably置commitPossible并保留完整操作键；允许假阳性unknown，不允许假阴性。本机崩溃期间不承诺按时发布；同进程重启不能重开同一次deadline或重用新逻辑键继续盲提交。

替代B复用COMMIT恢复：需新profile/预算/留存/nonce规则；C显式query/result：范围最大，留后续。Owner必选；安全分析与离线设计不等待批准。

## G5：资源权威、线性化与lease

事实：BEGIN IMMEDIATE串行写；_used包括RESERVED+CONFIRMED；handle_commit最终检查约495后执行digest/SQL/event/identity insert，直到_transaction约143才commit。原tail-v2保存严格边界反例；expire_due惰性。单权威不是实际CPU/带宽控制器。

反例CE11：final check=e-1，durable return=e或e+1，CONFIRMED且once-only，严格durable<expiry仍失败。状态安全与及时提交是不同命题。反例CE12：expiry后永无新调用，则lazy cleanup永不运行，J无有限上界。反例CE13：外部controller先申请、DB rollback，若无共同原子/补偿便可遗留效果；SQLite不变量不覆盖它。

默认建议：本版资源只定义SQLite逻辑配额；所有新资源授权、幂等登记、决定/回执和效果journal处于同事务；CONFIRMED不受tentative cleanup影响。保留strict durable-before-expiry为**条件性质**，候选在不可逆转换前检查t_check+T_tail+epsilon<expiry，T_tail覆盖摘要/SQL/event/attempt登记/fsync/全部尾段；B以后证明来源。超界则不新提交；事务提交状态未知时不能生成NOT_APPLIED。期限达不到不回滚一个可能已经持久成功的效果。主动cleanup只在解除实现冻结后实现，条件J+X<=G仍显式；进程无界停机时不作按期释放保证。

替代：以事务内最终授权检查作为lease admission点，不承诺durable completion<expiry，仍必须持久后回复并在事务内保留配额。这能免除strict-tail时间安全义务，但**改变当前论文/规范承诺**，不能静默采用；guard失败仍需expiry/幂等互斥。真正外部controller为另一路，当前不推荐。

新增时间域约束：本机boot绑定、相同boot单调非递减、单位/范围检查；当前safe integer纳秒上限约104.25天，范围失效须拒绝准入，不可归零伪装新boot。int(time.monotonic()*1e9)不是精确纳秒采样，今后实现建议time.monotonic_ns；二者都不自动获得clock资格。

复审增量：tail guard的安全性不等于guard可通过。L小于完整tail预留会使所有提交拒绝，即使实际耗时短。PROOF-OBLIGATIONS的R4给出非循环的最迟check+tail lease准入条件；只有总C而无请求/排队到check分项来源时，该正常提交活性仍OPEN，必须重算profile而非藏入假设。

Owner须决定逻辑配额与strict-tail/authorization-point策略；没有批准不能实现新guard/清理/时间源。可独立推导资源归纳与尾段条件。

## G6：承载、信任与版本

事实：signed_http_request_v3明确无listener、trust/nonce policy或事务；safeToApplyResourceEffect永远false。已有HTTP API不等于双端。JSON签名样例曾超过1400 bytes；HTTP/TCP的分段/重传不能套UDP数据报上限。

反例CE14：相同有效请求JSON换排版，JCS hash相同但wire不同；账本JCS幂等不能证明同attempt wire不变。反例CE15：一个HTTP消息分3段且TCP重传，2ΣA只能约束逻辑endpoint消息，不约束IP包数。反例CE16：调用者任意提供kid/public key，验签成功不等于该key有资源准入权。

推荐一个A实现面：HTTP+JSON+detached ES256 JWS，显式静态测试信任清单与双方角色/资源授权、固定plan/Profile/contract SHA；无redirect、无透明应用重试，严格URL解码/长度/方向门禁。同attempt复用缓存raw，服务端wire摘要需单独持久而非只JCS。TCP/IP封包不是2ΣA逻辑消息界；不声称constrained UDP或真实MTU资格。旧maxWireDatagrams命名应同版澄清或换成逻辑消息上限，不能保持错误单位。

静态增量CE17：resource_ledger.py:185–196只检查消息族、身份和attempt上限；380–451的missing-row分支没有INITIAL前置条件，454–519的首次commit分支也未要求phase为COMMIT_INITIAL。因而合法形状、已认证的INTENT_REPLAY可先建预约，COMMIT_REPLAY可在RESERVED上首次提交。这不是本轮执行结果，也不证明诚实客户端的四阶段流失败；它证明账本库并未实现服务端四阶段强制。signed_http_request_v3的operationPrerequisitesVerified=false与此边界一致。

联合最小建议：未来endpoint在同一权威事务记录“已处理前置阶段”。INTENT_REPLAY不得新建缺失预约；COMMIT_INITIAL首次应用要求已有INTENT_REPLAY处理记录；COMMIT_REPLAY只重放既存COMMIT结果，不首次应用。历史INITIAL迟到与合法已完成阶段重放仍可读同体，不得为严格顺序而破坏幂等。服务端“处理过”不等于客户端“收到了”，不声称共同知识。替代为只约束诚实客户端并公开服务端阶段宽松；成本较小但不得写成服务端强制合同。这一子选择归G6/A2，Owner须批准。

版本采用不可变内容manifest，HEAD=null；发布封套绑定spec/schema/API/代码/依赖/信任配置与审批记录；hash不证明审批/执行。静态配置有明确有效范围，不声称生产PKI/轮换/撤销。禁止把测试临时密钥当生产信任。

安全/活性联合约束：合法same-attempt nonce重放读同体并响应，不能被通用anti-replay中间件吞掉；不同attempt复用nonce拒绝。最小A不做自动墓碑pruning/热换钥。若未来按createdAt/签名TTL拒绝，须给可信时间模式与覆盖完整eligibility窗口；目前Schema date-time/验签成功不提供该来源。

替代UDP/CBOR：需新端点/分片/capture预算，违背当前最小A ROI；HTTP+COSE可用但增加第二承载无必需收益。Owner须选承载、单签名格式与版本策略；静态审查已完成。

## 联合兼容性和批准边界

推荐组合：G1非退役R2+L2、G2-C精化、G3-B无环前像、G4-A未知终止、G5逻辑配额+条件strict-tail、G6单HTTP/JWS+内容来源。它保留四阶段，不新增多方/在线恢复/第三承载。

不能混用：G1即时退役与原R<C参数；G2-C却把所有历史回执也作废；G4离线恢复却在OpenAPI承诺有界在线恢复；G5用DB无超售推导tail及时；G6用HTTP证明UDP包数。所有数值仍未批准。Owner具体签核入口见OWNER-DECISION-PACKAGE.md。

独立复审补充CE18：首个合法COMMIT成功回执已到达，第二确认阶段超时。依现有状态机仍为RECOVERY_REQUIRED，但资源已提交有权威证据，并非“效果未知”。候选保留现有wire终态，另在本地证据区分协议完成状态与效果知识（已提交/权威未提交/未知）；未完成确认不得丢弃首回执。冲突决定即使尚未发COMMIT也必须走RECOVERY_REQUIRED，而非一律ASSUMPTION_BOUND_EXCEEDED。此精化归G4，不能借新增本地证据字段偷改正式终态枚举。
