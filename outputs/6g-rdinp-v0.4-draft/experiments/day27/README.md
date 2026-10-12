# Day27：多资源原子Bundle

研究问题：逐资源容量安全是否足以保证意图所需资源Bundle的全有或全无，以及确定性无死锁？

比较机制：

- `per-resource-eager-commit`：逐维永久提交；
- `unordered-hold-and-wait`：无序逐维tentative获取；
- `ordered-hold-and-wait`：按固定顺序逐维获取；
- `RDINP-atomic-vector`：在一个可串行化事务中检查并预留整个资源向量。

一键复现：

```powershell
pwsh -NoProfile -File .\Test-MultiResourceStudy.ps1
```

输出包括28,800条种子级方法运行、条件汇总、12项焦点配对比较、强制等待环轨迹、4张SVG图、严格分析报告、统计附录和SHA-256清单。

范围限制：当前只验证一个逻辑Reservation Authority。跨多个独立资源智能体的分布式原子提交尚未解决。
