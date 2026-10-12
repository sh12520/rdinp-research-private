# 6G-RDINP V0.3 最小参考实现

这是协议核心的可运行参考，不是生产服务器。它使用Python标准库和SQLite演示：

- Initiator的PROPOSE、COMMIT、ABORT及局部不可逆点；
- Responder的TX-OFFER、TX-COMMIT和TX-FAIL；
- 暂态预留、提交、释放和容量不超售；
- 基于payloadDigest的幂等缓存与冲突检测；
- `commitBy`和`reservation.validUntil`守卫；
- 进程重启后R侧持久化状态继续生效；
- Schema合规的成功和中止消息轨迹。

## 运行

需要Python 3.10或更高版本和PowerShell 7：

```powershell
& '.\outputs\6g-rdinp-v0.3\reference\Test-Reference.ps1'
```

脚本依次执行：

1. 8项Python单元测试；
2. 成功与主动中止演示；
3. 对6类演示消息执行V0.3 JSON Schema校验。

## 代码结构

| 文件 | 作用 |
|---|---|
| `rdinp_reference.py` | 消息构造、Profile计算、I状态和R事务账本 |
| `test_reference.py` | 状态、事务、幂等、时间和资源测试 |
| `demo.py` | 生成成功与中止演示轨迹 |
| `Test-Reference.ps1` | 一键回归及Schema验收 |
| `demo-output/` | 演示消息、SQLite数据库和最终快照 |

## 三个原子事务

### TX-OFFER

在同一SQLite事务中：

```text
验证PROPOSE/Profile/预算
→ BEGIN IMMEDIATE
→ 检查 capacity-committed-tentative
→ 创建TENTATIVE reservation和fencingToken
→ 增加resource.tentative
→ 持久化OFFER和幂等响应
→ COMMIT
```

### TX-COMMIT

```text
验证OFFER、reservation、fencingToken和时间窗口
→ tentative减去分配量
→ committed增加相同分配量
→ reservation=TENTATIVE→COMMITTED
→ 持久化COMMIT_ACK和CommitCertificate
→ 持久化幂等响应
```

数据库约束 `tentative+committed<=capacity` 是防超售的最后防线。

### TX-FAIL

```text
确认尚未COMMITTED
→ tentative减去分配量
→ reservation=TENTATIVE→RELEASED
→ 持久化唯一TERMINATE决定
→ 持久化幂等响应
```

## 限制

- Initiator局部状态目前是进程内对象，R侧状态和资源账本才是SQLite持久化；
- 当前没有HTTP服务、无线网络模拟器或自动重传定时器；
- 没有实现COUNTER、STATUS恢复和自动到期扫描；
- `canonical_bytes`是开发期确定性JSON编码，不是完整RFC 8785实现；
- `dev_signature`仅生成格式合规的测试占位值，不执行ES256签名；
- SQLite的单写者事务适合验证语义，不代表最终6G边缘部署架构。

因此，本实现可以用于状态机和故障实验基线，但不能用于真实安全部署。
