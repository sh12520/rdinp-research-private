# A1–A7 验收闭合矩阵 — 最终39项同版候选

状态 `CANDIDATE_PASS` 仅表示所选 A 本地范围已有实现/证据可审，不等于 Owner验收、通用证明、正式release或B资格。最后一行仍IN_PROGRESS。

| Gate / 要求 | 规范条款 | 实现位置 | 同版证据 | 反例/负例处理 | 未完成项 | 下一步 |
|---|---|---|---|---|---|---|
| A1 闭合合同/身份/前像/承载 | CONTRACT C1/C2/C5/C6；SIGNING supplement；三份schema/OpenAPI | contracts.Contract/checked/cutoff_ms；crypto.Trust/Identity/outcome_digest | static audit v3=22；test V1/V3/V4；final source25文件pin | 多余字段/重复key/非整数/错误签名/错误前像/无环可行性/相同attempt改raw/nonce复用均拒绝 | Owner byte基线批准；生产信任不在A | CANDIDATE_PASS，申请验收，不再改合同 |
| A2 实际四阶段双端 | C2/C6，proposal→reserve→prepared flag→commit→final confirmation | Responder.Handler；Authority.business；Initiator._run；local_demo.demo | V2正常/容量拒绝/CLI；实际进程crash17/23/24；最终run cases | 首次INTENT_REPLAY/跳prepared/首次COMMIT_REPLAY拒绝；合法历史重放稳定 | 远端/第二语言跨实现资格不在本最小A scope | CANDIDATE_PASS，只验收已有双端 |
| A3 逻辑资源安全闭环 | C3；Proof S1/S2/T3/R1 | Authority.business/register/process/cleanup/__init__/set_admission | V5/V6/V7/V10/V11/V12；离线SQL effect prefix与receipt digest复算 | Q可低于U而U<=P；尾段等号拒绝；超界已commit保留违例；非法token无新效果；旧boot fenced | T_tail/J/X/boot/storage真实界B未资格；断电/物理控制不支持 | CANDIDATE_PASS（严格时限 CONDITIONAL），不得转成无条件 |
| A4 截止/唯一winner/终态/knowledge | C4/C5；Proof K1/T1/T2 | Initiator.worker tentative+post-store upper；terminal queue；persist/recover_offline | V8/V9/V12；client events/SQLite；33个独立latch检查 | R<C旧attempt可胜；等号/抢占回滚；response lost未知；首回执知识不清空；clock/pub失败不假报时限 | 真C/Δ/V/J及scheduler界B未资格；在线未知关闭不承诺 | CANDIDATE_PASS（时限 CONDITIONAL），不新增恢复协议 |
| A5 同次raw/签名/事件/SQL效果贯通 | C6；SIGNING evidence semantics | Trace.emit；arrivalId；transactions/effects.transaction_id；review_saved_run独立算法 | final-review-v1：6815checks、257签名raw、125 SQL request/arrival joins；语义变异拒绝 | record ordinal≠event原子序；observedNs与record ns分开；SQL INSERT≠durability；clock错误null明确 | 不提供进程真实性/不可抵赖执行认证或kernel capture | CANDIDATE_PASS，不升级审计结论 |
| A6 条件证明符合实现 | CONDITIONAL-PROOF S1/S2/K1/T1/T2/T3/R1 | 源码函数映射、闭合可行性算术与有限模型 | 抽象归纳/计数证明；11,533有限stream；39同版tests；故意失败前提 | 不以成功commit反推guardability；不把安全拒绝当活性；无界暂停不保证按期；tail violation不回滚伪造 | Whole-program mechanization/运行域资格UNRESOLVED，不是本版已承诺功能 | CANDIDATE_PASS（非完整代码证明）；Owner审阅条件边界 |
| A7 同版可追溯发布及人工验收 | C6；SOURCE-FILES；RUNBOOK归档；Owner批准仅设计/本地 | source-first run_validation；离线复核；seal_candidate；外部delivery封套 | final39 run identity/execution/manifest/receipt；完整失败run；leaf archive1 1345paths；final review同源 | HEAD=null；身份分开；失败不删除；v30未变；不以历史计数替最终回归；中间失败review源副本缺失明确不采信 | **IN_PROGRESS：Owner A接受/最终release待批**；技术归档已闭合 | 只请Owner验收固定source/run/archive；不自动扩展 |

最终同版来源：sourceSnapshotId `sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0`；run `20261008T094027Z-be8db6aa`；archiveId `sha256:9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71`。精确证据导航见本目录INDEX，不引用旧513测试作此版证据。
