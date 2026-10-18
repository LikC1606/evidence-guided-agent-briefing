"""Audit a completed PDE screen without rescoring or changing saved programs."""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

import jsonschema
import numpy as np

from run_prior_pde_screen import digest, prompt, verify_plan
from scripts.run_prior_vectorization_autoresearch import atomic_write_json


def read_json(path):
    return json.loads(path.read_text())


def mean(values):
    return statistics.mean(values) if values else None


def source_inventory(path, initial_path):
    if not path.exists():
        return None
    source = path.read_text()
    tree = ast.parse(source)
    calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if any(term in name for term in (
                ".solve", ".eval", "create_unit_square", "getConvergedReason",
                "getResidualNorm", "assemble_scalar", "nan_to_num", "isfinite",
            )):
                calls.append({"line": node.lineno, "call": ast.unparse(node)})
    initial = initial_path.read_text() if initial_path.exists() else None
    return {
        "source_hash": digest(path),
        "source_equal_to_initial": source == initial if initial is not None else None,
        "ast_equal_to_initial": (
            ast.dump(tree, include_attributes=False)
            == ast.dump(ast.parse(initial), include_attributes=False)
        ) if initial is not None else None,
        "calls": sorted(calls, key=lambda row: row["line"]),
        "interpretation": "Static call occurrences; not executed traces or proof of output dependence.",
    }


def response_envelope(raw, schema):
    choices = raw.get("choices") or []
    message = choices[0].get("message", {}) if choices else {}
    content = message.get("content") or ""
    result = {"content_characters": len(content),
              "message_string_lengths": {key: len(value) for key, value in message.items()
                                         if isinstance(value, str)},
              "outer_fence_contains_schema_valid_python": False}
    match = re.fullmatch(r"\s*```(?:json)?\s*\n([\s\S]*?)\n```\s*", content)
    if match:
        result["content_envelope"] = "outer_markdown_fence"
        try:
            payload = json.loads(match.group(1))
            jsonschema.validate(payload, schema)
            tree = ast.parse(payload["solution_py"])
            result["outer_fence_contains_schema_valid_python"] = any(
                isinstance(node, ast.FunctionDef) and node.name == "solve" for node in tree.body
            )
        except (json.JSONDecodeError, jsonschema.ValidationError, SyntaxError):
            pass
    elif not content:
        result["content_envelope"] = "no_final_content"
    else:
        try:
            json.loads(content)
            result["content_envelope"] = "strict_json"
        except json.JSONDecodeError:
            result["content_envelope"] = "other_non_json_content"
    result["interpretation"] = "Post-hoc format diagnosis only; no extraction, execution, or endpoint replacement."
    return result


