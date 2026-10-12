# 有界无线时序与Profile生命周期组合模型

`RDINP_TimedProfile.tla`把V0.3的双向有界传输和deadline机制，与V0.4的Profile更新、撤销、固定摘要及漂移告警放进同一状态空间。

模型显式交错：

- PROPOSE、OFFER、COMMIT、COMMIT_ACK和终止通知；
- 双向连续丢包、重传间隔、传播和处理时延的合成上界；
- Profile在线更新和三种撤销范围；
- COMMIT在途时的撤销待决保护；
- Profile有效期覆盖协商deadline；
- 紧急撤销后的RECOVERY_REQUIRED与资源保留。

运行全部配置：

```powershell
pwsh -NoProfile -File .\Test-CombinedFormal.ps1
```

判定规则：两个正向配置必须完成全部状态搜索并验证安全/活性；四个负向配置必须各自生成目标不变量反例。

## 组合模型新增的协议规则

资源方无法可靠区分“发起方尚未COMMIT”和“COMMIT已发送但仍在网络中”。因此，只要已签发OFFER且Reservation的COMMIT接收窗口尚未关闭，资源方就不能因为`ALL_NON_COMMITTED`或`EMERGENCY_ALL`立即释放对应Reservation。它必须阻止新准入并把撤销标记为待决，让合法COMMIT在原`ReservationUntil`内完成；若到期仍无COMMIT，再释放暂态资源。否则发起方可能已经越过不可逆点，而资源方却把同一资源分配给其他协商。
