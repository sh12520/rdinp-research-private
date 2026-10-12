# Day41图表目录

## figure-01-final-state.svg
展示每类场景的TENTATIVE、COMMITTED或无活动预留终态。资源不足唯一落入无活动预留，提交后切换唯一保持COMMITTED。

## figure-02-old-release.svg
展示旧预留何时释放。仅进入有效新版本替换评估的三个场景释放旧预留；陈旧、围栏错误及COMMIT后请求不触碰旧额度。

## figure-03-allocation-ratio.svg
展示最终总分配与场景目标的比值。可行、重复、陈旧、提交后和围栏场景均为1；资源不足为0，体现失败关闭而不是回退旧模式。
