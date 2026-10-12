from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "analysis-output"
FIG = OUT / "figures"
METHODS = ("JWS-ES256", "JWS-Ed25519", "COSE-ES256", "COSE-Ed25519")
CLASSES = ("PROFILE_UPDATE", "OFFER", "OFFER_EVIDENCE_16K")
COLORS = {"JWS-ES256":"#0072B2", "JWS-Ed25519":"#56B4E9", "COSE-ES256":"#D55E00", "COSE-Ed25519":"#E69F00"}
METRICS = (
    "payloadBytes", "artifactBytes", "embeddedValueBytes", "signedWireBytes",
    "wireExpansionBytes", "wireExpansionRatio", "canonicalizeMs", "signerPathMs",
    "verifierPathMs", "twoEndpointProcessingMs", "deadlineBudgetPercent",
)

def read_rows():
    with (DATA / "security-benchmark-raw.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["sample"] = int(row["sample"])
        for metric in METRICS:
            row[metric] = float(row[metric])
        row["verified"] = int(row["verified"])
    return rows

def percentile(values, q):
    ordered = sorted(values)
    index = min(len(ordered)-1, max(0, math.ceil(q*len(ordered))-1))
    return ordered[index]

def describe(values):
    n = len(values); mean = statistics.fmean(values)
    sd = statistics.stdev(values) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    ordered = sorted(values)
    return {"n":n, "mean":mean, "sd":sd, "ci95Low":mean-half, "ci95High":mean+half,
            "median":statistics.median(ordered), "iqr":percentile(ordered,.75)-percentile(ordered,.25),
            "p95":percentile(ordered,.95), "p99":percentile(ordered,.99), "max":max(ordered)}

def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields=[]
    for row in rows:
        for key in row:
            if key not in fields: fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer=csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)

def summarize(rows):
    groups=defaultdict(list)
    for row in rows: groups[(row["messageClass"],row["method"])].append(row)
    output=[]
    for message_class in CLASSES:
        for method in METHODS:
            group=groups[(message_class,method)]
            item={"messageClass":message_class,"method":method,"n":len(group),"verificationFailures":sum(1-r["verified"] for r in group)}
            for metric in METRICS:
                stats=describe([r[metric] for r in group])
                for name,value in stats.items(): item[f"{metric}_{name}"]=value
            output.append(item)
    return output

def exact_sign_p(pos,neg):
    n=pos+neg
    if n==0: return 1.0
    smaller=min(pos,neg)
    return min(1.0,2*sum(math.comb(n,i) for i in range(smaller+1))/(2**n))

def bootstrap(values, seed, draws=2000):
    rng=random.Random(seed); n=len(values)
    estimates=sorted(statistics.fmean(values[rng.randrange(n)] for _ in range(n)) for _ in range(draws))
    return estimates[int(.025*draws)],estimates[int(.975*draws)-1]

def contrasts(rows):
    focal=[r for r in rows if r["messageClass"]=="OFFER"]
    keyed={(r["method"],r["sample"]):r for r in focal}
    specs=[
        ("COSE-ES256","JWS-ES256","artifactBytes"),
        ("COSE-Ed25519","JWS-Ed25519","artifactBytes"),
        ("COSE-ES256","JWS-ES256","signedWireBytes"),
        ("COSE-Ed25519","JWS-Ed25519","signedWireBytes"),
        ("JWS-Ed25519","JWS-ES256","signerPathMs"),
        ("JWS-Ed25519","JWS-ES256","verifierPathMs"),
        ("COSE-ES256","JWS-ES256","twoEndpointProcessingMs"),
        ("COSE-Ed25519","JWS-Ed25519","twoEndpointProcessingMs"),
    ]
    output=[]
    for index,(challenger,baseline,metric) in enumerate(specs):
        pairs=[(keyed[(challenger,s)][metric],keyed[(baseline,s)][metric]) for s in range(1,301)]
        diffs=[a-b for a,b in pairs]; low,high=bootstrap(diffs,81000+index)
        pos=sum(d>0 for d in diffs); neg=sum(d<0 for d in diffs)
        output.append({"comparison":f"{challenger} vs {baseline}","metric":metric,"nPairs":len(pairs),
                       "challengerMean":statistics.fmean(a for a,_ in pairs),"baselineMean":statistics.fmean(b for _,b in pairs),
                       "pairedMeanDifference":statistics.fmean(diffs),"effectCI95Low":low,"effectCI95High":high,
                       "positiveDifferences":pos,"negativeDifferences":neg,"rawP":exact_sign_p(pos,neg),"test":"exact paired sign"})
    order=sorted(range(len(output)),key=lambda i:output[i]["rawP"]); running=0.0
    for rank,index in enumerate(order):
        adjusted=min(1.0,output[index]["rawP"]*(len(output)-rank)); running=max(running,adjusted); output[index]["holmAdjustedP"]=running
    return output

