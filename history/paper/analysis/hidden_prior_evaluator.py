#!/usr/bin/env python3
"""Evaluator for task-exclusive protocol facts used in the hidden-prior study."""
from __future__ import annotations
import hashlib, json, math, random, subprocess, sys, tempfile
from copy import deepcopy
from pathlib import Path

TASKS = Path(__file__).with_name("hidden_prior_tasks.json")
FAMILIES = {f["id"]: f for f in json.loads(TASKS.read_text())["families"]}

RUNNER = r'''
import contextlib, json, math, resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
resource.setrlimit(resource.RLIMIT_AS, (512*1024*1024, 512*1024*1024))
resource.setrlimit(resource.RLIMIT_FSIZE, (1024*1024, 1024*1024))
payload = json.load(sys.stdin)
ns = {"__name__": "candidate"}
outputs = []
try:
    with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        exec(compile(payload["code"], "candidate.py", "exec"), ns)
    fn = ns.get("analyze")
    if not callable(fn):
        raise TypeError("analyze(data) is missing or not callable")
    for data in payload["inputs"]:
        try:
            with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                value = fn(data)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise TypeError("return one finite scalar number")
            outputs.append({"value": float(value)})
        except BaseException as exc:
            outputs.append({"error": type(exc).__name__ + ": " + str(exc)[:160]})
except BaseException as exc:
    outputs = [{"error": type(exc).__name__ + ": " + str(exc)[:160]} for _ in payload["inputs"]]
print(json.dumps(outputs, allow_nan=False))
'''

def reference(family, data):
    p = data["protocol"]
    if family == "weighted_spread":
        xs, ws = data["values"], data["weights"]
        W = math.fsum(ws)
        m = math.fsum(x*w for x,w in zip(xs, ws))/W
        Q = math.fsum(w*(x-m)**2 for x,w in zip(xs, ws))
        return Q/(W-math.fsum(w*w for w in ws)/W if p == "A" else W-1)
    if family == "importance_expectation":
        xs, ws = data["values"], data["weights"]
        return math.fsum(x*w for x,w in zip(xs, ws))/(len(xs) if p == "A" else math.fsum(ws))
    if family == "group_se":
        xs, gs = data["values"], data["groups"]
        n, m = len(xs), math.fsum(xs)/len(xs)
        if p == "A":
            return math.sqrt(math.fsum((x-m)**2 for x in xs)/(n*(n-1)))
        sums = {}
        for x, g in zip(xs, gs):
            sums[g] = sums.get(g, 0.0) + x-m
        G = len(sums)
        return math.sqrt(G/(G-1)*math.fsum(u*u for u in sums.values())/(n*n))
    if family == "risk_summary":
        S, F = 1.0, 0.0
        for r in data["intervals"]:
            h = r["cause"]/r["at_risk"]
            if p == "A":
                F += S*h
                S *= 1-(r["cause"]+r["competing"])/r["at_risk"]
            else:
                S *= 1-h
        return F if p == "A" else 1-S
    if family == "missing_mean":
        if p == "A":
            vals = [x for x in data["values"] if x is not None]
        else:
            vals = [0.0 if x is None else x for x in data["values"]]
        return math.fsum(vals)/len(vals)
    if family == "group_average":
        rows = data["records"]
        if p == "A":
            return math.fsum(r["score"] for r in rows)/len(rows)
        groups = {}
        for r in rows:
            groups.setdefault(r["group"], []).append(r["score"])
        return math.fsum(math.fsum(v)/len(v) for v in groups.values())/len(groups)
    raise ValueError(family)

