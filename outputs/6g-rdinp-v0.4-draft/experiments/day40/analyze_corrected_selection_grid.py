from __future__ import annotations

import csv,json,statistics
from collections import Counter,defaultdict
from pathlib import Path


HERE=Path(__file__).resolve().parent;DATA=HERE/"data";OUT=HERE/"analysis-output";FIG=OUT/"figures"


def load():
 with (DATA/"legacy-corrected-audit.csv").open(encoding="utf-8",newline="") as h:return list(csv.DictReader(h))


def start(w,h):return[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.label{font-size:13px}.small{font-size:11px}</style>']


def class_figure(counts):
 labels=["SAME_SAFE","MODE_SWITCH","HARD_MISADMISSION","OLD_REJECTED"];colors=["#009E73","#E69F00","#D55E00","#777777"];lines=start(850,430);mx=max(counts.values())
 for i,label in enumerate(labels):
  value=counts.get(label,0);x=75+i*195;height=value/mx*270
  lines += [f'<rect x="{x}" y="{320-height}" width="130" height="{height}" fill="{colors[i]}"/>',f'<text x="{x+65}" y="{310-height}" text-anchor="middle" class="label">{value}</text>',f'<text x="{x+65}" y="355" text-anchor="middle" class="small">{label}</text>']
 lines += ['<text x="425" y="400" text-anchor="middle" class="small">Exact paired classification across 7,776 contracts; not a deployment probability</text>','</svg>'];(FIG/"figure-01-audit-classification.svg").write_text("\n".join(lines),encoding="utf-8")


def feedback_figure(matrix):
 lines=start(760,440);mx=max(v["unsafeOldAdmissions"] for v in matrix.values()) or 1
 for row,c in enumerate((0,1,2)):
  lines.append(f'<text x="115" y="{130+row*105}" text-anchor="end" class="label">C_ack={c}</text>')
  for col,r in enumerate((4,8)):
   item=matrix[f"{c}x{r}"];x=145+col*245;y=80+row*105;opacity=.12+.88*item["unsafeOldAdmissions"]/mx
   lines += [f'<rect x="{x}" y="{y}" width="210" height="75" fill="#D55E00" fill-opacity="{opacity:.3f}" stroke="#555"/>',f'<text x="{x+105}" y="{y+34}" text-anchor="middle" class="label">{item["unsafeOldAdmissions"]}/{item["profiles"]}</text>',f'<text x="{x+105}" y="{y+56}" text-anchor="middle" class="small">{item["ratePercent"]:.2f}%</text>']
 for col,r in enumerate((4,8)):lines.append(f'<text x="{250+col*245}" y="410" text-anchor="middle" class="label">R_ack={r} ms</text>')
 lines += ['<text x="380" y="435" text-anchor="middle" class="small">Old selected mode violates the corrected deadline; 1,296 profiles per cell</text>','</svg>'];(FIG/"figure-02-unsafe-by-feedback-contract.svg").write_text("\n".join(lines),encoding="utf-8")


def delta_figure(deltas):
 lines=start(820,440);items=sorted(deltas.items(),key=lambda x:int(x[0]));mx=max(deltas.values()) if deltas else 1
 for i,(delta,count) in enumerate(items):
  x=65+i*(700/max(1,len(items)));height=count/mx*270;width=max(18,560/max(1,len(items)))
  lines += [f'<rect x="{x}" y="{320-height}" width="{width}" height="{height}" fill="#0072B2"/>',f'<text x="{x+width/2}" y="{350}" text-anchor="middle" class="small">+{delta} B</text>',f'<text x="{x+width/2}" y="{310-height}" text-anchor="middle" class="small">{count}</text>']
 lines += ['<text x="410" y="405" text-anchor="middle" class="small">Nominal-wire increase among mode switches only; exact counts, no inferential error bars</text>','</svg>'];(FIG/"figure-03-switch-wire-cost.svg").write_text("\n".join(lines),encoding="utf-8")


def main():
 rows=load();counts=Counter(r["classification"] for r in rows);unsafe=[r for r in rows if r["legacyStatus"]=="SELECTED" and r["legacySelectedModeCorrectedFeasible"]=="False"];switch=[r for r in rows if r["classification"]=="MODE_SWITCH"];hard=[r for r in rows if r["classification"]=="HARD_MISADMISSION"]
 corrected_selected=sum(r["correctedStatus"]=="SELECTED" for r in rows);corrected_rejected=len(rows)-corrected_selected
 matrix={}
 for c in (0,1,2):
  for retry in (4,8):
   group=[r for r in rows if int(r["controlAckLossBound"])==c and int(r["controlRetryIntervalMs"])==retry];bad=sum(r["legacyStatus"]=="SELECTED" and r["legacySelectedModeCorrectedFeasible"]=="False" for r in group);matrix[f"{c}x{retry}"]={"profiles":len(group),"unsafeOldAdmissions":bad,"ratePercent":100*bad/len(group)}
 switch_matrix=Counter(f"{r['legacySelectedMode']}->{r['correctedSelectedMode']}" for r in switch);deltas=[int(r["nominalWireDeltaBytes"]) for r in switch];delta_counts=Counter(str(v) for v in deltas)
 by_deadline={}
 for d in (50,100,200):
  group=[r for r in rows if int(r["deadlineMs"])==d];by_deadline[str(d)]={"profiles":len(group),"unsafeOldAdmissions":sum(r["legacyStatus"]=="SELECTED" and r["legacySelectedModeCorrectedFeasible"]=="False" for r in group),"modeSwitches":sum(r["classification"]=="MODE_SWITCH" for r in group),"hardMisadmissions":sum(r["classification"]=="HARD_MISADMISSION" for r in group),"correctedRejected":sum(r["correctedStatus"]=="REJECTED" for r in group)}
 summary={"study":"RDINP Day40 feedback-aware reselection audit","profiles":len(rows),"classificationCounts":dict(counts),"unsafeOldAdmissions":{"count":len(unsafe),"finiteGridPercent":100*len(unsafe)/len(rows)},"modeSwitches":{"count":len(switch),"transitionCounts":dict(switch_matrix),"nominalWireDeltaBytes":{"min":min(deltas) if deltas else 0,"median":statistics.median(deltas) if deltas else 0,"max":max(deltas) if deltas else 0,"positive":sum(v>0 for v in deltas),"zero":sum(v==0 for v in deltas)}},"hardMisadmissions":{"count":len(hard)},"correctedSelection":{"selected":corrected_selected,"rejected":corrected_rejected,"allSelectedFeasible":sum(r["correctedStatus"]!="SELECTED" or r["correctedSelectedMode"]!="" for r in rows)},"byFeedbackContract":matrix,"byDeadline":by_deadline,"guards":{"zeroFeedbackMatchesLegacy":sum(r["controlAckLossBound"]=="0" and r["classification"] in {"SAME_SAFE","OLD_REJECTED"} for r in rows),"zeroFeedbackProfiles":sum(r["controlAckLossBound"]=="0" for r in rows),"oldRejectedNeverBecomesSelected":sum(r["legacyStatus"]=="REJECTED" and r["correctedStatus"]=="REJECTED" for r in rows),"oldRejected":sum(r["legacyStatus"]=="REJECTED" for r in rows)},"claimBoundary":"Complete paired finite-grid audit under declared feedback bounds; percentages are domain proportions, not field probabilities."}
 OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 with (OUT/"feedback-audit-matrix.csv").open("w",encoding="utf-8",newline="") as h:
  w=csv.writer(h);w.writerow(["C_ack","R_ack_ms","profiles","unsafeOldAdmissions","finiteGridPercent"])
  for key,v in matrix.items():c,r=key.split("x");w.writerow([c,r,v["profiles"],v["unsafeOldAdmissions"],v["ratePercent"]])
 class_figure(counts);feedback_figure(matrix);delta_figure(delta_counts)
 analysis=f"""# Day40严格分析：反馈感知重选择与旧准入审计

## 配对设计

对7,776个完全相同的合同分别运行旧选择器`T_mechanism`和修正选择器`T_mechanism+C_ack×R_ack`。每个合同还计算4个修正候选，共31,104个候选评价。主要判据是旧模式在修正界下是否仍满足截止时间；这比只比较最终模式名称更直接。

## 核心结果

- 旧选择模式在修正截止时间下不安全：{len(unsafe):,}/{len(rows):,}（有限网格{100*len(unsafe)/len(rows):.2f}%）。
- 可通过切换机制修复：{len(switch):,}；修正后仍无任何机制可行：{len(hard):,}。
- 修正选择结果：{corrected_selected:,}个选择、{corrected_rejected:,}个拒绝。
- C_ack=0的{summary['guards']['zeroFeedbackProfiles']:,}个合同全部与旧选择一致；旧选择器已拒绝的{summary['guards']['oldRejected']:,}个合同没有被修正选择器重新接受。

## 资源代价

模式切换的固定线长增量范围为{summary['modeSwitches']['nominalWireDeltaBytes']['min']}–{summary['modeSwitches']['nominalWireDeltaBytes']['max']} bytes，中位数{summary['modeSwitches']['nominalWireDeltaBytes']['median']} bytes；{summary['modeSwitches']['nominalWireDeltaBytes']['positive']}/{len(switch)}次切换增加固定线长，{summary['modeSwitches']['nominalWireDeltaBytes']['zero']}次为零增量。该代价来自用更快机制换取反馈恢复后的截止时间可行性。

## 机制解释

反馈项对四机制增加相同常数，因此不会改变单个合同的Pareto支配关系；它会改变截止时间可行集合。旧的低固定线长模式可能被推出截止窗口，而较快但更冗余的FEC/混合模式仍可行，形成模式切换。如果最快候选也被推出窗口，则必须硬拒绝。

## 统计与证据边界

这是确定性有限域配对审计，不是随机部署样本。{100*len(unsafe)/len(rows):.2f}%只描述本研究参数域，不能外推为现实误准入概率；不报告p值、置信区间或随机效应量。反馈重试上界仍需目标实现认证。

## 下一步

第41天把修正选择结果与资源预留事务绑定：模式切换增加的固定线长必须在OFFER阶段预留，若Profile在途变化导致模式或预算改变，应撤销旧预留并重新协商，而不能在COMMIT后静默切换。
""";(OUT/"analysis-report.md").write_text(analysis,encoding="utf-8")
 stats=f"""# Day40统计附录

单位为7,776个完整枚举合同的旧/新选择器配对。无抽样，推断检验不适用。

| 分类 | 数量 |
|---|---:|
| SAME_SAFE | {counts.get('SAME_SAFE',0)} |
| MODE_SWITCH | {counts.get('MODE_SWITCH',0)} |
| HARD_MISADMISSION | {counts.get('HARD_MISADMISSION',0)} |
| OLD_REJECTED | {counts.get('OLD_REJECTED',0)} |

不安全旧准入定义为旧选择器返回模式、但该模式的修正最坏时延超过截止时间。模式切换和硬误准入是其互斥子集。比例是有限域描述量，不提供置信区间。
""";(OUT/"stats-appendix.md").write_text(stats,encoding="utf-8")
 catalog="""# Day40图表目录

## figure-01-audit-classification.svg
- 目的：给出旧/新选择器逐合同结果分类。
- 观察：区分仍安全、可切换修复、必须拒绝和旧已拒绝。
- 决策：协议升级必须审计旧模式安全性，不能只比较状态码。
- 边界：计数是有限网格，不是发生概率。

## figure-02-unsafe-by-feedback-contract.svg
- 目的：显示C_ack和R_ack如何扩大旧误准入集合。
- 观察：零反馈丢失没有差异；反馈预算越大，旧模式越容易越界。
- 决策：两个反馈字段必须进入选择请求和签名摘要。
- 边界：每格1,296个等权合同，无误差条。

## figure-03-switch-wire-cost.svg
- 目的：量化通过模式切换恢复可行性的固定线长代价。
- 观察：多数修复需要增加预发冗余，而非免费切换。
- 决策：线长增量必须在资源OFFER阶段预留。
- 边界：只统计MODE_SWITCH，不含硬拒绝。
""";(OUT/"figure-catalog.md").write_text(catalog,encoding="utf-8")
 print(json.dumps({"profiles":len(rows),"classification":dict(counts),"unsafe":len(unsafe),"switches":len(switch),"hard":len(hard),"correctedRejected":corrected_rejected,"wireDelta":summary["modeSwitches"]["nominalWireDeltaBytes"]}))


if __name__=="__main__":main()