def svg_start(width=940,height=540):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="white"/>','<g font-family="Arial, Microsoft YaHei, sans-serif" font-size="13" fill="#222">']

def grouped_bars(path, summary, metric, ylabel, use_p99=False):
    width,height=940,540; left,right,top,bottom=90,30,45,100; pw=width-left-right; ph=height-top-bottom
    suffix="p99" if use_p99 else "mean"; low_suffix="ci95Low"; high_suffix="ci95High"
    values=[r[f"{metric}_{suffix}"] for r in summary]
    maximum=max(values)*1.18 if max(values)>0 else 1
    e=svg_start(width,height)
    for tick in range(6):
        val=maximum*tick/5; y=top+ph*(1-val/maximum)
        e += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end">{val:.4g}</text>']
    group_w=pw/len(CLASSES); bar_w=group_w/(len(METHODS)+1)
    for ci,cls in enumerate(CLASSES):
        for mi,method in enumerate(METHODS):
            row=next(r for r in summary if r["messageClass"]==cls and r["method"]==method)
            val=row[f"{metric}_{suffix}"]; x=left+ci*group_w+(mi+.5)*bar_w; y=top+ph*(1-val/maximum)
            e.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w*.82:.1f}" height="{top+ph-y:.1f}" fill="{COLORS[method]}"/>')
            if not use_p99:
                lo=row[f"{metric}_{low_suffix}"]; hi=row[f"{metric}_{high_suffix}"]; yc=top+ph*(1-hi/maximum); yd=top+ph*(1-lo/maximum); xm=x+bar_w*.41
                e += [f'<line x1="{xm:.1f}" y1="{yc:.1f}" x2="{xm:.1f}" y2="{yd:.1f}" stroke="#111"/>',f'<line x1="{xm-4:.1f}" y1="{yc:.1f}" x2="{xm+4:.1f}" y2="{yc:.1f}" stroke="#111"/>']
        label=cls.replace('_EVIDENCE_16K','+16K'); e.append(f'<text x="{left+(ci+.5)*group_w:.1f}" y="{top+ph+25}" text-anchor="middle">{label}</text>')
    e += [f'<text x="20" y="{top+ph/2}" transform="rotate(-90 20 {top+ph/2})" text-anchor="middle">{ylabel}</text>']
    for mi,method in enumerate(METHODS):
        x=left+mi*195; y=height-40; e += [f'<rect x="{x}" y="{y-11}" width="18" height="12" fill="{COLORS[method]}"/>',f'<text x="{x+24}" y="{y}">{method}</text>']
    e += ['</g></svg>']; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('\n'.join(e),encoding='utf-8')

def line_expansion(path, summary):
    width,height=940,540; left,right,top,bottom=90,30,45,95; pw=width-left-right; ph=height-top-bottom
    maximum=max(r["wireExpansionRatio_mean"] for r in summary)*1.1
    e=svg_start(width,height)
    for tick in range(6):
        val=1+(maximum-1)*tick/5; y=top+ph*(1-(val-1)/(maximum-1))
        e += [f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#ddd"/>',f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end">{val:.2f}×</text>']
    for mi,method in enumerate(METHODS):
        points=[]
        for ci,cls in enumerate(CLASSES):
            row=next(r for r in summary if r["messageClass"]==cls and r["method"]==method); x=left+pw*ci/(len(CLASSES)-1); val=row["wireExpansionRatio_mean"]; y=top+ph*(1-(val-1)/(maximum-1)); points.append((x,y))
        e.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x,y in points)}" fill="none" stroke="{COLORS[method]}" stroke-width="2.5" stroke-dasharray="{["","8 4","2 4","10 4 2 4"][mi]}"/>')
        for x,y in points:e.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{COLORS[method]}"/>')
    for ci,cls in enumerate(CLASSES): e.append(f'<text x="{left+pw*ci/(len(CLASSES)-1):.1f}" y="{top+ph+25}" text-anchor="middle">{cls.replace("_EVIDENCE_16K","+16K")}</text>')
    e.append(f'<text x="20" y="{top+ph/2}" transform="rotate(-90 20 {top+ph/2})" text-anchor="middle">Signed JSON / unsigned JCS bytes</text>')
    for mi,method in enumerate(METHODS):
        x=left+mi*195; y=height-35; e += [f'<line x1="{x}" y1="{y-5}" x2="{x+20}" y2="{y-5}" stroke="{COLORS[method]}" stroke-width="3"/>',f'<text x="{x+25}" y="{y}">{method}</text>']
    e += ['</g></svg>']; path.write_text('\n'.join(e),encoding='utf-8')

