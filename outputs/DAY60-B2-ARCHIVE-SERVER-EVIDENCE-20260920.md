# 保存 Day60 B2 服务器诊断原始证据

把下面提示词完整发送给服务器 Codex CLI。该操作只读原始证据并在 `/home/apple` 新建一个压缩包，不运行任何诊断或正式实验。

```text
请只归档已经完成的 Day60 B2 server-udp-run1。禁止 sudo，禁止运行任何 Python 脚本、测试、诊断或正式矩阵；禁止修改、删除、移动、覆盖原始文件；目标归档已存在则立即停止。

执行：

cd /home/apple/rdinp-day60-b2-diagnostic
set -euo pipefail

test -d server-udp-run1
test -f server-udp-run1/summary.json

archive=/home/apple/rdinp-day60-b2-server-udp-run1-20260920.tar.gz
test ! -e "$archive"

evidence_digest=$(
  find server-udp-run1 -type f -print0 |
  sort -z |
  xargs -0 sha256sum |
  sha256sum |
  awk '{print $1}'
)
echo "evidence-tree-sha256: $evidence_digest"

tar -czf "$archive" \
  server-udp-run1 \
  package-manifest.json \
  matrix-plan.json \
  runtime-v2/candidate-plan.json \
  runtime-v2/README.md \
  runtime-v2/SERVER-DIAGNOSTIC.md

stat -c 'bytes=%s path=%n' "$archive"
sha256sum "$archive"
tar -tzf "$archive" | wc -l

最后只报告：原始证据文件数、evidence-tree-sha256、归档路径、字节数、归档SHA-256、条目数；确认未使用sudo、未重跑诊断或矩阵、未修改原始证据。
```
