# RDINP-A1-CANDIDATE-2

入口：OWNER-DECISION-PACKAGE.md；门禁：A-GATE-MATRIX.md；精确证据：PROTOCOL-CONFORMANCE-INDEX-A1-C2-v1.md。仅修A-B01/A-B02，39+13=52项同版本地回归通过，保留所有失败工具记录与故意前提违例。OwnerAcceptance=PENDING，Release/B未批准。

最终冻结源码在runs/20261008T122605Z-5d47e005/source/（sourceSnapshotId ac7e4de2…）；同run原始结果/run manifest绑定runArtifactId a52bf8d6…；candidate-archive-v1绑定archiveId 8e7f56aa…，619paths已验证；delivery-v1为封存后报告封套。三个ID与deliveryId不得混用。

原Candidate-1及v30不可变，不向旧DB/签名静默兼容。新schema增加initialBudgetMs必填，保留immutable start、非退役RTO与strict-tail语义。RUNBOOK的运行命令仅供另行授权使用，不表示当前需重跑。既有自动化若唤醒应先读此checkpoint，不能自行恢复扩展。
