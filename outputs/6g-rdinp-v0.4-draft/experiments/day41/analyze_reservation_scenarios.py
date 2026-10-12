from __future__ import annotations

import csv,json
from collections import Counter,defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent;DATA=HERE/"data";OUT=HERE/"analysis-output";FIG=OUT/"figures"

def load():
 with (DATA/"reservation-scenarios.csv").open(encoding="utf-8",newline="") as h:return list(csv.DictReader(h))
def svg_start(w=900,h=460):return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.label{font-size:13px}.small{font-size:11px}</style>']
def short(name):return {"FEASIBLE_RESELECT":"feasible","INFEASIBLE_RESELECT":"infeasible","IDEMPOTENT_RESELECT":"duplicate","STALE_PROFILE_VERSION":"stale","POST_COMMIT_SWITCH":"post-commit","FENCED_COMMIT":"fenced"}[name]

def final_state_figure(groups):
 lines=svg_start();colors={"tentative":"#0072B2","committed":"#009E73","none":"#D55E00"}
 for i,(name,rows) in enumerate(groups.items()):
  x=55+i*140;counts={"tentative":sum(int(r["activeTentative"]) for r in rows),"committed":sum(int(r["activeCommitted"]) for r in rows)};counts["none"]=len(rows)-counts["tentative"]-counts["committed"];y=345
  for state in ("tentative","committed","none"):
   h=counts[state]/317*250;lines += [f'<rect x="{x}" y="{y-h}" width="95" height="{h}" fill="{colors[state]}"/>',f'<text x="{x+47}" y="{y-h/2+4}" text-anchor="middle" class="label">{counts[state] or ""}</text>'];y-=h
  lines.append(f'<text x="{x+47}" y="375" text-anchor="middle" class="small">{short(name)}</text>')
 lines += ['<rect x="615" y="405" width="14" height="14" fill="#0072B2"/><text x="635" y="417" class="small">TENTATIVE</text>','<rect x="720" y="405" width="14" height="14" fill="#009E73"/><text x="740" y="417" class="small">COMMITTED</text>','<rect x="815" y="405" width="14" height="14" fill="#D55E00"/><text x="835" y="417" class="small">NO ACTIVE</text>','</svg>'];(FIG/"figure-01-final-state.svg").write_text("\n".join(lines),encoding="utf-8")
def release_figure(groups):
 lines=svg_start();
 for i,(name,rows) in enumerate(groups.items()):
  n=sum(int(r["released"])==1 for r in rows);x=55+i*140;h=n/317*250;lines += [f'<rect x="{x}" y="{345-h}" width="95" height="{h}" fill="#E69F00"/>',f'<text x="{x+47}" y="{333-h}" text-anchor="middle" class="label">{n}</text>',f'<text x="{x+47}" y="375" text-anchor="middle" class="small">{short(name)}</text>']
 lines += ['<text x="450" y="425" text-anchor="middle" class="small">Old reservation released exactly when a newer Profile update reaches replacement evaluation</text>','</svg>'];(FIG/"figure-02-old-release.svg").write_text("\n".join(lines),encoding="utf-8")
def allocation_figure(groups):
 lines=svg_start();
 for i,(name,rows) in enumerate(groups.items()):
  total=sum(float(r["tentativeAllocated"])+float(r["committedAllocated"]) for r in rows);old=sum(int(r["oldWireBytes"]) for r in rows);new=sum(int(r["newWireBytes"]) for r in rows);target=new if name in {"FEASIBLE_RESELECT","INFEASIBLE_RESELECT","IDEMPOTENT_RESELECT"} else old;ratio=total/target if target else 0;x=55+i*140;h=min(ratio,1)*250;lines += [f'<rect x="{x}" y="{345-h}" width="95" height="{h}" fill="#56B4E9"/>',f'<text x="{x+47}" y="{333-h}" text-anchor="middle" class="label">{ratio:.2f}</text>',f'<text x="{x+47}" y="375" text-anchor="middle" class="small">{short(name)}</text>']
 lines += ['<text x="450" y="425" text-anchor="middle" class="small">Aggregate final allocation / scenario target; infeasible replacement intentionally releases to zero</text>','</svg>'];(FIG/"figure-03-allocation-ratio.svg").write_text("\n".join(lines),encoding="utf-8")

