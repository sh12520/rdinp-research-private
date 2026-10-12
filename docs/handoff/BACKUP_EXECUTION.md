# RDINP 安全备份执行状态

2026-10-12；仅备份/迁移，不是协议、论文或运行域资格更新。

## Owner授权与现场门禁

- 已批准：个人账号、rdinp-research-private、Private、main、根Git初始化、安全commit/create/push。
- 已执行：根独立Git/main初始化；未复用work/acp_repo，后者main/e5265ca9…/clean不变。
- 远端BLOCKED：本机gh未安装/不在PATH，gh auth status无法执行。
  连接器GitHub API get_profile返回WzH1learner；新会话Owner已明确确认该账号不正确。
  邮箱不是用户名；未创建/查询目标仓库、未配置origin、未push、未验证Private。
- 独立灾备BLOCKED：没有已明确安全独立目标；只生成清单，未外传/复制原始证据。
- D4/D5=WAITING_OWNER_DECISION；Release/B/finalGoal保持false，A受限接受不变。

## 本地范围审计

旧候选2,759项/28,565,782 bytes，重新逐文件hash一致。
补充扫描：排除1项历史公钥PEM（通用认证文件防御，不声称发现私钥）；其余2,758项。
未检出凭据/个人邮箱/版权声明模式；不是secret-free或版权认证。
467份原文有绝对本机/临时路径，作为历史环境引用保留，不把它们作为跨机器启动命令。
SSH/非loopback主机元数据、auth、raw数据库/对象、work/tmp/依赖、第三方资料继续隔离。
新增仅备份脚本/交接/清单；最终暂存清单再审核路径、bytes/hash、100644类型及无嵌套gitlink。
完整逐文件清单和风险元数据只留docs/handoff/private-audit。

原全局Git作者为不同Gitee身份，未沿用、未修改全局配置。
本地备份提交采用中性作者标签RDINP Research Backup及Owner本轮提供的邮箱，
仅标识自动化备份操作，不代表协议Owner签署或GitHub账号已认证。
所有历史运行gitHead=null保留；备份commit不回填历史身份。

## 恢复步骤

1. 读NEW_SESSION_START，使用git rev-parse HEAD/git status读取当前备份HEAD。
2. 安装官方GitHub CLI后，由Owner在本机浏览器执行gh auth login --hostname github.com --git-protocol https --web；
   gh auth status及gh api user --jq .login确认登录账号。不要向聊天粘贴Token/密码/私钥。
3. 明确确认该login就是Owner个人账号；查询目标是否存在，存在即停，绝不覆盖/force。
4. 新建时明确Private；push main后验证Private、本地/远端SHA一致及核心文件；成功前仍BLOCKED。
5. Owner指定安全独立灾备目标，按[灾备计划](RAW-EVIDENCE-BACKUP-PLAN.md)复制和校验。

## 本地提交DONE / GitHub与灾备BLOCKED

首次数据快照commit：`ea41acb3cfeadbe7967a6465fe8a8b54b52266f7`，main，
2,763文件/29,177,204 bytes（文件内容总量，不是网络传输或Git压缩大小），
主要outputs/（2,744文件）、docs/handoff/（16文件）、根三文件。
Git对象逐字节SHA-256复核0差异，只有100644，无gitlink/symlink；首次提交后工作区干净。
现有不可变研究文件未修改，27捕获源文件及保存39+13/exit0记录仍一致；没有重跑测试。
补充JSON对象扫描未发现私有JWK参数（kty+d/p/q/k），实际auth配置仍排除。
新增生成范围清单自排除，交接manifest排除范围清单以避免互相hash循环。

这份状态记录由后续元数据checkpoint提交纳入；其自身不能内嵌自己的Git SHA。
**当前精确HEAD必须运行git rev-parse HEAD**，不可把上面的首次数据commit当成最后元数据commit。
BACKUP_SCOPE_MANIFEST.json记录当前备份范围（自排除）；私有staged-verification.json记录实际Git对象审计。
后续checkpoint不改变协议/证据字节，不修改原首次commit。

原始证据最终本机清单：private-audit/raw-evidence-inventory-v2.json，9,839文件/
883,676,549 bytes，相对真实Git index排除，源hash重算0差异；与目标副本校验严格不同。
完整复制、目标hash和恢复可读性均未执行，目标位置仍需Owner提供。
GitHub没有URL、origin或远端SHA；Private未验证，不能声称备份成功。

## 失败记录

新会话接续确认：沿用现有main及已生成的首次数据提交和checkpoint，不重复初始化，
不删除或重建Git元数据。发现旧会话同时写入后，本会话暂停仓库写入，待旧会话结束后
才接续审计和备份元数据记录，未覆盖其提交或暂存内容。
Owner确认WzH1learner不是目标个人账号后，远端状态为BLOCKED_WRONG_AUTHENTICATED_ACCOUNT；
停止相关远端操作，不创建或连接仓库、不push。不得再用“账号尚待确认”代替此次否定结果。
正确个人账号的认证恢复后方可继续已批准的Private备份，不需重复申请备份本身的许可。
原始证据状态为WAITING_OWNER_STORAGE_DECISION，未指定独立位置，未复制或验收恢复可读性。
本轮仅补充备份状态，不更改研究决策或冻结协议、理论、原始证据。

补充个人信息扫描首个临时内联程序因长编码文本上的无界邮箱正则耗时异常，
仅停止本轮新增该审计Python进程；未停止原研究运行，未修改研究文件。
改为有界模式后独立备份扫描完成。无界扫描没有被计作PASS。
gh不可用属于认证门禁，不尝试使用连接器登录绕过Owner个人身份确认。
首次git diff --cached --check产生历史CRLF/空白/Markdown双空格等格式告警；
它不是安全扫描PASS，也未作为拒绝备份原始字节的理由，未为消除格式告警改写历史文件。
