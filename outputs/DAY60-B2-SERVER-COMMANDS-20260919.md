# Day60 B2：服务器 UDP/SQLite 诊断

把同目录的 `rdinp-day60-b2-diagnostic-20260919.tar.gz` 上传到服务器 `/home/apple/`。
在普通 SSH 终端运行下面这一整段。不需要 sudo；不改动 Day58/Day59，不执行正式内核矩阵。

```bash
(
set -euo pipefail
archive=/home/apple/rdinp-day60-b2-diagnostic-20260919.tar.gz
target=/home/apple/rdinp-day60-b2-diagnostic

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
/usr/bin/python3 -B loopback_matrix.py --output "$target/server-udp-run1"
)
```

如目录已存在，停止并报告，不覆盖、不删除。如果运行失败，保留错误和已经生成的数据，不自动重跑。

执行后，把下面文件的完整内容发回：

```bash
cat /home/apple/rdinp-day60-b2-diagnostic/server-udp-run1/summary.json
```

若没有生成 summary.json，就发回原始报错。

包大小：17,454 字节。SHA-256：
`1a6847ee1cbf0786821c211a20b5478189c0ffeb872d0ee7ebf82d842b16a774`。

本阶段的预期检查是 72 条诊断记录、72 条有效、消息形状权重合计 648。
648 是用户态中继记录换算的路由器预期抓包形状，不是真实 tcpdump 捕获数量。
任何不满足的条目都必须保留在结果中。

当前 Windows 开发记录为 71/72，通过标准没有放宽。本次服务器诊断用于检查原定 Linux
实验主机是否满足候选时间合同，不代表已经完成 Day60 内核实验。
