#!/usr/bin/env python3
"""M8 16-slot artifact manifest (mirrors the M7 manifest approach)."""
from __future__ import annotations
import argparse, hashlib, json, os
from pathlib import Path
TASKS=("sonar","saheart","breast_cancer","bupa","colic","glass2","ionosphere","vote"); ARMS=("NATIVE","DIRECT_CONTENT","EGAB_STATIC","EGAB_SELECTIVE_UPDATE")
def sha(path):
    try: return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError: return None
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("run_root"); ap.add_argument("--out",default="m8_artifact_manifest.json")
    a=ap.parse_args(); r=Path(a.run_root); slots=[]
    for t in TASKS:
        for rep in (0,1):
            for arm in ARMS:
                ws=r/t/f"rep{rep}"/f"{arm}_ws"
                nf=ws/"normalized"/"outcome_result.json"; af=ws/"normalized"/"post_run_audit.json"
                o=a2=None
                if nf.is_file():
                    try:o=json.loads(nf.read_text())
                    except:pass
                if af.is_file():
                    try:a2=json.loads(af.read_text())
                    except:pass
                problems=[]
                if o is None: problems.append("no outcome")
                elif not o.get("valid"): problems.append("valid!=true")
                elif o.get("evaluation_count")!=3: problems.append(f"ec={o.get('evaluation_count')}!=3")
                if o is not None and o.get("task")!=f"pmlbmini/{t}/outer_fold_0":
                    problems.append(f"task!=declared ({o.get('task')})")
                if a2 is None: problems.append("no audit")
                elif a2.get("status")!="ok": problems.append("audit!=ok")
                st="valid" if not problems else "invalid"
                slots.append({"task":t,"rep":rep,"arm":arm,"status":st,
                              "problems":problems,
                              "backing":{ "outcome":sha(nf) if nf.is_file() else None,
                                          "audit":sha(af) if af.is_file() else None }})
    valid=sum(1 for s in slots if s["status"]=="valid")
    payload={"manifest_version":"egab.m8.artifact_manifest.v1","slots_total":len(slots),"valid":valid,
             "manifest_ok":valid==len(slots),
             "problems":[f"{s['task']}/rep{s['rep']}/{s['arm']}: "+"; ".join(s['problems']) for s in slots if s["problems"]],
             "slots":slots}
    out=r/a.out
    tmp=out.with_suffix(".json.tmp"); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)); os.replace(tmp,out)
    print(f"WROTE {out} valid={valid}/{len(slots)} manifest_ok={payload['manifest_ok']}")
    for p in payload["problems"]: print("  -",p)
    return 0 if payload["manifest_ok"] else 1
if __name__=="__main__": raise SystemExit(main())
