# Protocol conformance index — A1 independent candidate

这是新A1导航，不替换/改写历史V0.5 INDEX-v30，不延续其测试分母。只报告本地implementation候选，BQualified=false，releaseApproved=false，finalGoalComplete=false，A7OwnerAcceptance=PENDING。

## 当前唯一申请验收基线

- revision：RDINP-A1-CANDIDATE-1；HEAD=null。
- sourceSnapshotId：sha256:4183c7e7239be7099adb929593b02bc10d4358f184678582e871a43b046e1ca0。
- runArtifactId：sha256:d7f81937930e854783a6248f514af35c9c89e2759db8377c3c5bca1d4fa35022。
- run：`runs/20261008T094027Z-be8db6aa`；39 tests /21.021s/exit0；source25个文件的完整bytes在run/source；identity包含依赖、解释器SHA、平台/SQLite/OpenSSL。
- archiveId：sha256:9f1cbb5c4f6b93a68ae4a9c4fd8e606687f7c65ccf51f492b6a46f81ee610b71；`candidate-archive-v1/{MANIFEST,RECEIPT,VERIFICATION}.json`；1345paths/999objects；原样含全部早期运行、失败与review。
- 离线复核：`reviews/final-review-v1.json`，执行的是上述run/source中的独立reviewer；6815checks、语义负控拒绝。它未启动协议/原test，非执行真实性认证。
- 归档后最终报告由`delivery-v1`封套单独固定；叶归档内REVIEW-CHECKPOINT/PROGRESS是**封装前历史状态**，由本INDEX/Owner报告的最终状态明确取代，不覆盖其bytes。无自哈希循环。

## Owner入口与合同

`OWNER-STATUS-REPORT.md`（集中交付/剩余阻塞）；`A-GATE-MATRIX.md`；`CONTRACT.md`；`SIGNING-AND-PREIMAGES.md`；`CONDITIONAL-PROOF.md`；`RUNBOOK.md`。

Schema/API：message.schema.json、contracts.schema.json、trust.schema.json、openapi.json。可运行入口：local_demo.py；模块：endpoint/initiator/authority/crypto/events/contracts。封装工具另固定在源或delivery中；不冒称Git来源。

## 关键同次证据定位

在最终run/cases/下按测试名前缀定位唯一目录（后缀为实际run内生成的UUID，不在报告编造）。每个fixture留inputs.json（原plan/policy/timing/public trust）、两端*.events.jsonl、authority/client.sqlite和观察文件。

| Claim | test目录前缀 |
|---|---|
| Actual HTTP四阶段/Standalone CLI | test_v2_actual_four_phase_chain / test_v2_standalone_cli_real_dual_endpoint |
| 权威容量拒绝/两次稳定decision | test_v2_actual_rejection_two_matching_decisions |
| first-effect阶段强制/历史replay | test_v3_illegal_first_replay_and_skipped_commit / test_v3_stable_history_replay |
| raw/JCS/message/nonce/业务身份 | test_v4_identical_attempt_replies_and_raw_conflict / test_v4_nonce_and_business_identity / test_v4_request_identity_and_response_digest_cannot_transplant |
| 过期非权威problem/boot/时钟 | test_v5_expired_intent_is_not_reject_no_renewal / test_v5_boot_change_and_same_boot_restart / test_v5_stale_boot_instance_is_fenced / test_v5_client_clock_failure_publishes_without_fake_time |
| strict tail及不可行/越界负证据 | test_v6_tail_guard_equality_and_safe_infeasible / test_v6_tail_overrun_preserves_effect_and_negative_evidence |
| 资源竞争/一次提交 | test_v7_concurrent_capacity_and_admission_shrink / test_v7_concurrent_commit_at_most_once |
| retry/winner/phase/publish等号 | test_v8_old_attempt_wins_after_rto / test_v8_latch_deadline_equality_fails_after_valid_verify / test_v8_preempted_store_cannot_latch_after_deadline / test_v8_publication_overrun_reported_not_hidden |
| 双向local sink/suppression/unknown/保留knowledge | test_v9_both_direction_loss_local_transport_sink / test_v9_committed_response_loss_is_unknown_not_rejected / test_v9_first_success_receipt_survives_second_confirmation_loss / test_v9_verified_receipt_keeps_knowledge_even_if_latch_late / test_v9_commit_exception_after_persistence_is_not_not_applied |
| 主动清理/延迟可见 | test_v10_active_cleanup_without_followup_request / test_v10_cleanup_delay_is_explicit_premise_failure |
| 真实进程退出与恢复 | test_v11_subprocess_durable_commit_crash_before_response / test_v12_process_crash_writeahead_before_egress / test_v12_process_crash_preserves_first_receipt_knowledge |
| 有限loss stream模型 | test_v13_finite_bidirectional_loss_bound/finite-model.json |

## 历史与失败（不得与最终回归加总）

新目录早期runs：091428Z-4a448761=24 PASS；091824Z-a8687d75=31 PASS；092041Z-662edbc6=34 PASS；093105Z-f8de83e1=37 PASS；093828Z-366daf33=39/exit1（Trust异常边界）；094027Z-be8db6aa=39/exit0最终。每一代都有各自sourceSnapshotId和runArtifactId。

reviews/saved-review-v1.json=FAIL（checker路径拼接），v2=37项保存结果有限scope PASS；final-review-v1=最终39项保存结果有限scope PASS。早期失败reviewer确切源副本未单独保存，仅SHA/traceback，明确不作成功证明，不补造历史；最终成功reviewer源已归档。

历史V0.5 v30 SHA：ce8e007edb822c8fdb6760761c82c3d27a4aa4917aa7b6346e511f79ce226ac6，封装时重新只读核对一致。原final goal和旧冻结记录只是历史/最终目标背景；此次Owner新批准不回填改写旧记录。
