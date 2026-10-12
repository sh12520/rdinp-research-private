# RDINP A1 — Owner验收候选

先读 `OWNER-STATUS-REPORT.md`，再看 `A-GATE-MATRIX.md` 与 `PROTOCOL-CONFORMANCE-INDEX-A1-v1.md`。可运行本地用法在RUNBOOK.md。

已实现批准的G1–G6：严格双边、单SQLite逻辑资源权威、HTTP JSON ES256/JWS、阶段守卫、非退役retry/post-store唯一latch、条件式严格尾段、清理/boot恢复、持久未知效果/已知回执、同次事件/效果证据。

最终同版39项测试全通过；独立保存证据复核6815checks；源/运行叶归档1345路径验证。一次39项失败运行和一次离线检查器失败完整报告保留，未降标准或加总历史测试。

状态：IMPLEMENTATION_COMPLETE_CANDIDATE_READY_FOR_OWNER_ACCEPTANCE。A1–A6本地候选可审；A7技术归档完成但Owner验收/release仍待批。B/真实运行域资格及最终研究目标未完成；不声称物理资源控制、在线UNKNOWN关闭或无条件确定性。

封装：candidate-archive-v1为源码/全部运行/失败/证明的不可变叶归档；归档后的最终报告/本README/最新进度另由delivery-v1内容寻址封套绑定，避免自引用。叶归档中的pre-seal checkpoint按历史时点保留。SOURCE-FILES.json固定协议/测试源码；delivery组装工具单独固定，不改变已测协议源。

不自动进行增强、远端访问、B实验、多方或物理控制扩展。下一动作只需Owner验收本候选及其内容身份。
