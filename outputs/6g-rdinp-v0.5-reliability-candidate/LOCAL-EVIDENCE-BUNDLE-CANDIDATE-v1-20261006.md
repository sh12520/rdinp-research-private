# 自足本地证据归档与离线复算候选 v1

日期：2026-10-06。状态：`SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`。
新增离线研究接口和闭合归档 Schema，不修改生产 Schema、协议枚举、终态、
历史实验数据或 D1–D11 决策。没有运行真实网络、远程或正式实验。

## 目的与完成范围

上一轮联合检查依赖一个活动 `ResourceLedger` 对象，manifest 只包含摘要和
选中协商投影，无法单靠 manifest 复算。本候选将全部检查输入和检查需要的
四张账本表逻辑快照打包，使源对象关闭后仍能在另一个 Python 进程离线复算。
这叫数据自足、同一参考审计器的独立进程重放，不叫第二个协议实现或独立来源证据。

## 接口与闭合合同

`local_evidence_bundle_v1.export_local_evidence_bundle_bytes(`
`plan_raw, trace_raw, pairs, request_histories, request_drop_histories,`
`arrival_histories, response_drop_histories, ledger)` 返回规范化 JSON 字节；
源为已提交、文件型候选账本。导出失败抛出异常，源事务不被提交、回滚或改写。

`local_evidence_bundle_v1.replay_local_evidence_bundle_bytes(`
`raw, expected_bundle_sha256=None)` 返回结构化检查结果，不接受源账本对象。
成功 `offlineReplayVerified=true` 只说明归档内容能通过本候选参考检查。

独立进程入口：

```text
python -B local_evidence_bundle_v1.py --bundle <本地归档路径> --expected-jcs-sha256 <外部保存的内容摘要>
```

`--bundle -` 从标准输入读取。成功退出 0，拒绝退出 1，输出 JSON 结果。
入口只读取给定文件/输入，复算使用临时目录，既不部署也不写入源账本。

`local-evidence-bundle-v1.schema.json` 使用 Draft 2020-12，根和嵌套记录闭合。
两种 map 具有专用键形状：wire map 的键必须是小写 SHA-256；auditorPins 的
键形状和最大数量受 Schema 限定，再由参考检查要求精确等于本候选 20 个文件列表。
账本行通过固定列序、长度、逐列类型、safe integer 和 nullable 合同封闭。
新归档只能保存 `SYNTHETIC_ONLY/BLOCKED_NOT_QUALIFIED`，不能插入资格字段。

主要字段：

- `wires`：所有被引用的 plan、trace、请求与响应的原始字节，使用标准 canonical
  base64；SHA-256 键与解码字节须一致，不允许漏引用或未引用额外内容。
- `phases`：每阶段选中请求/响应、有序请求发送与严格布尔丢包表、
  有序到达请求/生成响应与严格布尔响应丢包表，通过 wire 摘要引用。
- `ledgerSnapshot`：metadata、全部 negotiations、全部 request_attempts 和全部 audit
  行，包括其他协商和全局事件，不能只导出当前 negotiation。
- `auditNowServerNs`：原审计的合成/调用方本地时钟读数，用于重放相同检查时点，
  不是获得资格的真实效果线性化时间。
- `auditorPins`：参考代码和 Schema 的文件内容摘要，防止以另一候选版本静默复算。
- `expectedManifestJcsSha256`：从导出的逻辑快照重新运行联合对账得到的 manifest 摘要。
- `bundleJcsSha256`：除自身字段外整个归档对象的 integer-profile JCS SHA-256。
  不是归档文件整体字节的 SHA-256；后者可另行保存，但本接口不混用两者。

16 MiB 总归档字节限制、单项长度和最多 10,000 行等为本地工具容量上限，
不是网络 MTU、D/Rmax、协议规模或科学适用域的冻结参数。

## 快照捕获和重放

导出在独立 `mode=ro / query_only` SQLite 连接的单一读事务中读取四张表。
列序必须与当前候选相符，metadata 与源对象配置必须一致；输出固定主键排序。
捕获之后来源账本发生新写入，不影响已经获得的快照；这不保证快照是导出结束时最新版本。

导出器在返回字节前先从捕获的完整逻辑快照复算联合检查，而不是再次读取源账本。
不一致输入不能被导出为“已通过”的归档。

重放先进行严格 JSON/重复键、闭合 Schema、整数范围、canonical JCS、自摘要、
可选外部摘要和本地版本 pins 检查，再验证每条 wire 字节与引用。
随后用可信的参考账本构造器在空临时文件建立固定表结构，用 allowlist 表名和
参数化插入重建行，不读取或执行任何归档提供的 SQL/路径/触发器。
调用联合检查并要求重新计算的 manifest 摘要与归档相同。

四表快照是本检查的数据自足逻辑导出，不是原 SQLite 文件、WAL、页、索引、
触发器或 sqlite_sequence 的物理备份；不能作为恢复在线生产服务的快照。
代码和 Schema pins 不包含解释器、SQLite 或第三方依赖包的完整运行环境证明。

## 验证与声明边界

16 项定向测试覆盖已提交/拒绝两种终态、源关闭后的重放、独立进程入口、
导出可复现与源不变、全部到达重试、丢弃请求、漏记到达无法导出、
有限丢包界失败仍明确保留、其他协商容量溢出的重新检查、摘要漂移、wire
改写/缺失/额外内容、SQL 和虚假资格字段、列长度、strict bool、safe integer、
重复键、非规范字节、体积上限、代码/Schema/manifest 漂移、源活跃事务，
以及捕获后源变化不污染已有归档。

测试使用临时数据库、已有合成样例和 dummy signatures；没有真实网络证据归档。
`bundleDigestVerified` 只证明归档的自摘要一致，攻击者可改写内容并重算自摘要；
`externalBundleDigestMatched` 只证明等于调用方另行提供的 pin，其可信保存仍是外部义务。
两者都不证明来源认证。没有外部 pin 时，不能声称检测了所有协调一致的篡改。

复算仍不证明消息确实发送、丢包观察完整、签名真实、实际资源控制器动作，
也不补齐收发到资源效果的独立时间桥、时钟资格、真实 D/Rmax 硬界或未来丢包界。
所有 archive/source/authentication、host/full qualification 保持 false；
有限记录中丢包界是否成立继续作为独立字段，不因重放通过而升级。
全目标尚未完成，D1–D11、D7 候选批准及正式跨主机门禁保持原状态。

下一步：把归档合同与协议候选的统一 conformance/claim 索引连接，补充跨运行时
字节/身份一致性检查；正式来源认证、真实时间和资源观察仍需负责人/证据门禁。
