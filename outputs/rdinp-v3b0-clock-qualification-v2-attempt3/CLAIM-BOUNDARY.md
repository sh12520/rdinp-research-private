# 声明边界

本实验可以支持的声明：

1. 冻结的 issuer/verifier/instrument 构建在一次真实 Windows–Ubuntu 跨主机运行中满足预注册协议与证据门禁；
2. 在声明的时延、时间戳误差、漂移和连续丢包假设内，25 个样本可形成非空偏差区间；
3. 双端本地单调时钟能够确定 10 秒有效期和至少 8 秒的组合门限；
4. 候选、过期、boot 变化、nonce/计划/构建/证据替换均 fail-closed。

本实验不能支持的声明：

- UTC 或任一外部时间源绝对正确；
- SHA-256 等同于身份认证或数字签名；
- 应用层中继等同于一般网络、射频或内核丢包模型；
- 未声明的时钟阶跃、非对称时延或超过 100 ppm 漂移仍能满足保证；
- 资格运行中的候选证书可直接用于资源提交；
- V3-B 资源协议已完成组合验证。

最终报告的固定声明为 `CONDITIONAL_CROSS_HOST_CLOCK_IMPLEMENTATION_QUALIFICATION_NOT_UTC_AUTHENTICATION_OR_KERNEL_LOSS`。
