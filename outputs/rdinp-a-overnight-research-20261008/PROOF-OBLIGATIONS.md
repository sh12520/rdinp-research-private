# 条件式正确性：证明草案、反例与尚未证明项

状态RESEARCH_DRAFT。下列数学推导未由形式化证明器验证，也不是当前代码符合性的证明。本轮没有新协议执行或枚举；例子为纸面执行轨迹，引用的旧有限测试仍保持旧身份。

## 0. 命题域与证据分级

M：纸面引理及给定抽象模型内的推导。
C：额外、具体且可核查前提成立时的条件命题；前提尚无指定运行域资格。
F：现存有限测试/保存结果支持，不能泛化为全实现证明。
O：尚未闭合或当前证据不能证明。

对象：一对固定主体、一份固定业务意图、一处非Byzantine逻辑配额权威；并发的其它双边意图只能通过同权威串行事务进入。签名不可伪造、授权配置正确、存储事务正确且无旁路改写是C前提，不是本轮已证明事实。物理资源损坏、恶意整库改写、多个权威/共识、无界停机不纳入。

## 1. T1 单阶段往返：一般计数证明（M/C）

设请求实际发送序列至多连续Bq个未到达，响应实际发送序列至多连续Br个未到达；每个到达且符合本阶段合同的请求恰好产生一个关联响应，无网络应用层复制。attempt有效至phase绝对截止，不因RTO退役。

令K=(Bq+1)(Br+1)。若前K请求中还无可达响应，每块Bq+1请求至少一个到达，至少产生Br+1响应；这些响应不可能全丢，矛盾。因此K请求充分。对K-1构造：每个有效请求前丢Bq请求，丢前Br响应，剩余不足以强制第Br+1个响应；故最坏K紧。若协议已因有效响应停止，已成功无需发送完K。

此证明不需要response完成顺序与request顺序相同，但必须对实际response发送序列施加界，且每个必达响应最终有界产生。dup/suppression、invalid请求、服务器拒绝准入、处理无界或签名无效均不满足前提，不可冒充物理response drop。

若send-to-verified-latch完整界为C，计划第k请求s+kR，所有执行迟延已含C，则至少一个eligible latch <= s+(K-1)R+C = s+H。H严格小于effective phase cutoff的相对时长方能得到截止前winner。等号失败。

保留attempt到phase截止是充分条件之一，不是唯一实现；即时退役要求每个保证响应的latch严格早于其退役窗口。CE1表明原R50/C70不满足；增加K无济于事。

现状F：旧有限乘积界及v30/Node保存结果。当前没有真实C/丢包界资格，也没有完整端点latch执行证据（O）。

## 2. T2 顺序组合及成功发布（M/C）

定义H_i=(K_i-1)R_i+C_latch_i，Δ_i含客户端阶段winner处理、状态持久、下一请求准备/签名、调度及COMMIT write-ahead标记；V_R/V_C含最终持久发布与输出。

归纳：s_(i+1)<=s_i+H_i+Δ_i。
拒绝发布界 U_R=H_0+Δ_0+H_1+V_R。
提交发布界 U_C=Σ_(0..3)H_i+Σ_(0..2)Δ_i+V_C。
必须U_R<T_R、U_C<T_C，且每个阶段的effective cutoff满足T1；不能只检查最终和。

若失败预留使effective cutoff=min(original phase cutoff, final reserve cutoff)，必须重新用该effective值检查H_i，不能保留原480断言便认为预留无代价。

原例H=470，拒绝响应950、提交响应1910；50/90只是未分配算术余量，不是V来源。旧v30 completed=response receive；若现在C仅到receive，则必须加verify+latch，原470不能照搬。

## 3. T3 失败终止需要不同预算（M/C，当前O）

设失败触发F，最坏timer dispatch J_f，串行失败latch/持久/发布V_f，时间精度裕量ε。F+J_f+V_f+ε<T_final且进程存活/可调度时，失败发布严格早于T_final。证明直接由各事件上界相加。

反例CE3：timer due=100，进程暂停到200，deadline=100，无论timeout逻辑多正确都不能在100前执行。因而无条件“deadline前本机终止”不成立。

成功与timeout共用同一winner/terminal串行器且有不可变deadline。若timeout预先赢了，后来有效响应只存证据，不重写原终态；这可能降低活性，故成功界必须落在失败触发/保留cutoff之前。若不能给J_f，则论文只能保证不接受迟到成功及恢复调度时终止，不能宣称按时发布。

## 4. S1 单权威逻辑资源不超售（M/C）

定义U为所有RESERVED与CONFIRMED的资源向量和，P为固定物理保护预算，Q为新准入预算且Q<=P。
初态U=0。串行事务只有：

- 新reserve x：检查U+x<=Q<=P，原子加入；
- reject/replay：不加资源；
- commit RESERVED→CONFIRMED：U不变；
- expire RESERVED→EXPIRED：U减少非负x；
- admission更新：仅更新Q且Q<=P，U不变；
- boot失效tentative：只减U，CONFIRMED保留。

