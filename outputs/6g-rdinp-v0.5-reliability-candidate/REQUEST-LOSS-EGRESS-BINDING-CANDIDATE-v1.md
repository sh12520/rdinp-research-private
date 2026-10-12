# V0.5 四阶段请求发送与逐次丢包观测绑定：隔离候选 v1

日期：2026-09-28。状态：`CANDIDATE / SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。不修改生产消息、Schema、枚举、端点或历史实验归档。

## 要关闭的本地证据缺口

现有请求原始字节历史审计可计入同一 `messageAttempt` 的重复发送；方向流审计可按 phase/operation/negotiation 统计丢包。但是两份调用方提供的列表原本彼此独立，不能证明逐次布尔丢包观测正好覆盖轨迹中计费的每一次请求发送。独立的 `valid=true` 或 `phaseDirectionBoundHeldInGivenTrace=true` 不足以支持一条跨产物的请求侧诊断链。

新增 [`request_loss_egress_binding.py`](request_loss_egress_binding.py)：先审计同一阶段按顺序的完整请求原始字节历史，再要求每条实际发送恰有一个严格布尔观测；从已校验的请求字节导出协商/操作/阶段/计划/attempt 身份，使用现有逐阶段方向流诊断计算给定有限轨迹的连续丢包长度。四阶段入口先与终态轨迹和请求—响应对绑定，随后逐阶段检查“已提供的响应所关联的 attempt 至少有一次被报告送达”；因此不能同时声称该 attempt 全部请求丢失和收到其关联响应。未确认 COMMIT 无响应时仍可诊断请求丢包界是否在给定轨迹中失效。

此接口不接收独立手填的事件身份，减少列表之间的误配机会；但丢包布尔值、发送历史、时间戳和响应字节仍由调用方提供。它不验证抓包完整性/来源、签名、实际网络交付、响应方向丢包、未来硬界或远端资源效果。四阶段入口的 `valid` 仅表示**提供材料内部**的绑定和因果一致；`requestLossBoundsHeldInGivenTrace` 仅评价所给有限请求流。两者均不构成确定性运行域资格，`fullProtocolQualified=false`。

## 本地验证

从本候选目录运行：

- `D:\Anaconda3\python.exe -B -m unittest -q tests.test_request_loss_egress_binding`：7/7，通过。
- `D:\Anaconda3\python.exe -B -m unittest discover -s tests -q`：183/183，通过。

正例覆盖四阶段相符列表与同 attempt 额外发送的真实计费；负例覆盖遗漏/非布尔观测、混阶段或计划摘要漂移、超预算发送，以及“请求报告丢失但响应绑定该 attempt”；未确认 COMMIT 的三次连续请求丢失在给定流中正确标为超出 `Bq=2`。版本化结果与精确文件摘要见[本地测试记录](request-loss-egress-binding-test-report-v1-20260928.json)。下一步若要支撑完整双向主张，仍须另建响应发送/丢包/请求关联的同级证据链，且从可信端点捕获与实际硬界取得独立资格；不得把本 sidecar 的合成 PASS 当作该证据。
