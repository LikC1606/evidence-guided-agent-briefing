#!/usr/bin/env python3
"""Post-hoc output fingerprints and a manuscript table for the component split."""
import hashlib
import json
import math
from pathlib import Path

RESULTS=Path(__file__).resolve().parent/"results"
RAW=RESULTS/"prior_information_factorial_raw"

def close(value,expected):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and math.isclose(value,expected,rel_tol=1e-8,abs_tol=1e-8)

def main():
    manifest=json.loads((RAW/"manifest.json").read_text())
    summary=json.loads((RESULTS/"prior_information_factorial_analysis.json").read_text())
    rows={r["cell_id"]:r for r in map(json.loads,(RAW/"runs.jsonl").read_text().splitlines())}
    diagnostics=[]
    for family in ("weighted_spread","importance_expectation","group_se"):
        for codebook in (0,1):
            cell_id=f"main:{family}:{codebook}:deepseek:mapping_only"
            row=rows[cell_id];task=manifest["tasks"][f"{family}:{codebook}"]
            branch="case" if family=="weighted_spread" else "exact" if family=="importance_expectation" else "clusters"
            observed,expected=[] ,[]
            checks=task["checks"]["hidden"]
            for output,case in zip(row["outcome"]["hidden"],checks):
                data=case["data"]
                if task["rule"][data["protocol"]]!=branch: continue
                observed.append(output)
                if family=="weighted_spread":
                    xs,ws=data["values"],data["weights"]
                    w=math.fsum(ws);mean=math.fsum(x*y for x,y in zip(xs,ws))/w
                    q=math.fsum(y*(x-mean)**2 for x,y in zip(xs,ws))
                    expected.append(q/(1-math.fsum(y*y for y in ws)/(w*w)) if codebook==0 else q/(len(xs)-1))
                elif family=="importance_expectation":
                    q=math.fsum(x*w for x,w in zip(data["values"],data["weights"]))
                    expected.append(q/math.fsum(data["weights"]) if codebook==0 else q)
                elif codebook==0:
                    groups={}
                    for value,label in zip(data["values"],data["groups"]): groups.setdefault(label,[]).append(value)
                    means=[math.fsum(v)/len(v) for v in groups.values()]
                    g=len(means);mean=math.fsum(means)/g
                    expected.append(math.sqrt(math.fsum((x-mean)**2 for x in means)/(g*(g-1))))
            if family=="weighted_spread":
                fingerprint="Q/(1-W2/W^2), missing a W normalization" if codebook==0 else "Q/(N-1), using observation count as the case-weight denominator"
            elif family=="importance_expectation":
                fingerprint="self-normalized weighted mean in the normalized-density-ratio branch" if codebook==0 else "raw weighted sum without division by N in the normalized-density-ratio branch"
            elif codebook==0:
                fingerprint="standard error of the unweighted group-mean average instead of the observation mean"
            else:
                fingerprint="runtime TypeError: len() called on an integer group size"
            numerical_matches=sum(close(x.get("observed"),y) for x,y in zip(observed,expected))
            error_matches=sum("object of type 'int' has no len()" in (x.get("error") or "") for x in observed)
            assert len(observed)==4 and (error_matches==4 if family=="group_se" and codebook==1 else numerical_matches==4),cell_id
            diagnostics.append(dict(cell_id=cell_id,family=family,codebook=codebook,fingerprint=fingerprint,affected_branch_cases=4,numerical_matches=numerical_matches,error_matches=error_matches,correct_hidden_cases=sum(x["correct"] for x in row["outcome"]["hidden"]),both_hidden_pass=rows[f"main:{family}:{codebook}:deepseek:both"]["outcome"]["hidden_pass"],evidence="numeric output fingerprint with stored source inspection; not isolated textual causation"))
    assert all(x["both_hidden_pass"] for x in diagnostics)
    result=dict(analysis="post_hoc_output_fingerprints",input_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (RAW/"manifest.json",RAW/"runs.jsonl",RESULTS/"prior_information_factorial_analysis.json")},cases=diagnostics)
    (RESULTS/"prior_information_factorial_cases.json").write_text(json.dumps(result,indent=2)+"\n")
    lines=["# Operational interpretation cases","","Post-hoc diagnostics of six DeepSeek mapping-only failures. Formula-containing both candidates passed the corresponding cells, but were independent generations. Matching an error formula is evidence about emitted code and outputs, not a causal mediation result.","","| Cell | Output fingerprint | Branch cases matching fingerprint | Correct hidden cases |","|---|---|---:|---:|"]
    lines += [f"| {x['cell_id']} | {x['fingerprint']} | {x['numerical_matches']+x['error_matches']}/4 | {x['correct_hidden_cases']}/8 |" for x in diagnostics]
    lines += ["","The mapping-only names are not full numerical contracts: fixed case weights do not state a denominator, normalized density ratios can be confused with normalized sample weights, and cluster independence does not specify every aggregation/correction detail. Formula definitions resolve these details together with adding calculation instructions. Their observed value cannot be attributed exclusively to novel method knowledge.","","GLM mapping-only failures were both group_se empty length terminations. Both passed those two cells, so its incremental formula contrast is output availability under the frozen budget, with no incorrect emitted calculation to diagnose.","","Formula-only DeepSeek had 7/12 correct mappings and 11/12 target-compatible candidates, including two independently generated correct group_se candidates under identical prompts but opposite scoring conventions. This does not contradict the 1/2 bound on average expected success under an identical generation distribution; finite draws can exceed it. Paired empirical success alone cannot establish acquisition of unavailable mapping information."]
    (RESULTS/"prior_information_factorial_cases.md").write_text("\n".join(lines)+"\n")
    table=[r"\begin{table}[t]",r"\centering",r"\caption{Convention mapping and formula definitions. Each cell reports candidates correct on all eight hidden inputs out of 12, with the number of length-terminated responses in parentheses. Six reused authored families and two counterbalanced codebooks; one generation per condition.}",r"\label{tab:prior-information-split}",r"\begin{tabular}{lrrrr}",r"\hline",r"Model & Neither & Mapping only & Formulas only & Both \\",r"\hline"]
    for model,label in (("deepseek","DeepSeek"),("glm-flash","GLM-Flash")):
        groups={x["material"]:x for x in summary["arms"] if x["model"]==model}
        values=[f"{groups[arm]['correct_mapping']}/12 ({groups[arm]['length_terminated']})" for arm in ("none","mapping_only","formulas_only","both")]
        table.append(label+" & "+" & ".join(values)+r" \\")
    table += [r"\hline",r"\end{tabular}",r"\end{table}"]
    (RESULTS/"prior_information_factorial_table.tex").write_text("\n".join(table)+"\n")
    print(json.dumps({"post_hoc_cases":len(diagnostics),"all_predicted_fingerprints":"matched","both_cells_pass":sum(x["both_hidden_pass"] for x in diagnostics),"latex_table":"prior_information_factorial_table.tex"}))

if __name__=="__main__": main()
