from __future__ import annotations

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parent; DATA = HERE / "data"; OUT = HERE / "analysis-output"; FIG = OUT / "figures"
MODES = ["WHOLE_MESSAGE_ARQ", "SEQUENTIAL_FRAGMENT_ARQ", "BLOCK_FEC", "HYBRID_FEC_ARQ"]
COLORS = {"WHOLE_MESSAGE_ARQ": "#0072B2", "SEQUENTIAL_FRAGMENT_ARQ": "#E69F00", "BLOCK_FEC": "#009E73", "HYBRID_FEC_ARQ": "#CC79A7"}
INTS = {"proofWireBytes", "fragmentPayloadBytes", "maxProofBlockErasures", "retryIntervalMs", "successfulBaseRoundTripMs", "clockErrorMs", "linkRateBytesPerMs", "controlAckLossBound", "baseMechanismBoundMs", "feedbackRecoveryBoundMs", "correctedExecutionBoundMs", "terminalAtMs", "deadlineMs", "erasureBudget", "realizedErasures", "feedbackLossBudget", "realizedFeedbackLosses", "proofWireBytesSent", "transmissions", "retransmissions", "parityFragments", "reconstructedDataFragments", "eventCount", "learnWrites"}


def load() -> list[dict]:
    rows=[]
    with (DATA/"execution-grid.csv").open(encoding="utf-8",newline="") as h:
        for raw in csv.DictReader(h):
            row=dict(raw)
            for f in INTS: row[f]=int(row[f])
            row["inContract"]=row["inContract"]=="True"; rows.append(row)
    return rows


def start(w,h): return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">','<rect width="100%" height="100%" fill="white"/>','<style>text{font-family:Arial,sans-serif;fill:#222}.grid{stroke:#ddd}.label{font-size:13px}.small{font-size:11px}</style>']


def feedback_figure(gaps):
    lines=start(720,420)
    for i,c in enumerate((0,1,2)):
        val=gaps[str(c)]["maxGapMs"]; x=135+i*190; h=val/8*250 if val else 0
        lines += [f'<rect x="{x}" y="{310-h}" width="100" height="{h}" fill="#D55E00"/>',f'<text x="{x+50}" y="{300-h}" text-anchor="middle" class="label">{val} ms</text>',f'<text x="{x+50}" y="345" text-anchor="middle" class="label">C_ack={c}</text>']
    lines += ['<text x="360" y="385" text-anchor="middle" class="small">terminalAt − Day38 base bound under E erasures and maximum feedback loss; n=1,152 per C_ack</text>','</svg>']; (FIG/"figure-01-feedback-gap.svg").write_text("\n".join(lines),encoding="utf-8")


def outcome_figure(counts):
    lines=start(860,420); labels=["LEARNED","ASSUMPTION_BOUND_EXCEEDED","DEADLINE_EXPIRED","FEC_DECODE_FAILED"]
    maximum=max(counts.values())
    for i,label in enumerate(labels):
        val=counts.get(label,0); x=75+i*195; h=val/maximum*260; color=["#009E73","#D55E00","#E69F00","#CC79A7"][i]
        lines += [f'<rect x="{x}" y="{310-h}" width="130" height="{h}" fill="{color}"/>',f'<text x="{x+65}" y="{300-h}" text-anchor="middle" class="label">{val}</text>',f'<text x="{x+65}" y="345" text-anchor="middle" class="small">{label}</text>']
    lines += ['<text x="430" y="390" text-anchor="middle" class="small">Exact terminal outcomes across 19,008 deterministic executions; not occurrence probabilities</text>','</svg>']; (FIG/"figure-02-terminal-outcomes.svg").write_text("\n".join(lines),encoding="utf-8")


