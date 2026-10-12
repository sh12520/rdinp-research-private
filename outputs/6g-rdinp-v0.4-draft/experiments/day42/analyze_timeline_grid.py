from __future__ import annotations

import csv,json,statistics
from collections import Counter,defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent;DATA=HERE/"data";OUT=HERE/"analysis-output";FIG=OUT/"figures"
ORDER=["NOMINAL_COMMIT","BOUNDARY_LOSS_COMMIT","FEASIBLE_PROFILE_UPDATE","INFEASIBLE_PROFILE_UPDATE","STALE_UPDATE_THEN_COMMIT","COMMIT_CAUSALLY_FIRST","COMMIT_LOSS_B_PLUS_ONE","DEADLINE_SHORT_BY_ONE"]
SHORT={"NOMINAL_COMMIT":"nominal","BOUNDARY_LOSS_COMMIT":"B-boundary","FEASIBLE_PROFILE_UPDATE":"update-ok","INFEASIBLE_PROFILE_UPDATE":"update-no-resource","STALE_UPDATE_THEN_COMMIT":"stale","COMMIT_CAUSALLY_FIRST":"commit-first","COMMIT_LOSS_B_PLUS_ONE":"B+1","DEADLINE_SHORT_BY_ONE":"H-1"}
def load():
 with (DATA/"timeline-results.csv").open(encoding="utf-8",newline="") as h:return list(csv.DictReader(h))
def start(w=980,h=470):return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.label{font-size:13px}.small{font-size:10px}</style>']
def outcome_figure(groups):
 colors={"CONFIRMED":"#009E73","REJECTED_RESOURCE_INFEASIBLE":"#E69F00","REJECTED_TIME_BUDGET":"#D55E00","TERMINATED_ASSUMPTION_BREACH":"#CC79A7"};lines=start()
 for i,name in enumerate(ORDER):
  rs=groups[name];status=rs[0]["terminalStatus"];x=45+i*115;h=len(rs)/3804*270;lines += [f'<rect x="{x}" y="{335-h}" width="82" height="{h}" fill="{colors[status]}"/>',f'<text x="{x+41}" y="{325-h}" text-anchor="middle" class="label">{len(rs)}</text>',f'<text x="{x+41}" y="365" text-anchor="middle" class="small">{SHORT[name]}</text>']
 lines += ['<text x="490" y="430" text-anchor="middle" class="small">Exact finite-domain terminal outcomes; each scenario contains 317 profiles × 12 timing contracts</text>','</svg>'];(FIG/"figure-01-terminal-outcomes.svg").write_text("\n".join(lines),encoding="utf-8")
def bound_figure(rows):
 contracts={r["timingContractId"]:int(r["cycleMs"]) for r in rows};items=sorted(contracts.items(),key=lambda x:(int(x[0].split('-')[1][1:]),int(x[0].split('-')[2][1:]),int(x[0].split('-')[3][1:]))) ;lines=start(1100,500);mx=max(v*3 for _,v in items)
 for i,(name,cycle) in enumerate(items):
  x=45+i*84;hn=2*cycle/mx*300;hu=3*cycle/mx*300;lines += [f'<rect x="{x}" y="{350-hn}" width="28" height="{hn}" fill="#56B4E9"/>',f'<rect x="{x+30}" y="{350-hu}" width="28" height="{hu}" fill="#0072B2"/>',f'<text x="{x+29}" y="375" text-anchor="middle" class="small" transform="rotate(45 {x+29} 375)">{name}</text>']
 lines += ['<rect x="410" y="455" width="14" height="14" fill="#56B4E9"/><text x="430" y="467" class="small">2(H_IR+H_RI), ordinary commit</text>','<rect x="650" y="455" width="14" height="14" fill="#0072B2"/><text x="670" y="467" class="small">3(H_IR+H_RI), one reselection round</text>','</svg>'];(FIG/"figure-02-composed-bounds.svg").write_text("\n".join(lines),encoding="utf-8")
def slack_figure(groups):
 lines=start();mx=max(int(r["deadlineSlackMs"]) for r in groups["DEADLINE_SHORT_BY_ONE"])
 for i,name in enumerate(ORDER):
  values=[int(r["deadlineSlackMs"]) for r in groups[name]];value=statistics.median(values);x=45+i*115;h=value/mx*270 if mx else 0;lines += [f'<rect x="{x}" y="{335-h}" width="82" height="{h}" fill="#E69F00"/>',f'<text x="{x+41}" y="{325-h}" text-anchor="middle" class="label">{value:g}</text>',f'<text x="{x+41}" y="365" text-anchor="middle" class="small">{SHORT[name]}</text>']
 lines += ['<text x="490" y="430" text-anchor="middle" class="small">Median deadline slack (ms); zero denotes exact-bound completion, H-1 is rejected before send</text>','</svg>'];(FIG/"figure-03-deadline-slack.svg").write_text("\n".join(lines),encoding="utf-8")

