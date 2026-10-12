# RDINP V3-B0 主机抓包监督缺口分析（只读）

日期：2026-09-24。用途：把 V2/attempt3 的运行器故障转成后续 V3 host-runner 的明确实现与验收合同。未连接或操作服务器；未重跑实验；未修改旧包中的运行器或证据。

## 证据结论

attempt3 失败至少包含两个应分开处理的层面：

1. **抓包内容不完整（已由失败归档直接证实）。** 归档 SHA-256 为 `1b129e33fa1d5d76ec7472d1f85729b3f8fa2468dcda8db03f4e4277df82d16c`。PCAP 有204条原始记录，tcpdump 为204 captured / 204 received / 0 dropped；capture summary 的严格解析结果仍为 `valid:false`，错误包括 `pcap-packet-52:fragmented-ipv4`、`pcap-vs-captured`、`capture-empty`。另有6条首片记录（MF=1、offset=0），没有非首片记录。端口过滤器 `udp port 46071` 无法按 UDP 端口匹配没有 UDP 头的非首片；结果与分片证据一致。故这不是单纯的 tcpdump flush 竞态。
2. **捕获进程监督合同不足（由运行器源码直接证实；与用户记录的进程树相符）。** 被审查的旧文件 SHA-256 为 `d2b42db8b1c2f59c38d1d60f607ba2fbf3be964383aa512de2507154ae0ab84a`。它执行 `sudo -n tcpdump ... &` 后把 `$!` 存为 `CAPTURE_PID`；该 PID 是 sudo launcher，不保证是 tcpdump 本体。stop 函数随后向该 PID 发 SIGINT 并直接 `wait`，没有有界等待/升级策略，也没有在每次信号前核对实际 tcpdump 的 argv 与进程身份。用户当时记录到 `run-host-once.sh → sudo → tcpdump` 的父子进程链；这是与源码缺陷相符的现场观察。失败归档有 `host-run.meta`，server 与 relay 都以0退出且 `matrixAckSeen=true`，但没有 `HOST-SUCCESS`；因此应用层矩阵完成不能覆盖主机捕获门失败。

第二项是**代码设计风险和不充分的监督合同**，不据此声称它单独造成了第一项 PCAP 解析失败。两者须分别修复和验收。

## 新 runner 的必需合同

1. 将 launcher PID 与实际捕获 PID 分字段记录。以 root helper 创建唯一 PID 文件后 `exec tcpdump`，使文件中的 PID 对应被 exec 替换后的捕获进程；记录 Linux boot ID、`/proc/<pid>/stat` start-time、`/proc/<pid>/exe` 与 NUL 分隔 argv。PID 缺失、重复、身份/参数不匹配或读取失败时 fail closed。
2. readiness 同时要求：捕获进程身份已核验、tcpdump 日志出现 `listening on`、PCAP 全局头有效。仅有文件长度24字节不能作为抓包已就绪的唯一证据。
3. stop 信号发给已核验的真实 tcpdump PID。使用单调时钟设置有界 SIGINT 等待；超时后按预注册顺序升级 SIGTERM、SIGKILL，并对每一步设置上限。最终分别等待并记录 tcpdump 与 sudo launcher 的退出状态；任何残留进程、状态未知、超时或非预期退出码都使 host attempt 无效。禁止无界 `wait`。
4. 捕获过滤器须保留 UDP 首片及 IPv4 非首片用于诊断（候选 BPF：`udp port 46071 or (ip and (ip[6:2] & 0x1fff != 0))`）；资格验收仍要求 PCAP 中分片数为0，不能靠容忍分片把超 MTU 数据报判为通过。正式使用前须在目标 tcpdump/libpcap 版本编译过滤器并用正/负 PCAP 向量验证。
5. 只有进程生命周期证据、PCAP 记录数、tcpdump 三项计数、relay/server 账本及无分片/无截断检查全部一致后，才能写 `capture-summary.json` 与 `HOST-SUCCESS`。HOST-SUCCESS 是所有 teardown 和验收完成后的最后一步。

## 本地验收测试（正式实验前）

- 静态测试：PID 文件身份、argv 精确匹配、ready 顺序、信号目标、所有停止路径均有 deadline、升级顺序和 marker 最后写入。
- 离线/假进程测试：sudo launcher 成功启动后 tcpdump 子进程立即退出、SIGINT 正常退出、SIGINT 无响应触发 TERM/KILL、PID 被复用或 argv 改变、PID 文件缺失、ready 迟到、PCAP 头存在但 `listening on` 未出现；每例都必须有确定终态且不得留下 marker。
- 离线抓包测试：普通 UDP、首片/后续片、非 UDP IP 包及截断记录；诊断过滤必须保留预期分片，资格 validator 必须对任何片段 fail closed。
- 目标主机验收：记录 tcpdump/libpcap 版本、真实 `/proc` argv/进程树、信号与退出码、drain 时间、PCAP/relay multiset 对账；此项须用户协调 Windows 与服务器，不在本轮执行。

## 状态

该分析把 V2 证据转换成 V3 runner 的可测要求，但尚未实现新 runner，也未证明主机端进程控制或抓包过滤已修复。当前 V3-B0 仍为 `SYNTHETIC_ONLY / BLOCKED_NOT_QUALIFIED`；本文件不冻结协议、不改变候选 plan、不授权远程运行。