对已提交事务序列归纳，始终U<=P。不能声称始终U<=Q：管理员可把Q降至已有U以下，只禁止新准入，不能撤销旧保护。transaction中途状态不可被另一个准入事务当作新可用容量。

SQLite serializable/write-lock及持久恢复原子是前提；代码BEGIN IMMEDIATE和旧并发/重开测试提供F而非一般系统证明。外部controller不在U模型内，CE13不可由上述归纳排除。

## 5. S2 至多一次提交和权威决定一致（M/C）

固定业务fingerprint与唯一negotiation键。每个首次提交只能由RESERVED转CONFIRMED，效果journal、receipt和fingerprint与状态同事务提交。其后同fingerprint只读同receipt，不再次执行；不同fingerprint fail closed。EXPIRED从不转回RESERVED/CONFIRMED；REJECTED从不产生OFFER。

事务提交原子、幂等记录不删除/回滚到历史状态、无身份重用/旁路的前提下，归纳可得每个逻辑操作at-most-once effect；客户端验证同authority及稳定digest，不能一边确认REJECTED一边确认COMMITTED。

两次相符签名只检验稳定性，不使恶意authority变诚实、不提供Byzantine共识或共同知识。服务端在第一次COMMIT即可能CONFIRMED，客户端要两次回执才最终COMMITTED；不能要求两端同时latch。

O：真实客户端/服务端的完整路径、raw-wire门禁、阶段前置条件以及实际effect journal绑定。旧SQLite/签名/trace联合证据为F。

## 6. U1 超时不能证明未生效（M）

对客户端构造不可区分历史：
E0：COMMIT未到达服务端；E1：COMMIT已持久应用，但所有回执丢失。
截止前客户端所见均为send记录与无响应，任何只用这些信息的判定相同；若判NOT_APPLIED在E1错，判COMMITTED在E0错。因此正确输出必须UNKNOWN/RECOVERY_REQUIRED或另有权威证据。

COMMIT egress前write-ahead标记可能性使crash恢复保守。若标记后send前crash，会假阳性UNKNOWN但不产生错误否定；若先send再标记，CE10可假阴性。单纯GET terminal/404、410、签名验真但未绑定原reservation，都不能区分E0/E1。

补充U2（M/C）：协议确认未完成不等于效果未知。一个已授权权威签署且绑定本次提交的真实成功回执，在单权威/诚实持久性前提下已提供提交证据；第二回执丢失使四阶段确认未完成，却不抹掉第一份证据（CE18）。因此RECOVERY_REQUIRED须附原证据，不能作为效果UNKNOWN的同义词。矛盾回执则表示前提失败/来源损坏，不能套用此引理挑一份成功。

## 7. R1 expiry/replay/重启（M/C）

tentative到期只释放一次且不可复活；CONFIRMED不走tentative清理。过期INTENT problem不构成新决定，故G2-C可以保留权威决定稳定而不承诺所有状态下返回同OFFER。

进程crash可能已提交或已回滚：按持久状态重读，不按异常猜测。boot变化的单调时间不跨域重用，先原子失效旧tentative、提升epoch；旧confirmed及receipt保留。清理仅在J+X<=G且来源覆盖停机/调度/事务时才有deadline性质。

不在线关闭UNKNOWN的G4-A不损伤S1/S2，但不提供恢复活性。COMMIT_NOT_APPLIED仅在唯一权威知道原操作从未应用且未来不再应用时成立；恢复回执不能与后来接受同一操作共存。

## 8. R2 lease与提交尾段（M/C）

服务器同一boot/clock域内：最后检查t_r、expiry e、整个提交尾段上界T_tail、采样/量化裕量ε。若t_r+T_tail+ε<e且实际durable事件<=t_r+T_tail+ε，则durable<e。单独t_r<e不充分（CE11）。

T_tail必须含当前代码检查后digest、UPDATE、audit clock/event、attempt登记与fsync；把它只测为SQL UPDATE耗时不够。若sqlite commit结果未知，不能自动签署NOT_APPLIED或撤销可能成功的效果。

替代语义以transactional admission-check为lease授权点，则仅证明授权及时，不能推durable及时。该替代需Owner明确收窄，不算修复原strict claim。

## 9. R3 无绝对时钟同步的保守lease覆盖（新M/C）

可以不直接比较服务器/客户端monotonic绝对值。设真实时间u用于证明、不可作为运行观测；两clock持续满足速率1-ρ_c<=dc/du<=1+ρ_c与1-ρ_s<=ds/du<=1+ρ_s，ρ_c<1。服务器lease anchor发生在本次首请求发送之后（因果事实，不是wall clock差）。

