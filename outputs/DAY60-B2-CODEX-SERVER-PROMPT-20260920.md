# 发送给服务器 Codex CLI 的完整提示词

请严格执行一次 Day60 B2 无特权 UDP/SQLite 服务器诊断。该诊断不是正式内核矩阵。

硬约束：

- 禁止 sudo；
- 禁止创建 network namespace；
- 禁止修改 iptables、tc 或系统配置；
- 禁止安装软件；
- 禁止修改包内脚本、候选计划或 manifest；
- 禁止运行 Day58、Day59 或 Day60 正式矩阵；
- 每个诊断 trial 只能运行一次；
- 不得为获得 PASS 自动重跑；
- 如果目标目录已经存在，立即停止，不得删除、覆盖、移动或另换目录；
- 任一步失败立即停止，保留现有证据并报告原始错误。

已上传的包应位于：

`/home/apple/rdinp-day60-b2-diagnostic-20260919.tar.gz`

预期 SHA-256：

`1a6847ee1cbf0786821c211a20b5478189c0ffeb872d0ee7ebf82d842b16a774`

先依次执行：

```bash
set -euo pipefail
archive=/home/apple/rdinp-day60-b2-diagnostic-20260919.tar.gz
target=/home/apple/rdinp-day60-b2-diagnostic

test -f "$archive"
printf '%s  %s\n' \
  '1a6847ee1cbf0786821c211a20b5478189c0ffeb872d0ee7ebf82d842b16a774' \
  "$archive" | sha256sum -c -

test ! -e "$target"
mkdir "$target"
tar -xzf "$archive" -C "$target"
cd "$target/runtime-v2"

/usr/bin/python3 --version
/usr/bin/python3 -B verify_package.py
/usr/bin/python3 -B test_ledger.py
```

上述步骤全部成功后，只执行一次：

```bash
/usr/bin/python3 -B loopback_matrix.py \
  --output /home/apple/rdinp-day60-b2-diagnostic/server-udp-run1
```

说明：这是普通 UDP loopback + 用户态初始连续丢包中继诊断。它不需要 sudo。若 Codex 执行沙箱返回 `Operation not permitted`，不要修改代码或重跑；原样报告，并明确建议我在普通 SSH shell 执行同一条命令。

如果诊断脚本返回非零，仍然只读检查以下内容；存在什么就报告什么，不补造缺失数据：

```bash
test -f /home/apple/rdinp-day60-b2-diagnostic/server-udp-run1/summary.json && \
  cat /home/apple/rdinp-day60-b2-diagnostic/server-udp-run1/summary.json || true

find /home/apple/rdinp-day60-b2-diagnostic/server-udp-run1 \
  -mindepth 1 -maxdepth 1 -type d -print 2>/dev/null | sort | tail -5 || true
```

最终只报告：

- 包实际 SHA-256 以及是否匹配；
- `/usr/bin/python3` 版本；
- manifest 的 `checked/errors/valid`；
- `test_ledger.py` 通过/失败数量；
- UDP 诊断是否真正启动以及运行次数；
- `trials`、`validTrials`、`valid`；
- `terminalDistribution`；
- `relayWireWeightTotal`，并明确它不是真实 PCAP；
- `maxClientElapsedMs`、`maxSendJitterNs`；
- `invalidTrials` 完整内容；
- `kernelExperimentRuns`；
- 如果失败，失败 trialId、阶段和原始错误；
- 确认未使用 sudo、未运行正式矩阵、未修改脚本、未自动重跑。

不得把本诊断的通过表述成 Day60 正式内核实验通过，也不得把 `relayWireWeightTotal` 表述成 tcpdump 捕获包数。
