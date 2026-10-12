from __future__ import annotations

import csv
import itertools
import json
import sys
from pathlib import Path


HERE=Path(__file__).resolve().parent;ROOT=HERE.parent.parent
sys.path.insert(0,str(ROOT/"reference"))
from feedback_aware_selector import compare_legacy_and_corrected  # noqa: E402


DOMAIN={"proofWireBytes":[829,1669,3511],"fragmentPayloadBytes":[256,512,1024],"maxProofBlockErasures":[0,1,2],"retryIntervalMs":[16,32],"successfulBaseRoundTripMs":[2,5],"clockErrorMs":[0,1],"linkRateBytesPerMs":[128,256],"deadlineMs":[50,100,200],"controlAckLossBound":[0,1,2],"controlRetryIntervalMs":[4,8]}


def make_request(values):return {"protocol":"6G-RDINP","version":"0.4-draft","messageType":"FEEDBACK_AWARE_TRANSPORT_SELECTION",**values,"fecEncodeMsPerParity":1,"fecDecodeMsPerErasure":2}


def main():
 fields=list(DOMAIN);audits=[];candidates=[];representative=None
 for index,combo in enumerate(itertools.product(*(DOMAIN[f] for f in fields)),1):
  values=dict(zip(fields,combo));profile_id=f"D40-P{index:05d}";request=make_request(values);comparison=compare_legacy_and_corrected(request);result=comparison.pop("correctedResult")
  audit={"profileId":profile_id,**values,**comparison};audits.append(audit)
  for alt in result["alternatives"]:candidates.append({"profileId":profile_id,**values,**alt,"selected":alt["mode"]==result["selectedMode"]})
  if representative is None and comparison["classification"]=="MODE_SWITCH":representative={"request":request,"result":result,"comparison":audit}
 data=HERE/"data";data.mkdir(parents=True,exist_ok=True)
 with (data/"legacy-corrected-audit.csv").open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=audits[0].keys());w.writeheader();w.writerows(audits)
 with (data/"corrected-candidate-grid.csv").open("w",encoding="utf-8",newline="") as h:w=csv.DictWriter(h,fieldnames=candidates[0].keys());w.writeheader();w.writerows(candidates)
 (data/"representative-request.json").write_text(json.dumps(representative["request"],indent=2)+"\n",encoding="utf-8");(data/"representative-result.json").write_text(json.dumps(representative["result"],indent=2)+"\n",encoding="utf-8");(data/"representative-comparison.json").write_text(json.dumps(representative["comparison"],indent=2)+"\n",encoding="utf-8")
 definition={"study":"RDINP Day40 feedback-aware reselection audit","generatedOn":"2026-09-11","domain":DOMAIN,"profiles":7776,"candidateEvaluations":31104,"legacyBound":"T_mechanism","correctedBound":"T_mechanism+C_ack*R_ack","classifications":["SAME_SAFE","MODE_SWITCH","HARD_MISADMISSION","OLD_REJECTED"]}
 (data/"grid-definition.json").write_text(json.dumps(definition,indent=2)+"\n",encoding="utf-8")
 print(json.dumps({"profiles":len(audits),"candidates":len(candidates)}))
 if len(audits)!=7776 or len(candidates)!=31104:raise SystemExit(1)


if __name__=="__main__":main()