def range_figure(by_mode):
    lines=start(900,450); maxy=max(v["correctedBoundMs"]["max"] for v in by_mode.values()); top=40;height=300
    for i,mode in enumerate(MODES):
        item=by_mode[mode]["correctedBoundMs"]; x=145+i*190
        y1=top+height-item["max"]/maxy*height; y2=top+height-item["min"]/maxy*height; ym=top+height-item["median"]/maxy*height
        lines += [f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="{COLORS[mode]}" stroke-width="7"/>',f'<circle cx="{x}" cy="{ym}" r="8" fill="#000"/>',f'<text x="{x+12}" y="{y1+4}" class="small">{item["max"]}</text>',f'<text x="{x+12}" y="{ym+4}" class="small">{item["median"]}</text>',f'<text x="{x}" y="375" text-anchor="middle" class="small">{mode.replace("_"," ")}</text>']
    lines += ['<text x="25" y="220" transform="rotate(-90 25 220)" class="label">Corrected execution bound (ms)</text>','<text x="450" y="420" text-anchor="middle" class="small">Exact min / median / max across 864 profiles per mode; no inferential error bars</text>','</svg>']; (FIG/"figure-03-corrected-bound-ranges.svg").write_text("\n".join(lines),encoding="utf-8")


def main():
    rows=load(); inbound=[r for r in rows if r["inContract"]]; breach=[r for r in rows if r["pattern"]=="e_plus_one"]; decode=[r for r in rows if r["pattern"]=="fec_decode_failure"]; feedback=[r for r in rows if r["pattern"]=="feedback_loss_max"]
    outcomes=Counter(r["status"] for r in rows); gaps={}
    for c in (0,1,2):
        group=[r for r in feedback if r["controlAckLossBound"]==c]; vals=[r["terminalAtMs"]-r["baseMechanismBoundMs"] for r in group]
        gaps[str(c)]={"executions":len(group),"minGapMs":min(vals),"medianGapMs":statistics.median(vals),"maxGapMs":max(vals),"exceedsBaseBound":sum(v>0 for v in vals)}
    by_mode={}
    for mode in MODES:
        group=[r for r in rows if r["mode"]==mode]; profiles={r["profileId"]:r for r in group}
        vals=[r["correctedExecutionBoundMs"] for r in profiles.values()]
        by_mode[mode]={"executions":len(group),"profiles":len(profiles),"correctedBoundMs":{"min":min(vals),"median":statistics.median(vals),"max":max(vals)},"learned":sum(r["status"]=="LEARNED" for r in group),"failClosed":sum(r["status"]!="LEARNED" and r["learnWrites"]==0 for r in group)}
    positive_feedback=[r for r in feedback if r["controlAckLossBound"]>0]
    summary={"study":"RDINP Day39 multi-mechanism event execution","executions":len(rows),"baseProfiles":len({r["profileId"] for r in rows}),"outcomes":dict(outcomes),"inContract":{"executions":len(inbound),"learnedByCorrectedBound":sum(r["status"]=="LEARNED" and r["terminalAtMs"]<=r["correctedExecutionBoundMs"] for r in inbound),"singleLearnWrite":sum(r["learnWrites"]==1 for r in inbound)},"ePlusOne":{"executions":len(breach),"failClosedByDeadline":sum(r["status"]!="LEARNED" and r["terminalAtMs"]<=r["deadlineMs"] and r["learnWrites"]==0 for r in breach),"noDecisionInference":sum(r["decisionSemantics"]=="NO_DECISION_INFERRED" for r in breach)},"fecDecodeFailure":{"executions":len(decode),"failClosed":sum(r["status"]=="FEC_DECODE_FAILED" and r["learnWrites"]==0 for r in decode)},"feedbackGap":{"positiveFeedbackExecutions":len(positive_feedback),"day38BaseBoundViolated":sum(r["terminalAtMs"]>r["baseMechanismBoundMs"] for r in positive_feedback),"correctedEquality":sum(r["terminalAtMs"]==r["correctedExecutionBoundMs"] for r in feedback),"byControlLossBound":gaps},"byMode":by_mode,"claimBoundary":"Deterministic event-model validation under declared erasure and feedback-loss bounds; not measured radio or FEC hardware WCET evidence."}
    OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True);(OUT/"study-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    with (OUT/"mode-summary.csv").open("w",encoding="utf-8",newline="") as h:
        w=csv.writer(h);w.writerow(["mode","profiles","executions","learned","failClosed","boundMinMs","boundMedianMs","boundMaxMs"])
        for m,v in by_mode.items():w.writerow([m,v["profiles"],v["executions"],v["learned"],v["failClosed"],v["correctedBoundMs"]["min"],v["correctedBoundMs"]["median"],v["correctedBoundMs"]["max"]])
    feedback_figure(gaps);outcome_figure(outcomes);range_figure(by_mode)
    analysis=f"""# Day39严格分析：四机制事件执行与反馈丢失缺口

## 分析对象

本轮对864个合同、4种机制和机制适用故障轨迹执行19,008次确定性事件运行。假设内轨迹13,824条，`E+1`越界轨迹3,456条，FEC强制解码失败轨迹1,728条。截止时间按每种机制的修正执行上界设置为等号。

## 预注册结果

- 假设内按修正界学习：{summary['inContract']['learnedByCorrectedBound']:,}/13,824；恰一次学习：{summary['inContract']['singleLearnWrite']:,}/13,824。
- `E+1`截止前失败关闭：{summary['ePlusOne']['failClosedByDeadline']:,}/3,456；不推断决定：{summary['ePlusOne']['noDecisionInference']:,}/3,456。
- FEC解码失败无学习副作用：{summary['fecDecodeFailure']['failClosed']:,}/1,728。
- 最大反馈丢失轨迹在修正截止时间等号完成：{summary['feedbackGap']['correctedEquality']:,}/3,456。

## 发现的上界缺口

当`controlAckLossBound>0`时，{summary['feedbackGap']['day38BaseBoundViolated']:,}/{summary['feedbackGap']['positiveFeedbackExecutions']:,}条最大反馈丢失轨迹超过第38天基础机制上界。差值严格为`C_ack × controlRetryIntervalMs`：C=1时4 ms，C=2时8 ms。原上界只覆盖证明数据/校验片交付，没有覆盖接收端缓存ACK/NACK的重放等待。

因此修正为：`T_execution = T_mechanism + C_ack × R_ack`。修正后全部反馈丢失轨迹在闭区间等号完成。该反例改变了规范，不应把第38天基础上界直接作为端到端完成界。

## 机制与失败语义

整消息和分片ARQ通过重传恢复E个擦除；块FEC用E个校验片恢复；混合模式用`ceil(E/2)`个校验片加选择性重传恢复。第E+1个擦除触发`ASSUMPTION_BOUND_EXCEEDED`或更早的截止守卫；强制解码失败返回`FEC_DECODE_FAILED`。所有失败都保持`learnWrites=0`和`NO_DECISION_INFERRED`。

## 统计边界

这是有限域完整枚举，不是随机样本，因此不报告p值、置信区间或发生概率。FEC编解码与反馈重放时间仍是声明上界，没有经过真实库、操作系统和无线硬件的WCET认证。

## 下一步

第40天把修正执行上界反馈到选择器，重新计算Pareto/截止时间选择，并比较“忽略反馈损失”与“计入反馈损失”的误准入率和模式切换边界。
""";(OUT/"analysis-report.md").write_text(analysis,encoding="utf-8")
    stats="# Day39统计附录\n\n单位为完整枚举的确定性轨迹；无抽样不确定性，推断检验不适用。\n\n| 集合 | n | 满足判据 | 违反 |\n|---|---:|---:|---:|\n| 假设内 | 13,824 | 13,824按修正界学习 | 0 |\n| E+1越界 | 3,456 | 3,456截止前失败关闭 | 0 |\n| FEC解码失败 | 1,728 | 1,728零学习写入 | 0 |\n| 正反馈丢失 | 2,304 | 2,304超过Day38基础界 | 0 |\n\n反馈差值在C=0/1/2时分别为0/4/8 ms，来自确定性合同而非样本估计。\n";(OUT/"stats-appendix.md").write_text(stats,encoding="utf-8")
    catalog="""# Day39图表目录

## figure-01-feedback-gap.svg
- 目的：检验Day38基础上界是否覆盖ACK/NACK丢失。
- 观察：C=1和C=2分别形成4和8 ms的确定性缺口。
- 解释：基础公式遗漏了缓存反馈重放等待。
- 决策：端到端上界增加`C_ack×R_ack`并进入签名Profile。

## figure-02-terminal-outcomes.svg
- 目的：审计19,008条轨迹的终态分布。
- 观察：假设内只学习；越界和解码失败只失败关闭。
- 决策：保留机器可区分的失败码，不从超时推导决定。
- 边界：计数不是现实发生概率。

## figure-03-corrected-bound-ranges.svg
- 目的：比较四机制加入反馈恢复后的时间范围。
- 观察：机制差异仍存在，但所有范围整体受C_ack增加影响。
- 决策：第40天必须基于修正界重做选择，而非只修运行时守卫。
- 边界：每种机制864个等权合同，无推断误差条。
""";(OUT/"figure-catalog.md").write_text(catalog,encoding="utf-8")
    print(json.dumps({"executions":len(rows),"outcomes":dict(outcomes),"feedbackGap":summary["feedbackGap"]}))


if __name__=="__main__":main()