def contrast(rows, blocks, tasks, treatment, control):
    indexed = {(row["case_id"], row["draw"], row["arm"]): row for row in rows}
    pairs = []
    for block in blocks:
        left = indexed[block["case_id"], block["draw"], treatment]
        right = indexed[block["case_id"], block["draw"], control]
        both = left["valid"] and right["valid"]
        partition = ("both" if both else "treatment_only" if left["valid"]
                     else "control_only" if right["valid"] else "neither")
        pairs.append({
            "case_id": block["case_id"], "family": block["family"], "draw": block["draw"],
            "partition": partition,
            "loss_difference": left["operational_loss"] - right["operational_loss"],
            "raw_quality_difference": left["relative_l2"] - right["relative_l2"] if both else None,
        })
    cases = [{
        "case_id": task["case_id"], "family": task["family"],
        "mean_loss_difference": mean([p["loss_difference"] for p in pairs if p["case_id"] == task["case_id"]]),
        "common_valid_draws": sum(p["partition"] == "both" for p in pairs if p["case_id"] == task["case_id"]),
        "mean_common_valid_raw_quality_difference": mean([
            p["raw_quality_difference"] for p in pairs
            if p["case_id"] == task["case_id"] and p["partition"] == "both"
        ]),
    } for task in tasks]
    families = [{
        "family": family,
        "mean_loss_difference": mean([c["mean_loss_difference"] for c in cases if c["family"] == family]),
    } for family in sorted({task["family"] for task in tasks})]
    partitions = {}
    for label in ("both", "treatment_only", "control_only", "neither"):
        members = [p for p in pairs if p["partition"] == label]
        partitions[label] = {
            "pair_count": len(members),
            "case_equal_loss_contribution": sum(p["loss_difference"] for p in members) / len(pairs),
        }
    result = {
        "comparison": f"{treatment}-{control}", "planned_pairs": len(pairs),
        "case_equal_loss_difference": mean([c["mean_loss_difference"] for c in cases]),
        "family_equal_loss_difference": mean([f["mean_loss_difference"] for f in families]),
        "partitions": partitions, "cases": cases, "families": families, "pairs": pairs,
        "status": "EXPLORATORY_INCREMENTAL_MATERIAL_CONTRAST" if control == "B" else "PRESPECIFIED_CONTRAST",
    }
    if not math.isclose(sum(p["case_equal_loss_contribution"] for p in partitions.values()),
                        result["case_equal_loss_difference"], rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("Validity decomposition does not reconcile")
    return result


def audit(search_root, output_root):
    complete_path = search_root / "search_complete.json"
    if not complete_path.exists():
        raise ValueError("Audit requires all planned requests to finish")
    if output_root.exists():
        raise ValueError("Audit output must be fresh")
    plan = verify_plan(search_root)
    complete = read_json(complete_path)
    if complete["status"] != "complete" or complete["freeze_hash"] != plan["freeze_hash"]:
        raise ValueError("Completion is not bound to the frozen plan")
    for relative, expected in complete["artifact_hashes"].items():
        if digest(search_root / relative) != expected:
            raise ValueError(f"Completed artifact changed: {relative}")
    observations_path = search_root / "endpoint_analysis/observations.json"
    analysis_path = search_root / "endpoint_analysis/analysis.json"
    observations = read_json(observations_path)
    analysis = read_json(analysis_path)
    schema = read_json(search_root / "task_bundle/proposal_schema.json")
    if any(record["search_complete_hash"] != digest(complete_path) for record in (observations, analysis)):
        raise ValueError("Endpoint is not bound to completed search")
    rows = observations["rows"]
    expected = {(block["case_id"], block["draw"], arm)
                for block in plan["blocks"] for arm in ("initial", "N", "B", "M")}
    observed = [(row["case_id"], row["draw"], row["arm"]) for row in rows]
    if len(observed) != len(expected) or set(observed) != expected or len(rows) != complete["request_count"]:
        raise ValueError("Endpoint has missing, duplicate, or unplanned cells")
    block_index = {(block["case_id"], block["draw"]): block for block in plan["blocks"]}
    cells = []
    for row in rows:
        directory = search_root / "runs" / row["case_id"] / f"draw-{row['draw']}" / row["arm"]
        result_path = directory / "cell_result.json"
        result = read_json(result_path)
        record = read_json(directory / "provider_record.json")
        initial = directory.parent / "initial"
        if digest(result_path) != row["cell_result_hash"] or result["freeze_hash"] != plan["freeze_hash"]:
            raise ValueError(f"Unbound result: {result['cell']}")
        if row["arm"] != "initial" and result["initial_cell_hash"] != digest(initial / "cell_result.json"):
            raise ValueError(f"Changed branch initial: {result['cell']}")
        block = block_index[row["case_id"], row["draw"]]
        expected_prompt = prompt(search_root, block, "N" if row["arm"] == "initial" else row["arm"],
                                 None if row["arm"] == "initial" else initial)
        if (directory / "prompt.txt").read_text() != expected_prompt:
            raise ValueError(f"Prompt differs from frozen contract: {result['cell']}")
        request = read_json(directory / "request.json")
        expected_system = ("Return exactly one JSON object satisfying this complete schema. "
                           "No Markdown fence or tools.\n" + json.dumps(schema, sort_keys=True))
        expected_messages = [{"role": "system", "content": expected_system},
                             {"role": "user", "content": expected_prompt}]
        if request["messages"] != expected_messages:
            raise ValueError(f"Request does not contain the frozen prompt: {result['cell']}")
        # The saved JSON is sorted; the provider hashes the insertion-ordered wire payload.
        wire_request = {"model": request["model"], "messages": expected_messages,
                        "max_tokens": request["max_tokens"], "temperature": request["temperature"],
                        "stream": request["stream"], "stream_options": request["stream_options"]}
        if request != wire_request or hashlib.sha256(json.dumps(wire_request).encode()).hexdigest() != record["request_sha256"]:
            raise ValueError(f"Provider wire request hash mismatch: {result['cell']}")
        for key, name in (("raw_response_sha256", "raw_response.json"), ("raw_sse_sha256", "raw_response.sse")):
            if digest(directory / name).removeprefix("sha256:") != record[key]:
                raise ValueError(f"Provider hash mismatch: {result['cell']} {name}")
        if row["valid"]:
            error = row["relative_l2"]
            if error is None or not math.isfinite(error) or error < 0:
                raise ValueError("Valid endpoint has invalid error")
            loss = min(error, 1)
        else:
            loss = 1
        if not math.isclose(loss, row["operational_loss"], abs_tol=1e-12):
            raise ValueError("Saved operational loss differs from its contract")
        failure_stage = ("schema_or_python_parse" if not result["schema_valid"]
                         else "program_or_output" if not result["feedback"]["program_valid"]
                         else "fixed_reference_support" if not row["valid"] else None)
        meta_path = directory / "workspace/output/meta.json"
        prediction_path = directory / "prediction.npz"
        prediction_summary = None
        if prediction_path.exists():
            with np.load(prediction_path, allow_pickle=False) as archive:
                values = archive["u"]
            finite = values[np.isfinite(values)]
            prediction_summary = {
                "shape": list(values.shape), "finite_points": int(finite.size),
                "total_points": int(values.size),
                "minimum_finite": float(finite.min()) if finite.size else None,
                "maximum_finite": float(finite.max()) if finite.size else None,
                "all_zero": bool(np.all(values == 0)),
                "prediction_hash": digest(prediction_path),
            }
        cells.append({
            **row, "cell": result["cell"], "schema_valid": result["schema_valid"],
            "failure_stage": failure_stage,
            "public_feedback": result["feedback"],
            "decision_note": result["decision_note"], "check_plan": result["check_plan"],
            "provider": {key: record.get(key) for key in (
                "requested_model", "response_model", "response_received", "http_status", "http_attempts",
                "finish_reason", "strict_json_valid", "usage", "wall_seconds",
            )},
            "response_envelope": response_envelope(read_json(directory / "raw_response.json"), schema),
            "prediction_summary": prediction_summary,
            "reported_solver_metadata": read_json(meta_path) if meta_path.exists() else None,
            "source": source_inventory(directory / "solution.py", initial / "solution.py"),
        })
    summaries = {}
    for arm in ("initial", "N", "B", "M"):
        members = [cell for cell in cells if cell["arm"] == arm]
        token_keys = ("prompt_tokens", "completion_tokens", "total_tokens")
        token_coverage = {key: sum(isinstance((cell["provider"]["usage"] or {}).get(key), (int, float))
                                   for cell in members) for key in token_keys}
        summaries[arm] = {
            "planned": len(members), "valid": sum(cell["valid"] for cell in members),
            "schema_valid": sum(cell["schema_valid"] for cell in members),
            "all_zero_prediction_cells": sum(cell["prediction_summary"] is not None and
                cell["prediction_summary"]["all_zero"] for cell in members),
            "mean_planned_operational_loss": mean([cell["operational_loss"] for cell in members]),
            "failure_stages": dict(Counter(cell["failure_stage"] for cell in members if cell["failure_stage"])),
            "finish_reasons": dict(Counter(cell["provider"]["finish_reason"] for cell in members)),
            "invalid_response_envelopes": dict(Counter(cell["response_envelope"]["content_envelope"]
                                                       for cell in members if not cell["schema_valid"])),
            "outer_fence_diagnostic_schema_valid_cells": sum(not cell["schema_valid"] and
                cell["response_envelope"]["outer_fence_contains_schema_valid_python"] for cell in members),
            "token_usage_non_null_cells": token_coverage,
            "reported_token_totals": {key: sum((cell["provider"]["usage"] or {}).get(key) or 0 for cell in members)
                                      for key in token_keys},
            "mean_provider_seconds": mean([cell["provider"]["wall_seconds"] for cell in members
                                           if cell["provider"]["wall_seconds"] is not None]),
            "mean_execution_seconds_among_launched": mean([cell["public_feedback"]["wall_seconds"] for cell in members
                                                           if "wall_seconds" in cell["public_feedback"]]),
            "ast_equal_to_initial_among_delivered": sum(cell["source"] is not None and
                cell["source"]["ast_equal_to_initial"] is True for cell in members),
            "source_inventory_cells": sum(cell["source"] is not None for cell in members),
            "ksp_reason_call_cells": sum(cell["source"] is not None and any(
                "getConvergedReason" in call["call"] for call in cell["source"]["calls"]
            ) for cell in members),
        }
    contrasts = {f"{treatment}-{control}": contrast(rows, plan["blocks"], plan["tasks"], treatment, control)
                 for treatment, control in (("M", "N"), ("B", "N"), ("M", "B"))}
    primary = contrasts["M-N"]
    for saved_key, recomputed_key in (("case_equal_M_minus_N_loss", "case_equal_loss_difference"),
                                    ("family_equal_M_minus_N_loss", "family_equal_loss_difference")):
        if not math.isclose(analysis[saved_key], primary[recomputed_key], abs_tol=1e-12):
            raise ValueError("Frozen endpoint summary disagrees with audit")
    summary = {
        "schema": "egab.pde_prior_screen_audit.v1", "status": "complete",
        "freeze_hash": plan["freeze_hash"], "search_complete_hash": digest(complete_path),
        "observations_hash": digest(observations_path), "analysis_hash": digest(analysis_path),
        "audit_script_hash": digest(Path(__file__).resolve()),
        "completed_artifact_count_verified": len(complete["artifact_hashes"]),
        "cell_count": len(cells), "shared_initial_and_feedback_prompts_verified": True,
        "response_models": dict(Counter(cell["provider"]["response_model"] for cell in cells)),
        "by_arm": summaries, "contrasts": contrasts,
        "registration_ambiguity": (
            "The frozen Question and estimand section calls common-valid M-N primary; "
            "Analysis fixed before requests calls planned-request M-N loss primary. "
            "Both endpoints were specified and are reported; their primary hierarchy is ambiguous."
        ),
        "interpretation": (
            "M-N and B-N are frozen descriptive contrasts. M-B is an exploratory incremental contrast. "
            "Static calls and solver_info are source/report evidence, not execution traces. "
            "No endpoint rescoring, missing-program repair, posttreatment filtering, population inference, or general EGAB claim."
        ),
    }
    output_root.mkdir(parents=True)
    atomic_write_json(output_root / "cells.json", {"rows": cells, "search_complete_hash": digest(complete_path)})
    atomic_write_json(output_root / "audit.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.search_root.resolve(), args.output_root.resolve())
    print(json.dumps({"status": result["status"], "cells": result["cell_count"],
                      "arms": result["by_arm"], "M-N": result["contrasts"]["M-N"]["case_equal_loss_difference"]}, indent=2))


if __name__ == "__main__":
    main()