def fmt_p(p): return "<1e-12" if p < 1e-12 else f"{p:.4g}"

def main():
    rows=read_rows(); assert len(rows)==3600 and sum(r["verified"] for r in rows)==3600
    summary=summarize(rows); paired=contrasts(rows)
    write_csv(DATA/"security-benchmark-summary.csv",summary); write_csv(DATA/"paired-contrasts.csv",paired)
    FIG.mkdir(parents=True,exist_ok=True)
    grouped_bars(FIG/"figure-01-signer-path.svg",summary,"signerPathMs","Signer path mean (ms)")
    grouped_bars(FIG/"figure-02-signature-artifact-bytes.svg",summary,"artifactBytes","Detached artifact bytes")
    line_expansion(FIG/"figure-03-wire-expansion.svg",summary)
    grouped_bars(FIG/"figure-04-deadline-budget-p99.svg",summary,"deadlineBudgetPercent","Two-endpoint processing / 320 ms (%)",True)
    focal={r["method"]:r for r in summary if r["messageClass"]=="OFFER"}
    report=["# Day 25 strict analysis report","","## Locked questions","","1. What measured processing and wire cost does real JCS plus detached JWS/COSE add?","2. Which serialization/algorithm combinations should V0.4 retain?","3. Can empirical host timing be used as a deterministic protocol bound?","","## Evidence inventory","",f"- 4 security profiles × 3 message classes × 300 samples = {len(rows):,} benchmark rows.","- Each timing sample is the mean of 20 inner operations after 400 warm-up sign/verify pairs per profile.","- All 3,600 measured verifications succeeded; tamper, scope, nonce and algorithm-confusion negatives are covered separately.","- PROFILE_UPDATE and OFFER are schema-valid V0.4 vectors; OFFER_EVIDENCE_16K is a benchmark-only size stress vector.","- Measurements describe this Windows/Node/OpenSSL host; they are not WCET certificates.","","## OFFER focal summary","","| Profile | JCS payload bytes | Detached artifact bytes | Signed JSON bytes | Sign path mean / P99 | Verify path mean / P99 | Two-endpoint mean / P99 | 320 ms budget mean / P99 |","|---|---:|---:|---:|---:|---:|---:|---:|"]
    for method in METHODS:
        r=focal[method]; report.append(f"| {method} | {r['payloadBytes_mean']:.0f} | {r['artifactBytes_mean']:.0f} | {r['signedWireBytes_mean']:.0f} | {r['signerPathMs_mean']:.4f} / {r['signerPathMs_p99']:.4f} ms | {r['verifierPathMs_mean']:.4f} / {r['verifierPathMs_p99']:.4f} ms | {r['twoEndpointProcessingMs_mean']:.4f} / {r['twoEndpointProcessingMs_p99']:.4f} ms | {r['deadlineBudgetPercent_mean']:.4f}% / {r['deadlineBudgetPercent_p99']:.4f}% |")
    report += ["","## Findings","","Detached COSE_Sign1 is materially smaller than detached JWS because its protected header and structure use deterministic CBOR. When embedded back into the existing JSON signature field, base64url reduces but does not remove that advantage.","","The 16 KiB stress vector makes canonicalization a larger share of the path, while the cryptographic artifact stays nearly constant except for protected-metadata length. Therefore Profile processing bounds must be conditioned on a declared maximum canonical message size, not only on the selected signature algorithm.","","Observed P99 and maxima are empirical diagnostics. They cannot replace deterministic sender/receiver WCET contracts; V0.4 must add certified pre-send and receive-processing bounds or reject deterministic admission when such evidence is absent.","","## Decision","","Retain ES256 as the mandatory interoperability profile. Add fully specified Ed25519 as an optional profile and deprecate new use of the polymorphic `EdDSA` identifier. Permit detached COSE_Sign1 for constrained wireless bindings, while detached JWS remains the JSON/HTTP compatibility binding. Bind format, algorithm, key ID, scope, nonce and canonicalization inside the protected signature structure.","","## Limitations","","- Single host, process and crypto provider; no ARM/UE/edge hardware or HSM.","- Timing distributions include operating-system scheduling noise and are not worst-case execution-time proofs.","- The 16 KiB vector is intentionally outside the current OFFER Schema and tests size sensitivity only.","- Key generation, certificate-path validation, remote key lookup, revocation checking and network transport are excluded.","- ES256 randomness can vary internally; signature length remains fixed at 64 raw bytes."]
    OUT.mkdir(parents=True,exist_ok=True); (OUT/"analysis-report.md").write_text('\n'.join(report)+'\n',encoding='utf-8')
    appendix=["# Day 25 statistical appendix","","- Unit: one temporally paired benchmark sample; all methods share the same logical message.","- Timer distributions are right-skewed and contain scheduler outliers, so predeclared paired contrasts use the exact paired sign test.","- Effect sizes are paired mean differences with 2,000-resample paired-bootstrap 95% intervals.","- Holm correction covers all 8 OFFER focal comparisons.","- Descriptive tables report n, mean, sample SD, normal-approximation mean CI, median, IQR, P95, P99 and maximum.","- Byte metrics are deterministic for a fixed message/profile, so inferential p-values are mathematically degenerate; their effect sizes, not significance, carry the engineering meaning.","","| Comparison | Metric | n | Difference [95% CI] | raw p | Holm p |","|---|---|---:|---:|---:|---:|"]
    for r in paired: appendix.append(f"| {r['comparison']} | {r['metric']} | {r['nPairs']} | {r['pairedMeanDifference']:+.6f} [{r['effectCI95Low']:+.6f}, {r['effectCI95High']:+.6f}] | {fmt_p(r['rawP'])} | {fmt_p(r['holmAdjustedP'])} |")
    (OUT/"stats-appendix.md").write_text('\n'.join(appendix)+'\n',encoding='utf-8')
    catalog=["# Day 25 figure catalog","","## figure-01-signer-path.svg","- Purpose: compare end-to-end signer processing including JCS, protected structure construction and cryptographic signing.","- Error bars: 95% normal-approximation CI of the mean over 300 samples.","- Notice: algorithm and format costs must be interpreted per message size.","- Decision: select interoperable profiles without treating host means as deterministic bounds.","","## figure-02-signature-artifact-bytes.svg","- Purpose: compare detached wire artifacts before insertion into the JSON envelope.","- Error bars collapse because size is fixed for a profile and message class.","- Notice: COSE protected structures avoid verbose base64url JSON headers.","- Decision: retain COSE for constrained bindings.","","## figure-03-wire-expansion.svg","- Purpose: show total signed-JSON expansion relative to unsigned JCS bytes.","- Notice: fixed signature overhead is proportionally largest for smaller messages.","- Decision: negotiate format in the binding/profile, never infer it from value syntax.","","## figure-04-deadline-budget-p99.svg","- Purpose: show empirical P99 two-endpoint processing as a fraction of the 320 ms study deadline.","- Notice: low observed fractions establish feasibility only.","- Decision: add a certified maximum crypto-processing component to deterministic Profiles."]
    (OUT/"figure-catalog.md").write_text('\n'.join(catalog)+'\n',encoding='utf-8')
    host=json.loads((DATA/"benchmark-host.json").read_text(encoding='utf-8'))
    manifest={"rows":len(rows),"conditions":12,"samplesPerCondition":300,"innerIterationsPerSample":20,"verificationFailures":0,"securityAssertions":29,"vectors":4,"figures":4,"node":host["node"],"openssl":host["openssl"]}
    (HERE/"security-study-manifest.json").write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest))

if __name__=="__main__": main()
