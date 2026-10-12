# 对当前研究草案的第二遍对抗审查

RESEARCH_DRAFT；同一研究者换审查视角的独立复核，不冒称外部审稿人、第二组织或形式化工具验证。无新协议运行。以下是对原始代码及本轮草案交叉检查的增量，不重复创建历史审计结论。

## 高价值发现与修订

| ID | 最小轨迹/矛盾 | 对应事实 | 本轮处理与仍缺 |
|---|---|---|---|
| CE17 | 空DB先到INTENT_REPLAY，或RESERVED先到COMMIT_REPLAY，可首次生效 | resource_ledger.py:380–451/454–519，无phase前置guard；signed_http_request_v3的前置资格为false | 候选加入持久processed-phase guard；G6选择/正式实现/后续证据仍缺 |
| CE18 | 首COMMIT成功回执已收，第二确认超时 | NEGOTIATION-STATE-MACHINE.md:33保留首回执并RECOVERY_REQUIRED | 修订草案把确认完成与效果知识分轴；不新增正式枚举 |
| CE3扩展 | 最终deadline到期才触发timeout，发布耗时非零 | 当前trace只检terminalAt数字；没有实际scheduler | 成功cutoff与失败触发/dispatch/publish必须共用预算；预留会缩短可用阶段窗口 |
| CE10 | COMMIT先发、commitPossible后落盘，间隙crash | 原材料无完整客户端write-ahead路径 | 草案要求发前durable标记；Δ中计成本，允许保守假阳性 |
| CE11扩展 | check后hash/SQL/event/attempt/fsync跨expiry | ledger最后检查并非durable时点；audit at_ns在commit前 | guard覆盖整个尾段；审计事件不改称effect linearization |
| CE14扩展 | JSON排版变而JCS相同 | ledger记录逻辑对象SHA，不是wireSHA | 分开raw与JCS身份；source包不得把前者推成后者 |

CE1–CE16及具体来源/选项见DECISION-REGISTER；本表没有新执行结果。

## 反驳本轮候选的检查

1. **T1与过期problem相容吗？**只有成功分支lease覆盖且服务存活/处理受界时，逐到达才保证可推进业务响应。410只是线索，不能算使阶段成功的response。候选已补充这一前提；未将其当物理丢包。
2. **非退役是否接纳前阶段迟到winner？**否。attempt保留只到自身不可变phase cutoff；phase已winner后所有其它候选只存证据。服务端旧请求可稳定读回，但不能令客户端倒退阶段。
3. **严格阶段是否破坏重放？**若以“当前phase必须相等”一刀切，会破坏迟到INITIAL及重启后读回。候选只限制首次状态转换，既存合法结果仍可回复；processed-phase并非received-phase。
4. **提交异常能否立即签NOT_APPLIED？**不能。SQLite commit异常可能需重新读取持久状态；不可先猜测失败再允许另键资源操作。永久未应用声明要求原操作未来也不可再应用。
5. **两份回执是否必要的安全证明？**不是。单权威至多一次来自事务/身份/授权，不来自多读一次；双读只提供指定确认合同。不得把二次确认包装为共识、分布式原子提交或共同知识。
6. **R3跨时钟引理是否偷偷给了同步资格？**没有。真实时间仅用于证明，ρ来源未资格；当前timeline还是caller-labelled共享域。引理可减少未来绝对offset依赖，不能把已保存记录换算成新时钟证据。
7. **容量变化是否把U<=Q当不变量？**没有。admin可降准入Q；保护P固定，真正不变量U<=P。confirmed持续占用，未定义释放它的应用生命周期不在本轮自动增加功能。
8. **身份能否跨新negotiation去重？**现有合同键为negotiation/intent/initiator；换negotiation会视作新逻辑操作。候选不声称跨任意新键exactly-once业务。UNKNOWN不得盲换键；若论文要全局intentId唯一，另须明确改变键/保留策略，不自动纳入A。
9. **预算能否跨HTTP到IP包数？**不能。逻辑请求/响应计数与TCP retransmission/segment分开。保证客户端至多A个注册发送还需取消透明HTTP retry/redirect；网络dup不在no-dup条件内。
10. **归档是否认证执行？**没有。字节/结果复算、source版本匹配与真实运行者/机器认证不同；七项测试的退出码是保存记录，不是本轮重现。
11. **R3是否循环证明commit存在？**初稿易被误读。已修订为成功之后的覆盖引理，另给R4独立pre-check/lease可准入预算。T_tail过度保守可令所有guard失败；不能用“只要已成功收到响应”证明活性。新增分项来源仍未资格。
12. **防重放是否吞掉合法幂等响应？**一般nonce-used即丢弃会破坏逐有效到达回复义务；候选区分相同attempt合法raw重放与跨attempt复用nonce。现有ledger局部已有这个区分，未来端点不得在前置通用中间件把它破坏。热换钥/时效窗口不能静默缩短attempt eligibility。

## 论文价值与不确定性

可辩护的候选贡献组合：双向连续丢包的乘积预算及四阶段/截止组合；把资源至多一次与未知效果、lease尾段区分；将签名/逐事件/资源/版本证据按claim分层。以上是论文组织建议，不是“已新颖/必可发表”的判定。文献新颖性检索未在本轮执行，无法认证首次提出；当前没有实证性能对比或指定域资格。

最高ROI：先消除G1/G5时间事件矛盾和G4错误否定，再统一G3/G6端点合同，最后接同一次运行证据。最低ROI：再增一个只验证自报字段的审计器、第三承载、全套新D7统计系统、多方扩展或不断加合成样例。这些不会替代A2实际双端。

## 结论

草案完成了可审阅的修正，但A1–A7没有因本文变为通过。remaining safety不是无限堆假设：事务/信任/时钟来源必须可检查，违反时fail closed或UNKNOWN，不能静默标成成功。Owner未批准前只能继续文件复核、证明与隔离草案；所有正式变更/原测试仍冻结。
