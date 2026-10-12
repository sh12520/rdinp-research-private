# Readiness appendix

| capability | available | purpose |
|---|---:|---|
| wslExecutable | true | Windows WSL launcher |
| linuxDistribution | false | installed Linux user space |
| firmwareVirtualization | false | WSL2 virtualization prerequisite |
| linuxRoot | false | root/NET_ADMIN setup authority |
| ipNetns | false | three namespaces and veth routing |
| tcNetem | false | bounded qdisc delay |
| iptablesConnbytes | false | exact first-N packet drop |
| conntrackAccounting | false | directional packet count |
| tcpdump | false | pcap evidence |

- 环境能力：1/9可用；Linux发行版0。
- 静态制品：8/8；Shell语法6/6；Python语法2/2。
- 内核基线证据：5/5。
- 推断统计：不适用，能力清单不是随机样本。
- 主要限制：Git Bash语法检查不执行Linux命令，也不验证内核模块、权限或运行时行为。
