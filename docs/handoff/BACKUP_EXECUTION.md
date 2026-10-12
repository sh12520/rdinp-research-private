# RDINP 安全备份执行状态

2026-10-12；仅备份/迁移，不是协议、论文或运行域资格更新。

## Owner授权与现场门禁

- 已批准：个人账号、rdinp-research-private、Private、main、根Git初始化、安全commit/create/push。
- 已执行：根独立Git/main初始化；未复用work/acp_repo，后者main/e5265ca9…/clean不变。
- 远端BLOCKED：本机gh未安装/不在PATH，gh auth status无法执行。
  连接器GitHub API get_profile返回WzH1learner；无法确认它与Owner所指定个人账号相符。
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
本地备份提交拟采用中性作者标签RDINP Research Backup及Owner本轮提供的邮箱，
仅标识自动化备份操作，不代表协议Owner签署或GitHub账号已认证。
所有历史运行gitHead=null保留；备份commit不回填历史身份。

## 恢复步骤

1. 读NEW_SESSION_START，使用git rev-parse HEAD/git status读取当前备份HEAD。
2. 安装官方GitHub CLI后，由Owner在本机浏览器执行gh auth login --hostname github.com --git-protocol https --web；
   gh auth status及gh api user --jq .login确认登录账号。不要向聊天粘贴Token/密码/私钥。
3. 明确确认该login就是Owner个人账号；查询目标是否存在，存在即停，绝不覆盖/force。
4. 新建时明确Private；push main后验证Private、本地/远端SHA一致及核心文件；成功前仍BLOCKED。
5. Owner指定安全独立灾备目标，按[灾备计划](RAW-EVIDENCE-BACKUP-PLAN.md)复制和校验。

当前HEAD/文件数/提交大小将在完成本地暂存审计与提交后追加。

## 失败记录

补充个人信息扫描首个临时内联程序因长编码文本上的无界邮箱正则耗时异常，
仅停止本轮新增该审计Python进程；未停止原研究运行，未修改研究文件。
改为有界模式后独立备份扫描完成。无界扫描没有被计作PASS。
gh不可用属于认证门禁，不尝试使用连接器登录绕过Owner个人身份确认。