若客户端从首阶段开始到对应COMMIT响应latch的时长<=H_client，且服务端durable先于该响应，则从服务器anchor到durable的server-clock时长<=κ H_client，κ=(1+ρ_s)/(1-ρ_c)。推导：真实时长<=客户端时长/(1-ρ_c)，再乘服务器最大速率；anchor晚于首发送只缩短区间。

因此L_server>κ H_client+明确采样误差足以覆盖**已经由该响应证明存在的commit时点**，前提还含完整C、无重启/时钟暂停语义变化。它是时间覆盖引理，不能循环用“已成功响应”的前提证明guard必通过/成功必存在。用全四阶段客户端界作为H更保守；不要把已包含的tail再重复相加。ρ/误差来源仍待B资格，当前不设置数值。本引理不声称当前SHARED_MONOTONIC_CANDIDATE plan已支持此模式；采纳需G3/G5同版变更。

## 10. 证明义务状态汇总

| 性质 | 当前层级 | A尚缺 | B尚缺 |
|---|---|---|---|
| K乘积界/组合加法 | M/C，旧F辅助 | 所选eligibility/latch与端点相符 | 实际loss/C/Δ来源 |
| 不超售/at-most-once | M/C，SQLite旧F | 端点权限/阶段/事务/恢复一体化 | 指定存储/故障域资格 |
| 唯一阶段winner/终态 | 仅候选M | 串行latch+重启持久路径及证据 | 调度/发布时限来源 |
| timeout→UNKNOWN | M不可区分论证 | write-ahead+客户端映射 | 不需网络测量证明逻辑必要性 |
| strict lease commit | M/C；旧F有反例 | 完整tail guard与事件 | T_tail/clock来源 |
| 有界cleanup/失败发布 | M/C；当前O | 主动机制、预算/失效行为 | J/X/J_f/V_f真实来源 |
| source archive | 本轮文件复核 | 最终A同版交付 | 执行/批准身份独立来源 |

没有把本草案的任何M/C变成正式代码已实现或指定域已qualified。

## 11. 服务端阶段强制的独立义务（O）

CE17静态轨迹：空DB收到合法INTENT_REPLAY→handle_intent的missing-row分支可reserve；RESERVED收到合法COMMIT_REPLAY→handle_commit可首次CONFIRMED。没有网络/测试执行；依据代码分支的纸面可达性。S1/S2仍可能成立，但“服务端强制四阶段”不成立。

候选guard的归纳目标：首次OFFER只能INITIAL；首次COMMIT只能COMMIT_INITIAL且有处理过INTENT_REPLAY的持久记录；REPLAY不增加任何新资源效果；已持久结果的合法旧阶段请求只读稳定结果。须和attempt身份同事务，不用内存标记。它不证明客户端确认过OFFER，也不替代响应方授权。

不增加该guard的替代合同可仅承诺诚实客户端按四阶段运行，但须公开库允许REPLAY首效应；不能用transcript审计通过掩盖端点执行路径。审批归G6，不设未经授权的新G7。

## 12. R4 strict-tail guard与活性必须一并检查（新M/C，参数O）

安全guard保守并不自动保持活性。例L=100、声明T_tail=200，即使实际尾段仅1，所有新提交仍会被guard拒绝；“真实C内有响应”不能使拒绝变提交。因此需要独立的lease可准入条件，不能用R3的成功后界倒推成功。

设前两阶段及转换的客户端计划上界S=H0+Δ0+H1+Δ1。COMMIT_INITIAL的K2个计划发送最迟S+(K2-1)R2；实际发送抖动E2为客户端clock预算。令Dq是成功送达请求的真实时间传输上界，P_pre为服务器从入站到最终check的本机预算（含排队/授权/锁等待/前置检查），κ=(server最大速率)/(client最小速率)。lease anchor晚于本次首请求发出。

定义B_check=ceil(κ [S+(K2-1)R2+E2]) + ceil(server最大速率×Dq) + P_pre + sampling_margin，先把plan毫秒乘10^6化为client纳秒，E2同单位，再统一为服务器clock单位；Dq先转为真实纳秒。若L_server>B_check+T_tail+epsilon，且语义前提/响应方存活/无dup/身份与阶段前置成立，则至少一个保证送达的COMMIT在最终check时有足够tail余量；同事务内guard通过并完成一次持久提交。后续合法请求只重放同回执；T1响应loss计数再保证客户端拿到。lease更短时应拒绝profile准入，而不是保留“保证提交”的claim。

这里前缀不以“成功COMMIT响应”定义，因此不循环。代价是需要Dq/P_pre或等价的明确预算分解；只有现有总C而无这类来源，当前不能证明guard可通过。Dq不在本轮给数值/资格；可用保守同域分项合同，但不可把本地最大样本冒充硬界。safe整数计算与向上取整也是实现义务。

完整条件证明现在分三层：guard确保strict lease安全；R4确保有界正常执行不会被过度保守guard全部拒绝；T1/T2确保响应/确认/发布及时。缺任一层，不声称正常分支必提交。
