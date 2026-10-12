# 进程崩溃与幂等恢复测试

测试使用独立Python子进程操作真实SQLite文件。到达指定failpoint时调用`os._exit(97)`，不执行异常处理、显式ROLLBACK或连接关闭，以模拟进程突然终止。父进程随后重新打开数据库并检查SQLite恢复结果。

覆盖14项进程崩溃与重放路径：

- PROFILE_UPDATE的验证后、状态写入后、ACK缓存后、COMMIT后；
- PROFILE_REVOKE的状态/资源写入后、COMMIT后；
- RDINP COMMIT的资源账本写入后、证书/缓存写入后、COMMIT后；
- REVOKE_PENDING到期释放的状态写入后、审计写入后、COMMIT后；
- ACK丢失后的相同消息重放、未认证重放和冲突COMMIT。

运行：

```powershell
pwsh -NoProfile -File .\Test-CrashRecovery.ps1
```

退出码97表示故障注入子进程确实命中了预期崩溃点；测试进程最终退出0才表示恢复状态符合规范。