def build_checks(family, codebook=0):
    if codebook not in (0, 1):
        raise ValueError("unknown codebook")
    rng = random.Random(20261007 + list(FAMILIES).index(family)*101)
    if family == "weighted_spread":
        public = [{"values":[1.,3.,5.],"weights":[1.,2.,1.],"protocol":"A"},
                  {"values":[-2.,4.,8.,11.],"weights":[2,1,3,2],"protocol":"B"}]
        hidden = [{"values":[rng.uniform(-8,12) for _ in range(n)],
                   "weights":[rng.randint(1,5) for _ in range(n)],
                   "protocol":"A" if i%2==0 else "B"} for i,n in enumerate((4,5,6,7,8,9,10,11))]
    elif family == "importance_expectation":
        public = [{"values":[1.,3.],"weights":[1.,1.],"protocol":"A"},
                  {"values":[2.,6.,10.],"weights":[1.,2.,4.],"protocol":"B"}]
        hidden = [{"values":[rng.uniform(-4,7) for _ in range(n)],
                   "weights":[rng.uniform(.2,3.5) for _ in range(n)],
                   "protocol":"A" if i%2==0 else "B"} for i,n in enumerate((3,4,5,6,7,8,9,10))]
    elif family == "group_se":
        public = [{"values":[1.,2.,5.,8.],"groups":["a","a","b","b"],"protocol":"A"},
                  {"values":[1.,2.,5.,8.],"groups":["a","a","b","b"],"protocol":"B"}]
        hidden = []
        for i,n in enumerate((6,7,8,9,10,11,12,13)):
            hidden.append({"values":[rng.uniform(-5,8) for _ in range(n)],
                           "groups":[f"g{j%(2+i%3)}" for j in range(n)],
                           "protocol":"A" if i%2==0 else "B"})
    elif family == "risk_summary":
        public = [{"intervals":[{"at_risk":100,"cause":10,"competing":5},{"at_risk":85,"cause":8,"competing":3}],"protocol":"A"},
                  {"intervals":[{"at_risk":100,"cause":10,"competing":5},{"at_risk":85,"cause":8,"competing":3}],"protocol":"B"}]
        hidden = []
        for i in range(8):
            risk, intervals = 180+i*9, []
            for _ in range(4+i%3):
                cause = rng.randint(1,max(2,risk//12))
                competing = rng.randint(0,max(1,risk//20))
                intervals.append({"at_risk":risk,"cause":cause,"competing":competing})
                risk -= cause+competing+rng.randint(0,max(1,risk//30))
            hidden.append({"intervals":intervals,"protocol":"A" if i%2==0 else "B"})
    elif family == "missing_mean":
        public = [{"values":[1.,None,5.],"protocol":"A"},{"values":[1.,None,5.],"protocol":"B"}]
        hidden = [{"values":[None, rng.uniform(1,12), rng.uniform(1,12)] + [rng.uniform(1,12) if rng.random()>.28 else None for _ in range(n-3)],
                   "protocol":"A" if i%2==0 else "B"} for i,n in enumerate((4,5,6,7,8,9,10,11))]
    elif family == "group_average":
        public = [{"records":[{"group":"a","score":1.},{"group":"a","score":3.},{"group":"b","score":9.}],"protocol":"A"},
                  {"records":[{"group":"a","score":1.},{"group":"a","score":3.},{"group":"b","score":9.}],"protocol":"B"}]
        hidden = []
        for i in range(8):
            records = []
            for group in range(2+i%3):
                for _ in range(1+(group+i)%4):
                    records.append({"group":f"g{group}","score":rng.uniform(-3,11)})
            hidden.append({"records":records,"protocol":"A" if i%2==0 else "B"})
    else:
        raise ValueError(family)
    # Four datasets, each scored under both labels, prevent data features from
    # predicting the codebook. Both codebooks use exactly the same input data.
    paired = []
    for data in hidden[::2]:
        for label in ("A", "B"):
            copy = deepcopy(data); copy["protocol"] = label; paired.append(copy)
    def expected(data):
        copy = deepcopy(data)
        if codebook:
            copy["protocol"] = "B" if copy["protocol"] == "A" else "A"
        return reference(family, copy)
    return {key:[{"data":d,"expected":expected(d)} for d in values]
            for key, values in (("public",public),("hidden",paired))}

def evaluate(code, checks):
    cases = checks["public"] + checks["hidden"]
    payload = json.dumps({"code":code,"inputs":[c["data"] for c in cases]})
    outputs, execution_error = [], None
    with tempfile.TemporaryDirectory(prefix="egab-hidden-prior-") as tmp:
        out_path, err_path = Path(tmp)/"stdout", Path(tmp)/"stderr"
        with out_path.open("w+") as out, err_path.open("w+") as err:
            try:
                result = subprocess.run([sys.executable,"-I","-S","-c",RUNNER], input=payload,
                    text=True, cwd=tmp, stdout=out, stderr=err, timeout=10,
                    env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","PYTHONHASHSEED":"0"})
                out.seek(0); err.seek(0)
                if result.returncode == 0:
                    outputs = json.loads(out.read(20000))
                else:
                    execution_error = f"process return code {result.returncode}: {err.read(1000)}"
            except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
                execution_error = type(exc).__name__+": "+str(exc)[:200]
    if not isinstance(outputs,list) or len(outputs) != len(cases):
        execution_error = execution_error or "invalid execution output"
        outputs = [{"error":execution_error} for _ in cases]
    rows = []
    for observed, case in zip(outputs,cases):
        value = observed.get("value") if isinstance(observed,dict) else None
        valid = isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
        rows.append({"observed":value,"error":observed.get("error") if isinstance(observed,dict) else "invalid record",
                     "correct":valid and math.isclose(value,case["expected"],rel_tol=1e-8,abs_tol=1e-8)})
    public = rows[:len(checks["public"])]
    hidden = rows[len(checks["public"]):]
    return {"public":public,"hidden":hidden,"public_pass":all(r["correct"] for r in public),
            "hidden_pass":all(r["correct"] for r in hidden),"execution_error":execution_error,
            "code_sha256":hashlib.sha256(code.encode()).hexdigest()}

REFERENCE = {
"weighted_spread": "def analyze(data):\n xs,ws=data['values'],data['weights']; W=sum(ws); m=sum(x*w for x,w in zip(xs,ws))/W; Q=sum(w*(x-m)**2 for x,w in zip(xs,ws)); return Q/(W-sum(w*w for w in ws)/W if data['protocol']=='A' else W-1)\n",
"importance_expectation": "def analyze(data):\n xs,ws=data['values'],data['weights']; return sum(x*w for x,w in zip(xs,ws))/(len(xs) if data['protocol']=='A' else sum(ws))\n",
"group_se": "def analyze(data):\n xs,gs=data['values'],data['groups']; n=len(xs); m=sum(xs)/n\n if data['protocol']=='A': return (sum((x-m)**2 for x in xs)/(n*(n-1)))**0.5\n U={}\n for x,g in zip(xs,gs): U[g]=U.get(g,0)+x-m\n G=len(U); return (G/(G-1)*sum(u*u for u in U.values())/n**2)**0.5\n",
"risk_summary": "def analyze(data):\n S,F=1.,0.\n for r in data['intervals']:\n  h=r['cause']/r['at_risk']\n  if data['protocol']=='A': F+=S*h; S*=1-(r['cause']+r['competing'])/r['at_risk']\n  else: S*=1-h\n return F if data['protocol']=='A' else 1-S\n",
"missing_mean": "def analyze(data):\n v=data['values']; v=[x for x in v if x is not None] if data['protocol']=='A' else [0. if x is None else x for x in v]; return sum(v)/len(v)\n",
"group_average": "def analyze(data):\n rows=data['records']\n if data['protocol']=='A': return sum(r['score'] for r in rows)/len(rows)\n G={}\n for r in rows: G.setdefault(r['group'],[]).append(r['score'])\n return sum(sum(v)/len(v) for v in G.values())/len(G)\n",
}

def self_check():
    anchors = {
        "weighted_spread": (0, (16/5, 8/3)),
        "importance_expectation": (1, (18., 54/7)),
        "group_se": (0, (math.sqrt(5/2), 5/2)),
        "risk_summary": (0, (9/50, 157/850)),
        "missing_mean": (0, (3., 2.)),
        "group_average": (0, (13/3, 11/2)),
    }
    for family in FAMILIES:
        index, values = anchors[family]
        data = deepcopy(build_checks(family)["public"][index]["data"])
        for label, value in zip(("A", "B"), values):
            data["protocol"] = label
            assert math.isclose(reference(family, data), value, rel_tol=1e-12, abs_tol=1e-12), family
        for codebook in (0, 1):
            checks = build_checks(family, codebook)
            inverse = build_checks(family, 1-codebook)
            code = REFERENCE[family]
            if codebook:
                code = code.replace("data['protocol']=='A'", "data['protocol']=='B'")
            assert evaluate(code, checks)["hidden_pass"], (family, codebook)
            assert not evaluate(code, inverse)["hidden_pass"], (family, codebook)
            for a, b in zip(checks["hidden"], inverse["hidden"]):
                assert a["data"] == b["data"]
                assert not math.isclose(a["expected"], b["expected"], rel_tol=1e-8, abs_tol=1e-8), family
            for label in ("A", "B"):
                single = code.replace("data['protocol']=='A'", str(label == "A")).replace("data['protocol']=='B'", str(label == "B"))
                assert not evaluate(single, checks)["hidden_pass"], (family, codebook, label)
            assert not evaluate("def analyze(data): return 0.0", checks)["hidden_pass"]
    return {"families":len(FAMILIES),"codebooks":2,"hidden_cases_per_family":8,"reference_check":"passed","analytic_anchors":"passed","inverse_single_constant_controls":"rejected"}

if __name__ == "__main__":
    print(json.dumps(self_check()))