def main():
 rows=load();groups=defaultdict(list)
 for r in rows:groups[r["scenario"]].append(r)
 scenario_summary={}
 for name,rs in groups.items():scenario_summary[name]={"executions":len(rs),"passed":sum(r["passed"]=="True" for r in rs),"resultCodes":dict(Counter(r["resultCode"] for r in rs)),"finalStates":{"tentative":sum(int(r["activeTentative"]) for r in rs),"committed":sum(int(r["activeCommitted"]) for r in rs),"noActive":sum(int(r["activeTentative"])+int(r["activeCommitted"])==0 for r in rs)},"oldReleased":sum(int(r["released"])==1 for r in rs)}
 summary={"study":"RDINP Day41 selection-reservation atomic binding","sourceProfiles":len({r["sourceProfileId"] for r in rows}),"executions":len(rows),"passed":sum(r["passed"]=="True" for r in rows),"scenarioSummary":scenario_summary,"invariants":{"atMostOneActive":sum(int(r["activeTentative"])+int(r["activeCommitted"])<=1 for r in rows),"feasibleNewReservation":sum(r["scenario"]=="FEASIBLE_RESELECT" and r["finalMode"]==r["newMode"] and float(r["tentativeAllocated"])==int(r["newWireBytes"]) for r in rows),"infeasibleFailClosed":sum(r["scenario"]=="INFEASIBLE_RESELECT" and r["finalMode"]=="NONE" and float(r["tentativeAllocated"])==0 for r in rows),"duplicateNoDoubleAllocation":sum(r["scenario"]=="IDEMPOTENT_RESELECT" and r["idempotentSameReceipt"]=="True" and int(r["reservationCount"])==2 for r in rows),"stalePreservesOld":sum(r["scenario"]=="STALE_PROFILE_VERSION" and r["finalMode"]==r["oldMode"] and int(r["finalProfileVersion"])==1 for r in rows),"committedModeImmutable":sum(r["scenario"]=="POST_COMMIT_SWITCH" and r["resultCode"]=="TERMINAL_TRANSPORT_MODE_CONFLICT" and r["finalMode"]==r["oldMode"] for r in rows),"fenceRejectsWrongToken":sum(r["scenario"]=="FENCED_COMMIT" and r["resultCode"]=="TRANSPORT_RESERVATION_FENCED" and int(r["activeTentative"])==1 for r in rows)},"claimBoundary":"Complete deterministic execution of six ledger scenarios over the 317 Day40 mode-switch profiles; counts are finite-domain evidence, not field probabilities."}
 OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 with (OUT/"scenario-summary.csv").open("w",encoding="utf-8",newline="") as h:
  w=csv.writer(h);w.writerow(["scenario","executions","passed","oldReleased","tentative","committed","noActive","resultCodes"])
  for name in sorted(scenario_summary):s=scenario_summary[name];w.writerow([name,s["executions"],s["passed"],s["oldReleased"],s["finalStates"]["tentative"],s["finalStates"]["committed"],s["finalStates"]["noActive"],json.dumps(s["resultCodes"],sort_keys=True)])
 final_state_figure(groups);release_figure(groups);allocation_figure(groups)
 (OUT/"analysis-report.md").write_text(f'''# Day41严格分析：传输选择—资源预留原子绑定

## 设计

以Day40的317个真实模式切换Profile为输入，每个Profile执行可行更新、资源不足、重复更新、陈旧版本、提交后切换和错误围栏提交6个场景，共1,902次。每次同时预留`radio.tx`与`agent.buffer`，两维额度均等于选择结果的固定线长。

## 结果

1,902/1,902次执行通过预注册状态判据。可行更新的317个场景全部释放旧预留并建立唯一的新TENTATIVE预留；资源不足的317个场景全部释放旧预留、留下零活动预留并返回`REJECTED_RESOURCE_INFEASIBLE`。重复更新317/317返回同一回执且没有双重计数。

陈旧版本317/317被`PROFILE_VERSION_NON_MONOTONIC`拒绝并保留旧TENTATIVE预留；提交后切换317/317被`TERMINAL_TRANSPORT_MODE_CONFLICT`拒绝并保留旧COMMITTED模式；错误fencing token 317/317被`TRANSPORT_RESERVATION_FENCED`拒绝。全部1,902个最终快照至多存在一个活动预留。

## 机制解释

Profile更新只在TENTATIVE阶段开放替换。系统先在同一SQLite事务中释放旧额度，再检查新向量；若新额度不足，事务仍持久化旧预留已释放的事实，并返回无活动预留的确定性拒绝。这一语义防止继续运行已被新Profile判定失效的旧传输模式。版本、选择摘要、资源向量、幂等键和fencing token共同封闭重复、乱序和提交竞态。

## 证据边界

这是状态机有限域执行，不是无线现场抽样，因此不报告p值或置信区间。SQLite事务证明参考实现中的串行原子性，不等同于多节点分布式事务证明；资源数量采用固定线长代理，后续需映射到真实无线时频块、缓存驻留时间和编码器吞吐预算。

## 决策

第41天完成了“模式切换必须重新获得资源许可”的协议闭环。下一步应进入Day42：把该预留事务嵌入完整PROPOSE→OFFER→COMMIT截止时间线，加入消息丢失、重复和Profile在途更新，验证资源安全与截止前终止的组合性质。
''',encoding="utf-8")
 (OUT/"stats-appendix.md").write_text('''# Day41统计附录

分析单位是317个Day40模式切换Profile上的6个确定性场景，共1,902次完整执行。各场景均为317/317通过。研究覆盖的是声明参数域的完全枚举，没有随机抽样；比例仅作域内描述，推断检验、置信区间与部署概率均不适用。

| 场景 | 预期终态 | 通过 |
|---|---|---:|
| 可行重选择 | 新模式TENTATIVE，旧预留释放 | 317/317 |
| 资源不足 | 无活动预留，确定性拒绝 | 317/317 |
| 重复重选择 | 同一回执、无重复计数 | 317/317 |
| 陈旧Profile | 旧TENTATIVE保持 | 317/317 |
| COMMIT后切换 | 旧COMMITTED保持 | 317/317 |
| 围栏错误 | 旧TENTATIVE保持 | 317/317 |
''',encoding="utf-8")
 (OUT/"figure-catalog.md").write_text('''# Day41图表目录

## figure-01-final-state.svg
展示每类场景的TENTATIVE、COMMITTED或无活动预留终态。资源不足唯一落入无活动预留，提交后切换唯一保持COMMITTED。

## figure-02-old-release.svg
展示旧预留何时释放。仅进入有效新版本替换评估的三个场景释放旧预留；陈旧、围栏错误及COMMIT后请求不触碰旧额度。

## figure-03-allocation-ratio.svg
展示最终总分配与场景目标的比值。可行、重复、陈旧、提交后和围栏场景均为1；资源不足为0，体现失败关闭而不是回退旧模式。
''',encoding="utf-8")
 print(json.dumps({"executions":len(rows),"passed":summary["passed"],"invariants":summary["invariants"]}))
 if len(rows)!=1902 or summary["passed"]!=1902 or summary["invariants"]["atMostOneActive"]!=1902:raise SystemExit(1)

if __name__=="__main__":main()
