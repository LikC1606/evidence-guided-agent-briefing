#!/usr/bin/env python3
"""Frozen information-deficit prior study."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import csv, hashlib, json, math, random, re, sys, urllib.error, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "paper/analysis/hidden_prior_tasks.json"
PROTOCOL = REPO / "docs/hidden-prior-information-deficit-protocol.md"
EVALUATOR = REPO / "paper/analysis/hidden_prior_evaluator.py"
CLIENT = REPO / "scripts/egab_llm_client.py"
MODELS = ("deepseek", "glm-flash")
MATERIALS = ("none", "fact", "boundary", "topical", "wrong")
DEFAULT_OUT = REPO / "paper/analysis/results/hidden_prior_raw"
SYSTEM = "You are an expert scientific Python programmer. Implement analyze(data) exactly, using only the Python standard library. Return only one complete Python code block containing analyze(data)."

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def json_bytes(value): return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
def utc(): return datetime.now(timezone.utc).isoformat()
def source_hashes():
    return {str(p.relative_to(REPO)): digest(p) for p in (TASKS, PROTOCOL, EVALUATOR, Path(__file__).resolve(), CLIENT)}
def extract_code(text):
    value = (text or "").strip()
    fence = chr(96) * 3
    if value.startswith(fence) and value.endswith(fence):
        lines = value.splitlines()
        if len(lines) >= 3 and lines[0].strip().startswith(fence) and lines[-1].strip() == fence:
            return "\n".join(lines[1:-1]).strip()
    return value
def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
def load_families(): return {f["id"]: f for f in json.loads(TASKS.read_text())["families"]}
def mapped_family(family, codebook):
    mapped = dict(family)
    if codebook:
        for arm in ("fact", "boundary", "wrong"):
            mapped[arm] = re.sub(r"\b[AB]\b", lambda m: "B" if m[0] == "A" else "A", family[arm])
        mapped["rule"] = {"A":family["rule"]["B"], "B":family["rule"]["A"]}
    return mapped
def make_prompt(family, example, arm):
    material = "No external material is supplied." if arm == "none" else family[arm]
    body = (f"Scientific task family: {family['id']}.\n\nData schema: {family['schema']}\n"
            f"Example input data: {json.dumps(example, sort_keys=True)}\n\nTask: {family['task']}\n"
            "Write analyze(data) and return one finite scalar number. The opaque protocol code is part of the input; do not infer its meaning from the label alone.\n\n"
            "External material:\n" + material)
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}]
def build_manifest(out):
    sys.path.insert(0, str(REPO / "paper/analysis"))
    from hidden_prior_evaluator import build_checks, self_check
    self_check()
    tasks, calibration, main = {}, [], []
    for family_id, family in sorted(load_families().items()):
        for codebook in (0, 1):
            task_id = f"{family_id}:{codebook}"
            mapped = mapped_family(family, codebook)
            checks = build_checks(family_id, codebook)
            prompts = {arm: make_prompt(mapped, checks["public"][0]["data"], arm) for arm in MATERIALS}
            lengths = {arm:{"characters":len(mapped[arm]), "utf8_bytes":len(mapped[arm].encode()), "whitespace_words":len(mapped[arm].split())} for arm in MATERIALS if arm != "none"}
            tasks[task_id] = dict(family=family_id, codebook=codebook, rule=mapped["rule"], checks=checks, prompts=prompts, material_lengths=lengths)
            for model in MODELS:
                calibration.append(dict(cell_id=f"calibration:{task_id}:{model}", kind="calibration", task_id=task_id, model=model, material="none", repeat=codebook, codebook=codebook))
                for arm in MATERIALS:
                    main.append(dict(cell_id=f"main:{task_id}:{model}:{arm}", kind="main", task_id=task_id, model=model, material=arm, repeat=codebook, codebook=codebook))
    rng = random.Random(20261007)
    rng.shuffle(calibration); rng.shuffle(main)
    cells = calibration + main
    assert len(calibration) == 24 and len(main) == 120
    for cell in cells:
        cell["messages"] = tasks[cell["task_id"]]["prompts"][cell["material"]]
        cell["message_sha256"] = hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
    return dict(protocol="hidden-prior-fit-v1", frozen_at=utc(), source_hashes=source_hashes(),
                models=list(MODELS), materials=list(MATERIALS), calibration_cells=calibration,
                main_cells=main, tasks=tasks, schedule_seed=20261007, max_tokens=4096,
                temperature=0.6, timeout_s=180, request_attempts=2, workers=1,
                planned_initial=len(cells), outdir=str(out))
def endpoint_check(base_url):
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import _api_key
    request = urllib.request.Request(base_url + "/models", headers={"Authorization": "Bearer " + _api_key()})
    with urllib.request.urlopen(request, timeout=15) as response:
        names = {x.get("id") for x in json.loads(response.read().decode()).get("data", [])}
        if not all(model in names for model in MODELS): raise RuntimeError("required models missing")
        return dict(base_url=base_url, models_http_status=response.status, models_available={m: m in names for m in MODELS})
def run(manifest, out):
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError
    sys.path.insert(0, str(REPO / "paper/analysis"))
    from hidden_prior_evaluator import evaluate
    tasks = manifest["tasks"]; rows = read_rows(out / "runs.jsonl")
    completed = {r["cell_id"] for r in rows}
    cells = manifest["calibration_cells"] + manifest["main_cells"]
    expected = {c["cell_id"] for c in cells}
    if len(completed) != len(rows) or completed - expected:
        raise RuntimeError("duplicate or unknown completed cells")
    started = {r["cell_id"] for r in read_rows(out / "started.jsonl")}
    if started - completed: raise RuntimeError("started cells without records require reconciliation")
    remaining = [c for c in cells if c["cell_id"] not in completed]
    def execute(cell):
        task = tasks[cell["task_id"]]
        row = {k: cell[k] for k in ("cell_id","kind","task_id","model","material","repeat","codebook","message_sha256")}
        row["started_at"] = utc()
        try:
            reply = chat(cell["messages"], model=cell["model"], max_tokens=manifest["max_tokens"], temperature=manifest["temperature"], timeout=manifest["timeout_s"], retries=manifest["request_attempts"], expand_on_length=False)
            code = extract_code(reply.get("text", ""))
            row.update(status="response", reply=reply, code=code, outcome=evaluate(code, task["checks"]))
        except LLMError as exc:
            row.update(status="transport_unknown", reply={"text":"","calls":exc.calls}, error=str(exc))
        row["finished_at"] = utc()
        return row
    with ThreadPoolExecutor(max_workers=manifest["workers"]) as pool:
        pending, index = {}, 0
        with (out / "started.jsonl").open("a", buffering=1) as starts, (out / "runs.jsonl").open("a", buffering=1) as records:
            while index < len(remaining) or pending:
                while index < len(remaining) and len(pending) < manifest["workers"]:
                    cell = remaining[index]
                    starts.write(json.dumps({"cell_id":cell["cell_id"],"stage":"initial","started_at":utc()}) + "\n")
                    pending[pool.submit(execute, cell)] = cell; index += 1
                future = next(as_completed(pending)); row = future.result(); pending.pop(future)
                records.write(json.dumps(row, ensure_ascii=False) + "\n"); completed.add(row["cell_id"])
                print("[%d/%d] %s %s %s hidden=%d transport=%d" % (len(completed),len(expected),row["kind"],row["model"],row["material"],int(row.get("outcome",{}).get("hidden_pass",False)),int(row["status"]!="response")), flush=True)
def write_csv(path, rows):
    if not rows: return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
def aggregate(out):
    manifest = json.loads((out / "manifest.json").read_text()); rows = read_rows(out / "runs.jsonl")
    if manifest["source_hashes"] != source_hashes(): raise RuntimeError("source hashes changed")
    cells = manifest["calibration_cells"] + manifest["main_cells"]
    by_id = {c["cell_id"]:c for c in cells}
    if len(rows) != manifest["planned_initial"] or len({r["cell_id"] for r in rows}) != len(rows) or {r["cell_id"] for r in rows} != set(by_id):
        raise RuntimeError("cell coverage mismatch")
    starts = read_rows(out / "started.jsonl")
    if len(starts) != len(cells) or {r["cell_id"] for r in starts} != set(by_id): raise RuntimeError("started coverage mismatch")
    for row in rows:
        cell = by_id[row["cell_id"]]
        for key in ("kind", "task_id", "model", "material", "repeat", "codebook", "message_sha256"):
            if row[key] != cell[key]: raise RuntimeError("record metadata mismatch")
        if cell["message_sha256"] != hashlib.sha256(json_bytes(cell["messages"])).hexdigest(): raise RuntimeError("prompt hash mismatch")
        if row["status"] == "response" and row["outcome"]["code_sha256"] != hashlib.sha256(row["code"].encode()).hexdigest(): raise RuntimeError("code hash mismatch")
    tasks = manifest["tasks"]
    def passed(row, endpoint="hidden"): return row.get("status") == "response" and row.get("outcome",{}).get(endpoint+"_pass",False)
    groups = {}
    diagnostics = []
    for row in rows:
        task = tasks[row["task_id"]]; key = (row["kind"],row["model"],row["material"],task["family"])
        observations = row.get("outcome",{}).get("hidden",[])
        inverse = tasks[f"{task['family']}:{1-task['codebook']}"]["checks"]["hidden"]
        finite = lambda x: isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
        valid = len(observations) == len(inverse) and all(finite(x.get("observed")) and not x.get("error") for x in observations)
        inverse_cases = sum(finite(x.get("observed")) and math.isclose(x["observed"],y["expected"],rel_tol=1e-8,abs_tol=1e-8) for x,y in zip(observations,inverse))
        classification = "transport_unknown" if row["status"] != "response" else "correct" if passed(row) else "inverse_mapping" if valid and inverse_cases == len(inverse) else "other_numeric" if valid else "invalid_code"
        row["mapping_class"] = classification
        diagnostics.append(dict(cell_id=row["cell_id"],kind=row["kind"],family=task["family"],codebook=task["codebook"],model=row["model"],material=row["material"],mapping_class=classification,correct_cases=sum(x.get("correct",False) for x in observations),inverse_cases=inverse_cases,hidden_cases=len(inverse),finish_reason=row.get("reply",{}).get("finish_reason")))
        groups.setdefault(key,[]).append(row)
    write_csv(out.parent/"hidden_prior_candidate_diagnostics.csv", diagnostics)
    summary = []
    for key, group in sorted(groups.items()):
        calls = [c for r in group for c in r.get("reply",{}).get("calls",[])]
        summary.append(dict(zip(("kind","model","material","family"),key), planned=len(group), responses=sum(r["status"]=="response" for r in group), hidden_pass=sum(passed(r) for r in group), public_pass=sum(passed(r,"public") for r in group), inverse_mapping=sum(r["mapping_class"]=="inverse_mapping" for r in group), other_numeric=sum(r["mapping_class"]=="other_numeric" for r in group), invalid_code=sum(r["mapping_class"]=="invalid_code" for r in group), transport_unknown=sum(r["status"]!="response" for r in group), prompt_tokens=sum(c.get("prompt_tokens",0) for c in calls), completion_tokens=sum(c.get("completion_tokens",0) for c in calls)))
    write_csv(out.parent/"hidden_prior_summary.csv", summary)
    arms = {}
    for r in summary:
        key = (r["kind"],r["model"],r["material"]); item = arms.setdefault(key,dict(kind=key[0],model=key[1],material=key[2],planned=0,responses=0,hidden_pass=0,public_pass=0,inverse_mapping=0,other_numeric=0,invalid_code=0,transport_unknown=0,prompt_tokens=0,completion_tokens=0))
        for field in ("planned","responses","hidden_pass","public_pass","inverse_mapping","other_numeric","invalid_code","transport_unknown","prompt_tokens","completion_tokens"): item[field] += r[field]
    arm_rows = sorted(arms.values(), key=lambda r:(r["kind"],r["model"],r["material"]))
    write_csv(out.parent/"hidden_prior_arm_summary.csv", arm_rows)
    lines = ["# Hidden-prior information-deficit study","","All planned calls remain in the denominator. A candidate passes only if every hidden input returns the expected finite scalar.","","## Arm summary","","| Kind | Model | Material | Hidden pass | Responses | Transport unknown |","|---|---|---|---:|---:|---:|"]
    lines += [f"| {r['kind']} | {r['model']} | {r['material']} | {r['hidden_pass']}/{r['planned']} | {r['responses']} | {r['transport_unknown']} |" for r in arm_rows]
    lines += ["","## Family rows","","| Kind | Model | Material | Family | Hidden pass |","|---|---|---|---|---:|"]
    lines += [f"| {r['kind']} | {r['model']} | {r['material']} | {r['family']} | {r['hidden_pass']}/{r['planned']} |" for r in summary]
    failures = [r for r in rows if not passed(r)]
    lines += ["","## Failure cells","","| Cell | Kind | Model | Material | Error |","|---|---|---|---|---|"]
    for r in failures:
        errors = sorted({x.get("error") for x in r.get("outcome",{}).get("public",[])+r.get("outcome",{}).get("hidden",[]) if x.get("error")})
        lines.append(f"| {r['cell_id']} | {r['kind']} | {r['model']} | {r['material']} | {'; '.join(errors)} |")
    lines += ["","## Mapping fingerprints","","| Kind | Model | Material | Correct | Inverse mapping | Other numeric | Invalid code |","|---|---|---|---:|---:|---:|---:|"]
    lines += [f"| {r['kind']} | {r['model']} | {r['material']} | {r['hidden_pass']} | {r['inverse_mapping']} | {r['other_numeric']} | {r['invalid_code']} |" for r in arm_rows]
    lines += ["","## Limits","","Six authored families, two counterbalanced codebooks with one generation each, and no API model seed make this descriptive. Material lengths are recorded, not matched. All scored inputs are A/B, so boundary language has no dedicated out-of-scope test. Priors explicitly supply omitted task specification; no significance or general Agent capability claim is made."]
    (out.parent/"hidden_prior_analysis.md").write_text("\n".join(lines)+"\n")
    audit = {"planned":len(cells), "records":len(rows), "unique_cells":len(by_id), "source_prompt_code_hashes":"matched", "started_coverage":"matched", "length_terminated":sum(r.get("reply",{}).get("finish_reason")=="length" for r in rows)}
    (out.parent/"hidden_prior_results.json").write_text(json.dumps({"summary":summary,"arms":arm_rows,"diagnostics":diagnostics,"audit":audit},indent=2)+"\n")
    print(json.dumps({"calls":len(rows),"failures":len(failures),"analysis":str(out.parent/"hidden_prior_analysis.md")}))
def freeze(out):
    if (out/"manifest.json").exists(): raise RuntimeError("manifest exists; refuse to overwrite frozen study")
    out.mkdir(parents=True,exist_ok=True); manifest=build_manifest(out)
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"planned":manifest["planned_initial"],"manifest_sha256":digest(out/"manifest.json")}))
def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--out",type=Path,default=DEFAULT_OUT); parser.add_argument("--freeze",action="store_true"); parser.add_argument("--run",action="store_true"); parser.add_argument("--aggregate",action="store_true")
    args=parser.parse_args()
    if not (args.freeze or args.run or args.aggregate): args.freeze=args.run=args.aggregate=True
    if args.freeze: freeze(args.out)
    if args.run:
        sys.path.insert(0,str(REPO/"scripts")); from egab_llm_client import DEFAULT_BASE_URL
        manifest=json.loads((args.out/"manifest.json").read_text())
        if manifest["source_hashes"] != source_hashes(): raise RuntimeError("frozen source hashes do not match current files")
        provenance=endpoint_check(DEFAULT_BASE_URL); provenance.update(started_at=utc(),manifest_sha256=digest(args.out/"manifest.json"),source_hashes=source_hashes())
        (args.out/"service_provenance.json").write_text(json.dumps(provenance,indent=2)+"\n"); run(manifest,args.out)
    if args.aggregate: aggregate(args.out)
if __name__ == "__main__": main()
