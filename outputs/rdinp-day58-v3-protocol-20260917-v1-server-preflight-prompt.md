请严格执行以下“部署与无特权预检”任务。禁止使用sudo，禁止创建network namespace，禁止运行run-study-once.sh、run-matrix.sh或run-one-trial.sh，禁止修改任何脚本，禁止自动修复或重试正式实验。

固定信息：

- 压缩包：`/home/apple/rdinp-day58-v3-protocol-20260917-v1.tar.gz`
- 预期SHA-256：`fe33a2bb78589faf23dd592f75292718ebd1d51ac9e1c9d48445a2ee91b4a1c3`
- 目标目录：`/home/apple/rdinp-day58-v3-protocol`
- artifactVersion：`day58-v3-protocol-v1`
- expectedTrials：36
- expectedAggregatePcapRecords：180

按顺序执行：

1. 计算压缩包SHA-256。若不匹配，立即停止。
2. 检查目标目录。若已经存在，立即停止，不得删除、覆盖、移动或合并。
3. 创建目标目录，并将压缩包解压到该目录。压缩包内容以`./`开头，因此必须使用`tar -xzf ... -C /home/apple/rdinp-day58-v3-protocol`。
4. 进入目标目录，确认`study-manifest.json`位于项目根目录。
5. 使用`/usr/bin/python3`，不要使用conda Python。
6. 运行：`PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 ./verify_manifest.py .`
7. 运行：`bash ./linux/preflight.sh`
8. 只读确认：
   - `data/kernel-matrix`不存在或为空；
   - `data/matrix-validation.json`不存在；
   - `rdinp33-c`、`rdinp33-r`、`rdinp33-s`未由本任务创建；
   - 正式v3协议矩阵运行次数仍为0。

任一步失败都立即停止。最后只报告：

- 实际SHA-256及是否匹配；
- `/usr/bin/python3`版本；
- manifest的checked/errors/valid；
- 回归测试通过数量；
- `data/kernel-matrix`状态；
- `data/matrix-validation.json`状态；
- 是否出现`DAY58 V3 PROTOCOL UNPRIVILEGED PREFLIGHT: PASS`；
- 正式矩阵运行次数是否仍为0；
- 确认未使用sudo、未创建namespace、未修改脚本、未运行正式矩阵。
