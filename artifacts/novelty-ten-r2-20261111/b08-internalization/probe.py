"""Read-only audit of reported economics inputs; no model, synthetic benchmark, or ROI simulation."""
import hashlib
import json
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parent
started = time.perf_counter()

def read_paper(name):
    read = json.loads((ROOT / f"read-{name}.json").read_text())
    path = pathlib.Path(read["body_path"])
    body = path.read_bytes()
    return read, body.decode(), {
        "name": name,
        "citation_url": read.get("citation_url"),
        "snapshot_id": read.get("snapshot_id"),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }

read, text, provenance = read_paper("experience-primary")
lines = text.splitlines()
start = next(i for i, s in enumerate(lines) if s == "SCALING AND COST OF TEACHER-GENERATED DATA")
end = next(i for i in range(start, len(lines)) if lines[i].startswith("Figure 3: Teacher-generated data scaling"))
window = lines[start:end + 3]
ratios = [float(s[:-1]) for s in window if s.endswith("×") and s[:-1].replace(".", "", 1).isdigit()]
assert ratios == [0.17, 0.35, 0.87, 1.39, 2.79], ratios
assert "61.7M-token experience corpus" in " ".join(window)
generation_tokens_derived = [round(61_700_000 * x) for x in ratios]

sources = [provenance]
for name in ("complementary", "mdskill", "metattl-primary", "stale", "counterfactual"):
    _, _, prov = read_paper(name)
    sources.append(prov)

result = {
    "kind": "primary-paper-input-identifiability-audit",
    "not_measured": ["adapter training", "model inference", "task efficacy", "real lifecycle ROI"],
    "sources": sources,
    "reported": {
        "experience_corpus_tokens": 61_700_000,
        "teacher_generated_to_experience_token_ratios": ratios,
        "locator": f"Experience Distillation §4.10 / Fig.3, lines {start + 1}–{end + 3}",
        "teacher_generated_data_status": "Reported data volume; not total teacher input+output FLOPs or billed tokens",
        "online_comparator": "Full task-specific experience ICL, not compact memory retrieval",
    },
    "inference": {
        "teacher_generated_data_tokens_approx": generation_tokens_derived,
        "formula": "61.7e6 * reported_ratio; approximate because corpus and ratios are rounded",
        "not_a_cost_estimate": True,
    },
    "lifecycle_inputs": {
        "teacher_generation_total_cost": None,
        "training_and_validation_cost": None,
        "compact_retrieval_per_use_cost": None,
        "adapter_serving_per_use_cost": None,
        "measured_quality_difference_value_per_use": None,
        "real_invalidation_rate": None,
        "post_invalidation_repair_cost": None,
        "adapter_rollback_retained_skill_loss": None,
    },
    "numeric_break_even_identifiable": False,
    "decision": "Cannot justify adapter deployment or ROI with these reported token volumes alone.",
    "task_or_reserved_data_read": False,
    "model_calls": 0,
    "training_runs": 0,
    "elapsed_cpu_probe_wall_seconds": time.perf_counter() - started,
}
(ROOT / "raw-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"ratios": ratios, "generated_data_tokens_approx": generation_tokens_derived,
                  "numeric_break_even_identifiable": False, "model_calls": 0}, ensure_ascii=False))
