# RDINP — GitHub Private备份审计与待确认范围

> 以下保留首次审计时点；Owner随后已批准备份操作。当前Git/授权/认证状态和最终
> 范围以[BACKUP_EXECUTION.md](BACKUP_EXECUTION.md)为准，不把历史null当成当前HEAD。

2026-10-12 · 只读文件审计/提交准备，**未创建仓库、未暂存、未commit、未push**。
本文件不含凭据值；完整路径清单和机器信息审计只留本机private-audit。

## 1. 实际Git状态

| 对象 | 当前检查结果 |
|---|---|
| 项目根 | `git rev-parse/status`均not a git repository；HEAD/branch/remote/index=null；无根提交历史可保留 |
| 嵌套第三方 | `work/acp_repo/`，branch main，HEAD `e5265ca9fa06c55cd011b1e81ee927f6d80af8f6`；status porcelain空（clean）；296 tracked files |
| 嵌套origin | `https://github.com/i-am-bee/acp.git`；来源依赖，不是RDINP备份目标；未改其文件/remote/index/history |
| 现有忽略规则 | 根原无.gitignore/AGENTS/.gitattributes；ACP有自身忽略规则，本轮保持原样 |
| 新本地配置 | 根AGENTS、default-deny精确allowlist .gitignore及字节保留.gitattributes；只影响未来根Git跟踪，不删除任何文件 |
| 提交准备 | 本机 `private-audit/proposed-files.json`（path/bytes/SHA256）；不是Git index，不冒称已提交 |

现场命令及静态路径依据记录在本文件；来源与层级由实际`.git`发现而非历史报告推定。
根初始化属于待确认的版本管理决定；不为展示commit ID而初始化空仓库或借用ACP HEAD。

## 2. 建议提交范围（需Owner确认）

建议名称：`<Owner选择的GitHub账号或组织>/rdinp-research-private`；visibility=Private；目标branch建议main。尚未确定owner、名字是否可用、远端是否已有历史或凭据权限，未联系/创建目标仓库。

1. 根AGENTS/.gitignore/.gitattributes，本轮 `docs/handoff/`（不含private-audit）。
2. 无风险命中的第一方协议代码/schema/OpenAPI/测试/实验脚本、依赖说明和研究文档（outputs及tools）；**历史多方/远端脚本仅作为存档源码，不代表当前授权执行**。
3. C2最终run的27文件captured source，以及identity/execution/run manifest/receipt；C2 leaf/delivery的manifest/receipt/verification元数据。元数据不等于全objects已备份。
4. 既有安全文本报告/理论/Owner追加记录、最新论文四文件、原final goal/v30及勘误；保留原文和历史失败记录，不为上传修改代码。

准确文件以 `private-audit/proposed-files.json` 为准；每个已提议文件有bytes/hash，根ignore仅放行明确路径。扫描无命中只是提议条件，**不等于自动法律/敏感性许可**。恢复所需脚本的二进制依赖/证据缺失必须明示；未将整个outputs无差别纳入。

## 3. 排除/隔离（不删除、不改原文）

| 类别 | 处理 / 恢复影响 |
|---|---|
| work/、tmp/、第三方ACP检出、node_modules/venv/cache/编译产物 | 本机保留，不上传。ACP用origin+HEAD追溯；不把其历史移入新repo |
| API/token/password/private key/auth文件或相关命中 | hold审核；禁止把Private等同可以上传密钥。真实凭据若确认泄露须Owner另行处理/轮换 |
| 主机地址、SSH目标/认证元数据 | hold；版本号可能误报，仍需人工确认；不自动脱敏覆盖历史证据 |
| runs/cases raw、SQLite、jsonl/csv、不可变archive objects、提取data | 本机保留；首阶段Git不能独立重算全部原始历史；单独灾备方案待定 |
| 大文件/二进制、权重/模型/数据集、PDF/PPTX/ZIP及未知类型 | hold，不因private直接上传；原始归档不解包重封、不改变身份 |
| 未获授权的第三方资料 | 不传下载全文/模板/供应商缓存；只保留合法引用及第一方方法文档；如权利不明人工复核 |
| 私有审计文件 | `docs/handoff/private-audit/`不纳入；含完整本机路径分类，但不存匹配秘密值 |

## 4. 实际安全审计结果与限制

离线脚本 [audit_backup.py](audit_backup.py)：遍历文件元数据，受限大小UTF8文本检查private-key标记、提供商token、literal credential、URL userinfo、literal bearer、SSH目标与IP类元数据；C2 execution的Base64 stdout/stderr只解码扫描、不执行。输出仅path/kind/line或encoded字段，不输出匹配值。

初轮扫描约1.26万文件、约0.91GB元数据范围；.git/依赖/cache/links被剪枝并列于inventory，非全字节安全认证。最终数量、分类和逐文件sha以private-audit为准，避免自引用统计漂移。

- 初轮未检出明确private-key块或提供商Token；不能据此保证未扫描binary/encoded/大型归档无敏感信息。
- 第一方文档 `outputs/rdinp-v3b0-continuation-status-v3-20260924.md:32`包含远端SSH目标/地址，保持hold；未复述目标值。
- IP类命中数百文件，含可能版本号误报；未自动放行这些文件。
- 第三方work目录有6个literal credential及11个URL userinfo模式命中，可能为示例；全部排除，未判成真实可用密码，也未声称已轮换。
- 未扫描pruned依赖/git历史、未知binary与>5MiB文本；未解析所有任意编码、加密包或判定全部版权。未来确认后暂存仍需最终逐路径/secret审查。

本轮没有发现可据此要求立即撤销的已确认真实提供商密钥；**人工处理仍需**：SSH/主机元数据是否允许备份、第三方/敏感结果范围、原始证据独立灾备、未扫描文件。没有对root或第三方历史做secret-free认证。

## 5. 身份与交接验证

[verify_handoff.py](verify_handoff.py)仅核对27 captured source pins、保存execution的Base64 hash及39+13/exit0、receipts身份和交接Markdown本地链接；不调用协议、测试、原审计器、HTTP或SQLite写操作。
其新 [SNAPSHOT_MANIFEST.json](SNAPSHOT_MANIFEST.json)给交接文件/关键来源hash并排除自身；不是旧sourceSnapshotId或新的Owner接受。历史HEAD=null永久保留。

## 6. 确认后才执行的流程

1. Owner确认账号/Private名称、根初始化/main和准确范围、排除原始证据的可接受性。
2. 如远端已存在，先只读核对分支/history；不强推、不覆盖。新建方案再经确认执行，不擅自决定merge/rebase。
3. 初始化获批根repo，逐个显式路径add；暂存前后核对manifest/hash、`git diff --cached --name-status`及敏感审查。新文件被default-deny忽略须显式review，不用-A绕过。
4. 核对作者身份与commit message；提交生成真实新commit ID，再在独立追加记录记下。新commit不回填旧运行身份。
5. 仅推已批准的Private remote/branch；验证远端visibility和文件范围及恢复可用性后才称备份成功。

**当前结论：交接已准备、上传尚有确认/安全门禁，不能声称GitHub已完成备份。**