def main():
 rows=load();groups=defaultdict(list)
 for r in rows:groups[r["scenario"]].append(r)
 scenario={name:{"executions":len(groups[name]),"passed":sum(r["passed"]=="True" for r in groups[name]),"terminalStatusCounts":dict(Counter(r["terminalStatus"] for r in groups[name])),"decisionCounts":dict(Counter(r["decision"] for r in groups[name])),"exactDeadline":sum(int(r["terminalTimeMs"])==int(r["deadlineMs"]) for r in groups[name]),"deadlineSlackMs":{"min":min(int(r["deadlineSlackMs"]) for r in groups[name]),"median":statistics.median(int(r["deadlineSlackMs"]) for r in groups[name]),"max":max(int(r["deadlineSlackMs"]) for r in groups[name])}} for name in ORDER}
 cycles=sorted({int(r["cycleMs"]) for r in rows});summary={"study":"RDINP Day42 end-to-end negotiation timeline composition","sourceProfiles":len({r["sourceProfileId"] for r in rows}),"timingContracts":len({r["timingContractId"] for r in rows}),"scenarios":len(groups),"executions":len(rows),"passed":sum(r["passed"]=="True" for r in rows),"terminalStatusCounts":dict(Counter(r["terminalStatus"] for r in rows)),"decisionCounts":dict(Counter(r["decision"] for r in rows)),"invariants":{"resourceSafe":sum(r["resourceSafe"]=="True" for r in rows),"agreementSafe":sum(r["agreementSafe"]=="True" for r in rows),"terminatedByDeadline":sum(r["terminatedByDeadline"]=="True" for r in rows)},"timing":{"cycleMs":{"min":min(cycles),"median":statistics.median(cycles),"max":max(cycles)},"ordinaryCommitBoundMs":{"min":2*min(cycles),"median":2*statistics.median(cycles),"max":2*max(cycles)},"reselectionBoundMs":{"min":3*min(cycles),"median":3*statistics.median(cycles),"max":3*max(cycles)},"reselectionAddedBoundMs":{"min":min(cycles),"median":statistics.median(cycles),"max":max(cycles)}},"scenarioSummary":scenario,"claimBoundary":"Complete finite-grid execution of 317 mode-switch profiles, 12 declared timing contracts, and eight lifecycle scenarios. No deployment-probability or cross-node atomicity claim."}
 OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 with (OUT/"scenario-summary.csv").open("w",encoding="utf-8",newline="") as h:
  w=csv.writer(h);w.writerow(["scenario","executions","passed","terminalStatus","commitDecisions","noneDecisions","exactDeadline","slackMinMs","slackMedianMs","slackMaxMs"])
  for name in ORDER:s=scenario[name];w.writerow([name,s["executions"],s["passed"],json.dumps(s["terminalStatusCounts"],sort_keys=True),s["decisionCounts"].get("COMMIT",0),s["decisionCounts"].get("NONE",0),s["exactDeadline"],s["deadlineSlackMs"]["min"],s["deadlineSlackMs"]["median"],s["deadlineSlackMs"]["max"]])
 outcome_figure(groups);bound_figure(rows);slack_figure(groups)
 (OUT/"analysis-report.md").write_text(f'''# Day42严格分析：完整协商时间线的组合保证

## 比较问题

将Day41资源事务嵌入PROPOSE、OFFER、Profile重选择、COMMIT和终态回执后，检查三项主不变量是否能同时保持：资源不超配且至多一个活动预留；双方不形成冲突决定；任何路径在合同截止时间内确认、拒绝或终止。

## 研究域

317个真实模式切换Profile与12个方向时序合同交叉，每个组合执行8类路径，共30,432次。单向安全界为`H_X=S_X+B_X×R_X+D_X+P_X+2ε`。普通四腿协商界为`2(H_IR+H_RI)`；增加一次Profile重选择往返后为`3(H_IR+H_RI)`。

## 核心结果

- 资源安全：30,432/30,432；
- 决定一致：30,432/30,432；
- 截止前终止：30,432/30,432；
- 形成唯一COMMIT：19,020条；保持`decision=NONE`：11,412条。

五类成功路径各3,804条。资源不足、`B+1`和总预算少1 ms三类负向路径各3,804条，分别确定性资源拒绝、在保护时刻释放TENTATIVE并无决定终止、发送前拒绝。边界丢包路径3,804/3,804恰在截止时间成功；陈旧更新与COMMIT因果优先路径均保留旧COMMITTED模式。

## 时延代价

12个合同的`H_IR+H_RI`为{summary['timing']['cycleMs']['min']}–{summary['timing']['cycleMs']['max']} ms，中位数{summary['timing']['cycleMs']['median']} ms。普通协商界为{summary['timing']['ordinaryCommitBoundMs']['min']}–{summary['timing']['ordinaryCommitBoundMs']['max']} ms；一次重选择界为{summary['timing']['reselectionBoundMs']['min']}–{summary['timing']['reselectionBoundMs']['max']} ms。Profile在途更新精确增加一个方向往返，即{summary['timing']['reselectionAddedBoundMs']['min']}–{summary['timing']['reselectionAddedBoundMs']['max']} ms。

## 机制解释

组合保证依赖两个前置条件。第一，OFFER的`commitBy`必须为后续COMMIT传输与终态RI回执保留一个完整方向周期；发生重选择时必须重新计算窗口并额外保留一个IR/RI往返。第二，Profile更新和COMMIT竞态按可审计因果顺序处理：先持久化的合法COMMIT冻结模式，较晚更新得到终态冲突；较新Profile先进入替换则旧围栏失效。

## 证据边界

这是声明有限域的确定性枚举，未使用随机样本，因此不报告p值、置信区间或部署成功概率。消息路径用解析上界推进，而非真实无线协议栈；资源原子性仍由单SQLite账本提供。跨基站时钟、消息乱序队列和独立资源代理故障尚需下一轮实现级注入。
''',encoding="utf-8")
 (OUT/"stats-appendix.md").write_text('''# Day42统计附录

单位为一个完整协商时间线。研究域为317个Profile × 12个时序合同 × 8个场景，共30,432次；属于完全枚举，不进行抽样推断、显著性检验或多重比较校正。

| 指标 | 精确计数 |
|---|---:|
| 资源安全 | 30,432/30,432 |
| 决定一致 | 30,432/30,432 |
| 截止前终止 | 30,432/30,432 |
| 唯一COMMIT | 19,020 |
| 无决定拒绝/终止 | 11,412 |

`BOUNDARY_LOSS_COMMIT`使用每条消息恰好B次连续丢失；`COMMIT_LOSS_B_PLUS_ONE`只在COMMIT腿注入B+1；`DEADLINE_SHORT_BY_ONE`将普通协商所需界减1 ms。精确边界成功与少1 ms拒绝构成闭边界判据。
''',encoding="utf-8")
 (OUT/"figure-catalog.md").write_text('''# Day42图表目录

## figure-01-terminal-outcomes.svg
- 目的：比较八类路径的终态与决定义务。
- 观察：五类形成唯一COMMIT；三类负向路径各3,804条并保持无决定。
- 决策：协议必须把资源拒绝、时间拒绝和假设越界终止区分为不同终态。
- 边界：计数来自等权有限网格，不表示现场频率。

## figure-02-composed-bounds.svg
- 目的：显示普通协商与增加一次重选择后的组合最坏界。
- 观察：重选择始终精确增加一个`H_IR+H_RI`周期。
- 决策：Profile在途更新必须重发OFFER并重算窗口，不能复用旧`commitBy`。
- 边界：安全处理时间和无线参数是合同上界，不是实测分位数。

## figure-03-deadline-slack.svg
- 目的：验证闭截止边界与发送前拒绝。
- 观察：七类执行路径的中位余量为0，即在构造的最坏边界终止；H-1路径在发送前结束。
- 决策：等于截止时间允许完成，少1 ms必须拒绝，避免超时后再补救。
- 边界：H-1的余量来自立即拒绝，不代表网络性能富余。
''',encoding="utf-8")
 print(json.dumps({"executions":len(rows),"passed":summary["passed"],"terminal":summary["terminalStatusCounts"],"decisions":summary["decisionCounts"],"invariants":summary["invariants"]}))
 if len(rows)!=30432 or summary["passed"]!=30432 or min(summary["invariants"].values())!=30432:raise SystemExit(1)

if __name__=="__main__":main()
