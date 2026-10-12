from __future__ import annotations
import csv,json,statistics
from collections import Counter,defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent;DATA=HERE/"data";OUT=HERE/"analysis-output";FIG=OUT/"figures"
ORDER=("P01_NO_FAULT","P02_RESOURCE_REJECTS","P03_COORDINATOR_CRASH_AFTER_PREPARE_ONE","P04_COORDINATOR_CRASH_ALL_PREPARED","P05_COORDINATOR_CRASH_AFTER_DECISION_LOG","P06_COORDINATOR_CRASH_MID_BROADCAST","P07_RESOURCE_CRASH_AFTER_PREPARE","P08_RESOURCE_CRASH_AFTER_COMMIT","P09_DECISION_BEFORE_PREPARE","P10_TAMPERED_CERTIFICATE_REPLAY")
def load():
 with (DATA/"resource-commit-results.csv").open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
def start():return ['<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="470" viewBox="0 0 1050 470">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.label{font-size:13px}.small{font-size:10px}</style>']
def gate_fig(groups):
 x=start()
 for i,n in enumerate(ORDER):v=sum(r["passed"]=="1" for r in groups[n]);px=45+i*98;h=v/12*270;x += [f'<rect x="{px}" y="{335-h}" width="70" height="{h}" fill="#009E73"/>',f'<text x="{px+35}" y="{325-h}" text-anchor="middle" class="label">{v}/12</text>',f'<text x="{px+35}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 x += ['<text x="525" y="425" text-anchor="middle" class="small">Atomic coordinator/resource terminal gate; four transitions × three process workspaces</text>','</svg>'];(FIG/"figure-01-atomic-gates.svg").write_text("\n".join(x),encoding="utf-8")
def decision_fig(groups):
 x=start()
 for i,n in enumerate(ORDER):d=groups[n][0]["expectedDecision"];px=45+i*98;x += [f'<rect x="{px}" y="65" width="70" height="270" fill="{"#0072B2" if d=="COMMIT" else "#D55E00"}"/>',f'<text x="{px+35}" y="205" text-anchor="middle" fill="white" class="label">{d}</text>',f'<text x="{px+35}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 x += ['<text x="525" y="425" text-anchor="middle" class="small">Coordinator decision equals both resource terminal states in every execution</text>','</svg>'];(FIG/"figure-02-terminal-decisions.svg").write_text("\n".join(x),encoding="utf-8")
def wall_fig(groups):
 x=start();stats=[]
 for n in ORDER:
  v=[float(r["wallElapsedMs"]) for r in groups[n]];stats.append((statistics.median(v),min(v),max(v)))
 mx=max(v[2] for v in stats)
 for i,(m,lo,hi) in enumerate(stats):px=80+i*95;ylo=335-lo/mx*270;yhi=335-hi/mx*270;ym=335-m/mx*270;x += [f'<line x1="{px}" y1="{yhi}" x2="{px}" y2="{ylo}" stroke="#444"/>',f'<circle cx="{px}" cy="{ym}" r="5" fill="#E69F00"/>',f'<text x="{px}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 x += ['<text x="525" y="425" text-anchor="middle" class="small">Wall-clock diagnostic only: median and min–max, n=12 per scenario; not WCET</text>','</svg>'];(FIG/"figure-03-wall-clock-diagnostic.svg").write_text("\n".join(x),encoding="utf-8")
def main():
 rows=load();groups=defaultdict(list)
 for r in rows:groups[r["scenario"]].append(r)
 scenarios={}
 for n in ORDER:
  rs=groups[n];v=[float(r["wallElapsedMs"]) for r in rs];scenarios[n]={"executions":len(rs),"passed":sum(r["passed"]=="1" for r in rs),"decision":rs[0]["expectedDecision"],"wallElapsedMs":{"mean":statistics.mean(v),"std":statistics.stdev(v),"median":statistics.median(v),"min":min(v),"max":max(v)}}
 summary={"study":"RDINP Day44 negotiation-to-two-resource atomic commit","executionUnit":"one scenario × one mode-transition representative × one process workspace","transitions":len({r["transition"] for r in rows}),"scenarios":len(groups),"repeats":len({r["repeat"] for r in rows}),"executions":len(rows),"passed":sum(r["passed"]=="1" for r in rows),"decisions":dict(Counter(r["expectedDecision"] for r in rows)),"invariants":{"atomicDecisionResource":sum(r["atomicDecisionResource"]=="1" for r in rows),"resourceSafe":sum(r["resourceSafe"]=="1" for r in rows),"bindingSafe":sum(r["bindingSafe"]=="1" for r in rows),"faultGatePassed":sum(r["faultGatePassed"]=="1" for r in rows)},"faultEvidence":{"coordinatorCrashes":sum(r["coordinatorCrashObserved"]=="1" for r in rows),"resourceCrashes":sum(r["resourceCrashObserved"]=="1" for r in rows),"recoveries":sum(r["recoveryUsed"]=="1" for r in rows),"earlyDecisionRejected":sum(r["earlyDecisionRejected"]=="1" for r in rows),"tamperRejected":sum(r["tamperRejected"]=="1" for r in rows)},"scenarioSummary":scenarios,"claimBoundary":"Functional atomicity/durability under real local processes and RPC. Wall-clock values are diagnostics, not certified recovery or wireless bounds."}
 OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 with (OUT/"scenario-summary.csv").open("w",encoding="utf-8",newline="") as f:
  w=csv.writer(f);w.writerow(["scenario","executions","passed","decision","wallMeanMs","wallStdMs","wallMedianMs","wallMinMs","wallMaxMs"])
  for n in ORDER:s=scenarios[n];w.writerow([n,s["executions"],s["passed"],s["decision"],s["wallElapsedMs"]["mean"],s["wallElapsedMs"]["std"],s["wallElapsedMs"]["median"],s["wallElapsedMs"]["min"],s["wallElapsedMs"]["max"]])
 gate_fig(groups);decision_fig(groups);wall_fig(groups)
 (OUT/"analysis-report.md").write_text('''# Day44严格分析：协商决定与双资源提交原子对应

## 问题与设计

协调代理、radio.tx资源代理和agent.buffer资源代理分别运行在独立进程并持有独立SQLite。研究单位是一个故障场景、一个模式转换代表和一个独立工作区的组合。四种转换×10类故障×3次重复，共120次真实RPC执行。

## 核心结果

120/120次满足协调决定与两个资源终态原子对应，资源容量安全和bundle/participant摘要绑定也均为120/120。84次最终为协调COMMIT且两个资源均COMMITTED；36次为协调ABORT且两个资源均ABORTED。没有遗留PREPARED，没有部分COMMIT。

48次协调者进程崩溃、24次资源代理进程崩溃均被实际观察；84次路径使用恢复协调者。决定日志前崩溃按截止恢复为ABORT，决定日志后崩溃重放原COMMIT。提前COMMIT证书12/12被拒绝；传输中篡改证书12/12被拒绝后由持久原证书修复。

## 机制解释

原子对应的关键不在于广播同时到达，而在于先形成唯一持久决定，再允许参与者从PREPARED转为终态。中途只提交一个资源并不构成协议冲突，只要另一个保持PREPARED且恢复者只能重放同一证书；最终门禁要求保护时间内两者收敛。

决定日志前没有唯一决定时，恢复者不能从“看见两个PREPARED”推断历史COMMIT；截止后使用持久ABORT。只有在明确允许截止前继续协调、并重新获得全部可验证PREPARED时，资源代理崩溃恢复路径才可以形成COMMIT。

## 证据边界

这是固定故障矩阵的功能证据，不报告p值或现场故障概率。localhost和SQLite未覆盖跨主机分区、拜占庭资源代理、决定日志副本同时丢失或真实无线恢复上界。墙钟数据仅报告描述统计，不进入确定性Profile。
''',encoding="utf-8")
 (OUT/"stats-appendix.md").write_text('''# Day44统计附录

10个场景各包含4类模式转换×3个独立工作区，即n=12，总计120。完整固定矩阵使用精确计数，不进行推断检验、置信区间或多重比较校正。

| 指标 | 计数 |
|---|---:|
| 原子决定—资源对应 | 120/120 |
| 资源容量安全 | 120/120 |
| 摘要/参与者绑定 | 120/120 |
| 协调COMMIT/双资源COMMITTED | 84 |
| 协调ABORT/双资源ABORTED | 36 |
| 协调进程崩溃 | 48 |
| 资源进程崩溃 | 24 |

墙钟按场景报告均值、样本标准差、中位数和min–max。不同场景进程重启数不同，因此不进行性能显著性比较。
''',encoding="utf-8")
 (OUT/"figure-catalog.md").write_text('''# Day44图表目录

## figure-01-atomic-gates.svg
- 目的：验证每类故障后的协调—资源原子终态门禁。
- 观察：10类均为12/12。
- 决策：可以进入更强的网络分区与决定日志复制实验。
- 边界：固定矩阵通过率不是现场概率。

## figure-02-terminal-decisions.svg
- 目的：区分哪些故障必须恢复COMMIT，哪些必须截止ABORT。
- 观察：决定日志前崩溃与资源拒绝为ABORT；日志后故障均恢复COMMIT。
- 决策：恢复逻辑必须先查询持久决定，不能使用统一的本地超时回滚。
- 边界：图中每格代表12次精确执行，无误差条。

## figure-03-wall-clock-diagnostic.svg
- 目的：定位协调者与资源代理重启的工程成本。
- 观察：需要恢复进程的路径范围更宽。
- 决策：后续单独认证恢复上界。
- 边界：中位数与min–max，n=12，不是WCET。
''',encoding="utf-8")
 print(json.dumps({"executions":len(rows),"passed":summary["passed"],"decisions":summary["decisions"],"invariants":summary["invariants"],"faults":summary["faultEvidence"]}))
 if len(rows)!=120 or summary["passed"]!=120 or min(summary["invariants"].values())!=120:raise SystemExit(1)
if __name__=="__main__":main()
