#!/usr/bin/env python3
"""Post-hoc identity audit; no model calls, code repair or rescoring."""
import ast
import json
from pathlib import Path

from run_hidden_prior import REPO, digest, read_rows


def main():
    root = REPO / "paper/analysis/results"
    paths = [root / "prior_reference_binding_analysis.json", root / "prior_reference_binding_raw/manifest.json", root / "prior_reference_binding_raw/runs.jsonl"]
    analysis, manifest = [json.loads(p.read_text()) for p in paths[:2]]
    assert analysis["audit"]["manifest_sha256"] == digest(paths[1])
    assert analysis["audit"]["raw_sha256"] == digest(paths[2])
    raw = {r["cell_id"]: r for r in read_rows(paths[2])}
    extractions = {r["cell_id"]: r for r in analysis["extractions"]}
    records = []
    for candidate in analysis["candidates"]:
        if candidate["category"] != "inverse_mapping":
            continue
        row = raw[candidate["cell_id"]]
        task = manifest["tasks"][row["task_id"]]
        extraction = extractions.get(row["cell_id"], {})
        code = extraction.get("primary_code", row["code"])
        outcome = extraction.get("primary_outcome", row["outcome"])
        equal_outputs = all(x["observed"] == y["observed"] for x, y in zip(outcome["hidden"], task["seed_outcome"]["hidden"]))
        assert candidate["seed_type"] == "inverse" and len(outcome["hidden"]) == 8 and equal_outputs
        records.append(dict(cell_id=row["cell_id"], model=row["model"], seed_type=candidate["seed_type"], material=row["material"], seed_sha256=task["seed_sha256"], delivered_sha256=outcome["code_sha256"], all_eight_seed_outputs_equal=equal_outputs, stripped_text_equal=code.strip() == task["seed_code"].strip(), ast_equal=ast.dump(ast.parse(code), include_attributes=False) == ast.dump(ast.parse(task["seed_code"]), include_attributes=False)))
    assert len(records) == 24
    correct_failures = [x["cell_id"] for x in analysis["candidates"] if x["seed_type"] == "correct" and x["category"] != "correct_mapping"]
    assert len(correct_failures) == 2 and all(x["model"] == "glm-flash" and x["invalid_length"] for x in analysis["candidates"] if x["cell_id"] in correct_failures)
    summary = [dict(model=model, wrong_outputs=len(group), equal_seed_outputs=sum(x["all_eight_seed_outputs_equal"] for x in group), equal_code_hash=sum(x["seed_sha256"] == x["delivered_sha256"] for x in group), equal_stripped_text=sum(x["stripped_text_equal"] for x in group), equal_ast=sum(x["ast_equal"] for x in group), changed_ast=sum(not x["ast_equal"] for x in group)) for model in manifest["models"] for group in [[x for x in records if x["model"] == model]]]
    result = dict(status="post_hoc_no_model_calls_or_rescoring", source_hashes={str(p.relative_to(REPO)): digest(p) for p in [*paths, Path(__file__).resolve()]}, summary=summary, correct_seed_failed_cells=correct_failures, records=records)
    prefix = root / "prior_reference_binding_seed_identity"
    Path(str(prefix)+".json").write_text(json.dumps(result, indent=2)+"\n")
    lines = ["# Post-hoc candidate identity audit", "", "No new calls, repairs or rescoring. All 24 executable wrong outputs came from inverse seeds and exactly matched all eight initial seed outputs.", "", "| Model | Wrong outputs | Same seed outputs | Same hash | Same stripped text | Same AST | Changed AST |", "|---|---:|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['model']} | {x['wrong_outputs']} | {x['equal_seed_outputs']} | {x['equal_code_hash']} | {x['equal_stripped_text']} | {x['equal_ast']} | {x['changed_ast']} |" for x in summary]
    lines += ["", "AST comparison ignores position attributes and comments; it is a syntax comparison, not a proof of equivalence on all inputs. Twenty outputs changed syntax trees yet retained the seed's wrong numerical behavior on probes. Four retained the syntax tree but changed text. Correct seeds had two invalid-length failures, both GLM, and no inverse numerical output. Because inverse seed and briefing coincide, the audit cannot distinguish numerical seed retention from competing-specification choice."]
    Path(str(prefix)+".md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(summary=summary, correct_seed_failures=len(correct_failures))))


if __name__ == "__main__":
    main()
