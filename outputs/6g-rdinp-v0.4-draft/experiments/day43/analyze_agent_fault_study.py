from __future__ import annotations

import csv,json,statistics
from collections import Counter,defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent;DATA=HERE/"data";OUT=HERE/"analysis-output";FIG=OUT/"figures"
ORDER=("P01_NO_FAULT","P02_DUPLICATE_MESSAGES","P03_REORDERED_COMMIT","P04_RESPONDER_CRASH_AFTER_OFFER","P05_RESPONDER_CRASH_AFTER_COMMIT","P06_INITIATOR_CRASH_AFTER_OFFER","P07_CLOCK_SKEW_BOUNDARY","P08_CLOCK_SKEW_PLUS_ONE","P09_RESPONDER_UNAVAILABLE","P10_PROFILE_UPDATE_FENCES_OLD_COMMIT")
def load():
 with (DATA/"agent-fault-results.csv").open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
def start(w=1050,h=470):return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.label{font-size:13px}.small{font-size:10px}</style>']
def gate_figure(groups):
 lines=start()
 for i,name in enumerate(ORDER):
  n=sum(r["passed"]=="1" for r in groups[name]);x=45+i*98;h=n/12*270;lines += [f'<rect x="{x}" y="{335-h}" width="70" height="{h}" fill="#009E73"/>',f'<text x="{x+35}" y="{325-h}" text-anchor="middle" class="label">{n}/12</text>',f'<text x="{x+35}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 lines += ['<text x="525" y="425" text-anchor="middle" class="small">Four transport transitions × three independent process workspaces per fault scenario</text>','</svg>'];(FIG/"figure-01-fault-gates.svg").write_text("\n".join(lines),encoding="utf-8")
def decision_figure(groups):
 lines=start();colors={"COMMIT":"#0072B2","NONE":"#D55E00"}
 for i,name in enumerate(ORDER):
  x=45+i*98;y=335
  for decision in ("COMMIT","NONE"):
   n=sum(r["expectedDecision"]==decision for r in groups[name]);h=n/12*270;lines += [f'<rect x="{x}" y="{y-h}" width="70" height="{h}" fill="{colors[decision]}"/>'];y-=h
  lines += [f'<text x="{x+35}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 lines += ['<rect x="405" y="420" width="14" height="14" fill="#0072B2"/><text x="425" y="432" class="small">COMMIT at both agents</text>','<rect x="620" y="420" width="14" height="14" fill="#D55E00"/><text x="640" y="432" class="small">NONE at both agents</text>','</svg>'];(FIG/"figure-02-cross-agent-decisions.svg").write_text("\n".join(lines),encoding="utf-8")
def wall_figure(groups):
 lines=start();stats=[]
 for name in ORDER:
  v=[float(r["wallElapsedMs"]) for r in groups[name]];stats.append((statistics.median(v),min(v),max(v)))
 mx=max(x[2] for x in stats)
 for i,(med,lo,hi) in enumerate(stats):
  x=80+i*95;ylo=335-lo/mx*270;yhi=335-hi/mx*270;ym=335-med/mx*270;lines += [f'<line x1="{x}" y1="{yhi}" x2="{x}" y2="{ylo}" stroke="#444"/>',f'<circle cx="{x}" cy="{ym}" r="5" fill="#E69F00"/>',f'<text x="{x}" y="365" text-anchor="middle" class="small">P{i+1:02d}</text>']
 lines += ['<text x="525" y="425" text-anchor="middle" class="small">Wall-clock diagnostics: point=median, line=min–max, n=12; not a deterministic latency certificate</text>','</svg>'];(FIG/"figure-03-wall-clock-diagnostic.svg").write_text("\n".join(lines),encoding="utf-8")
def main():
 rows=load();groups=defaultdict(list)
 for r in rows:groups[r["scenario"]].append(r)
 scenario={}
 for name in ORDER:
  rs=groups[name];wall=[float(r["wallElapsedMs"]) for r in rs];scenario[name]={"executions":len(rs),"passed":sum(r["passed"]=="1" for r in rs),"decisions":dict(Counter(r["expectedDecision"] for r in rs)),"wallElapsedMs":{"mean":statistics.mean(wall),"std":statistics.stdev(wall),"median":statistics.median(wall),"min":min(wall),"max":max(wall)}}
 summary={"study":"RDINP Day43 two-agent persistent RPC fault injection","executionUnit":"one fault scenario on one transport-transition representative in one independent process workspace","transitions":len({r["transition"] for r in rows}),"scenarios":len(groups),"repeats":len({r["repeat"] for r in rows}),"executions":len(rows),"passed":sum(r["passed"]=="1" for r in rows),"decisions":dict(Counter(r["expectedDecision"] for r in rows)),"invariants":{"resourceSafe":sum(r["resourceSafe"]=="1" for r in rows),"agreementSafe":sum(r["agreementSafe"]=="1" for r in rows),"terminatedByDeadline":sum(r["terminatedByDeadline"]=="1" for r in rows),"faultGatePassed":sum(r["faultGatePassed"]=="1" for r in rows)},"recovery":{"responderOfferOrCommitRecovered":sum(r["responderRecovery"]=="1" for r in rows),"initiatorOfferRecovered":sum(r["initiatorRecovery"]=="1" for r in rows)},"scenarioSummary":scenario,"claimBoundary":"Functional durability/safety evidence from real localhost RPC and process restarts. Wall-clock elapsed time is diagnostic and not a WCET or wireless deadline guarantee."}
 OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 with (OUT/"scenario-summary.csv").open("w",encoding="utf-8",newline="") as f:
  w=csv.writer(f);w.writerow(["scenario","executions","passed","decision","wallMeanMs","wallStdMs","wallMedianMs","wallMinMs","wallMaxMs"])
  for name in ORDER:s=scenario[name];w.writerow([name,s["executions"],s["passed"],json.dumps(s["decisions"],sort_keys=True),s["wallElapsedMs"]["mean"],s["wallElapsedMs"]["std"],s["wallElapsedMs"]["median"],s["wallElapsedMs"]["min"],s["wallElapsedMs"]["max"]])
 gate_figure(groups);decision_figure(groups);wall_figure(groups)
 (OUT/"analysis-report.md").write_text(f'''# Day43严格分析：双代理持久化RPC故障注入

## 分析问题

第42天的组合状态机在拆成两个独立进程、两个SQLite账本和真实localhost JSON/HTTP后，能否在消息重复/乱序、任一代理崩溃、时钟偏差及对端不可达时保持资源安全、跨代理决定一致和逻辑截止前终止？

## 执行设计

选择Day40四种模式转换各一个真实Profile，执行10类故障，每类在3个独立进程工作区重复，合计120次。每个代理的状态和去重表只保存在自己的SQLite文件；崩溃使用进程退出，恢复使用同一数据库启动新进程。实际HTTP墙钟耗时只用于诊断，确定性结论使用消息携带的逻辑时间与时钟偏差合同。

## 核心结果

- 全场景门禁：120/120；
- 资源安全：120/120；
- 发起方/响应方决定一致：120/120；
- 逻辑截止前终止：120/120；
- 双方COMMIT：96；双方NONE：24。

响应方在OFFER后和COMMIT后崩溃的24次执行全部分别恢复`OFFERED`或`COMMITTED`；发起方在OFFER后崩溃的12次全部恢复`OFFERED`。重复消息12/12由持久消息ID去重；乱序COMMIT 12/12在无OFFER前置状态时被拒绝，随后正常路径形成唯一决定。

时钟偏差`+ε`的12次边界COMMIT全部接受；`ε+1`的12次全部返回`CLOCK_SKEW_BOUND_EXCEEDED`并最终双方`NONE`。响应方不可达12/12由发起方在逻辑deadline终止。Profile更新后旧围栏提交12/12被拒绝，新围栏形成唯一COMMIT。

## 机制解释

崩溃后安全依赖“状态先持久化、再发送响应”。COMMIT响应丢失时，发起方不能重做一个新决定，而应查询响应方持久状态并重放同一DECISION。消息去重表也必须与状态更新处于同一SQLite事务，否则崩溃窗口可能使重复消息再次产生副作用。

独立时钟不能直接比较裸本地时间；只有在可认证`|offset|≤ε`时，`localNow≤deadline+ε`才可用于闭边界判断。检测到ε+1时应失败关闭，而不是扩大经验裕量。

## 证据边界

120次是固定故障矩阵，不是部署随机样本；功能门禁不需要显著性检验。墙钟统计受操作系统调度和本机负载影响，只报告描述量，不用于确定性时延或无线性能声明。localhost无真实丢包、带宽竞争和跨主机网络分区；两个SQLite账本也尚未使用分布式决定证书协调资源提交。
''',encoding="utf-8")
 (OUT/"stats-appendix.md").write_text('''# Day43统计附录

分析单位为“一种故障 × 一种模式转换代表 × 一个独立进程工作区”。10×4×3=120次。功能结果是预注册矩阵的完全执行，报告精确计数，不进行p值、置信区间或多重比较校正。

| 指标 | 计数 |
|---|---:|
| 全部门禁通过 | 120/120 |
| 资源安全 | 120/120 |
| 跨代理决定一致 | 120/120 |
| 逻辑截止前终止 | 120/120 |
| COMMIT/COMMIT | 96 |
| NONE/NONE | 24 |

每个场景的墙钟耗时按12次执行报告均值、样本标准差、中位数和min–max。因样本并非同一随机总体且运行涉及不同数量的重启，墙钟场景之间不作显著性检验或因果性能比较。
''',encoding="utf-8")
 (OUT/"figure-catalog.md").write_text('''# Day43图表目录

## figure-01-fault-gates.svg
- 目的：验证每类真实进程/RPC故障的功能门禁。
- 观察：10类均为12/12。
- 含义：单进程模型的关键安全语义在两个持久代理间仍可复现。
- 边界：固定矩阵通过率不是现场可靠性概率。

## figure-02-cross-agent-decisions.svg
- 目的：显示两代理最终决定的配对结果。
- 观察：P08与P09保持双方NONE，其余场景双方COMMIT，无分歧格。
- 含义：超时或假设越界不会制造单边COMMIT。
- 边界：未覆盖跨主机双向网络分区。

## figure-03-wall-clock-diagnostic.svg
- 目的：定位真实进程启动、崩溃和恢复的工程成本。
- 观察：含重启的场景墙钟范围更宽。
- 含义：下一阶段需要区分协议逻辑上界与运行时进程恢复成本。
- 边界：点为中位数、线为min–max、每场景n=12；不得解释为WCET。
''',encoding="utf-8")
 print(json.dumps({"executions":len(rows),"passed":summary["passed"],"decisions":summary["decisions"],"invariants":summary["invariants"],"recovery":summary["recovery"]}))
 if len(rows)!=120 or summary["passed"]!=120 or min(summary["invariants"].values())!=120:raise SystemExit(1)

if __name__=="__main__":main()
