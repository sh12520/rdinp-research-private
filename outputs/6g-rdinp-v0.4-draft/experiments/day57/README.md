# Day57 — kernel-network environment preparation

当前结果是“真实内核空载基线通过”。本地Windows主机仍不具备Linux内核实验能力，但V4实验包已在远程Ubuntu 18.04服务器完成第二次受控运行；导回证据经本地独立验证，五类核心证据完整且内容有效。未在本地主机自动安装系统组件或修改网络。

完成的可移植实验包：

- `topology.md`：client/router/server三命名空间、固定地址、MTU和证据关联。
- `linux/setup-netns.sh`与`cleanup-netns.sh`：显式目标、失败回滚的搭建与清理。
- `linux/apply-exact-loss.sh`：基于唯一五元组、conntrack accounting和iptables connbytes的前N包精确丢失。
- `linux/start-capture.sh`与`stop-capture.sh`：pcap、qdisc、iptables和conntrack证据。
- `linux/verify-empty-baseline.sh`：空载ping和UDP回显基线。
- `probe_environment.ps1`：无系统变更的可重复能力探测。
- `Invoke-KernelBaseline.ps1`：保留的可移植本地备用入口；正式证据来自远程Ubuntu服务器。
- `validate_kernel_evidence.py`：解析pcap、计数与JSONL内容并核对跨层标识，文件存在本身不能通过。
- `INSTALL-PREREQUISITES.md`：冻结的远程服务器执行环境和本地/服务器职责边界。

当前验收：静态制品8/8、Shell语法6/6、Python语法2/2；真实内核证据5/5，`valid=true`。成功运行的pcap为760 bytes，包含4个数据包；tcpdump统计为4 captured / 4 received / 0 dropped，客户端RTT为10.323175 ms。

客户端发送前必须观察到`tcpdump: listening on`和服务器`SERVER_READY`。准备等待有界但不计入协议时延，避免把启动竞态误判为链路丢包。

固定trial ID的同名制品若已存在，基线会在修改故障链和发送前拒绝运行。必须先整体归档旧证据，防止失败重跑混合新旧pcap、计数和JSONL。

远程Ubuntu 18.04首次运行暴露系统Python 3.6不支持future annotations；客户端与服务器探针已改为Python 3.6兼容。失败运行确认清理陷阱有效，但不得计作内核基线通过。

远程首次完整通信取证显示应用层请求/响应、双向netem、故障链与跨层标识均有效，但pcap只有24字节全局头；`tcpdump.log`同时记录`0 packets captured`与`4 packets received by filter`。该结果确认为停止抓包早于libpcap交付的capture-drain race，不属于协议或链路失败。V4在启动端启用`--immediate-mode`，停止端在SIGINT前执行最长2.5秒、以非空且连续两个采样大小稳定为完成条件的有界排空门禁。等待属于测量准备/收尾，不计入协议RTT。

V4第二次受控运行通过：应用层事件依次为`SERVER_READY`、`CLIENT_SEND`、`SERVER_ECHO`、`CLIENT_RESPONSE`；双向netem、`RDINP_FAULT`故障链和跨层身份关联均通过验证。该结论只建立“实验环境与空载观测链可用”，尚不等价于协议在有界连续丢包下具有确定性保障；后者由Day58及后续B/B+1边界试验检验。

运行静态验收：

```powershell
pwsh -NoProfile -File .\Test-EnvironmentReadiness.ps1
```

系统准备完成后按`INSTALL-PREREQUISITES.md`运行Linux空载基线。门禁依次区分`BLOCKED_ENVIRONMENT`、`READY_TO_RUN`、`BLOCKED_INCOMPLETE_EVIDENCE`、`BLOCKED_INVALID_EVIDENCE`和`PASS`；没有五类内容有效且可关联的真实证据前，不进入Day58。
