# Figure catalog

## Figure 1 — environment capabilities

- 文件：`figures/figure-01-environment-capabilities.svg`
- 目的：显示进入内核基线前的逐项阻塞位置。
- 观察：当前9项能力中1项可用。
- 含义：不能在当前会话执行netns/netem实验，必须先完成系统准备。

## Figure 2 — package validation

- 文件：`figures/figure-02-package-validation.svg`
- 目的：区分实验包准备完成与实验运行完成。
- 观察：制品8/8、Shell 6/6、Python 2/2静态通过。
- 含义：系统准备完成后无需重新设计拓扑，但仍必须做真实运行验证。

## Figure 3 — kernel evidence

- 文件：`figures/figure-03-kernel-evidence.svg`
- 目的：防止用脚本存在替代真实内核证据。
- 观察：五类预期证据当前为5/5。
- 含义：Day57运行门禁通过，下一步检验有界丢包内外的结果分离。
