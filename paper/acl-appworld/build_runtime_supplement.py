#!/usr/bin/env python3
"""Extend the checked reviewer supplement with the archived runtime experiments."""

import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import re
from stat import S_ISLNK
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from report_runtime import EQUIVALENCE, MODELS, PATTERN_FIELDS, ROOT, SPLITS, require, summarize
from materialize_runtime import MESSAGE_HASHES, marker
from appworld_aggregate_pairs import PAGINATION_CONTRASTS, load_grades, summarize as summarize_pairs
from appworld_agent_results import load_split


RUNS = {
    "recovery": "egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2",
    "live-control": "egab-appworld-receipt-live-control-20261121.FceFL4Po",
    "matched-review": "egab-appworld-matched-page-review-20261121.mzRoms10",
    "default-cache": "egab-appworld-selective-default-20261121.UPhUNsPl",
}
PREFIX = "appworld-pagination"
EVIDENCE = "aggregate/runtime.json"
SETTINGS = ("data_version", "split_sha256", "prompt_sha256", "image", "model", "thinking",
            "seed", "steps", "apis", "step_apis", "output_tokens", "jobs", "driver_sha256")
COSTS = ("api_attempts", "model_calls", "prompt_tokens", "completion_tokens")
ADDITIONAL_MODELS = ("qwen2.5-7b-instruct", "qwen3-4b-instruct-2507",
                     "gemma-4-e4b-it", "ministral-3-8b-instruct-2512")
NON_ANONYMOUS = re.compile(
    rb"/home/|(?<![\w./-])/data/|C:\\Users\\|LikC1606|Zhenhao\s+Liu|Liu\s+Zhenhao|"
    rb"evidence-guided-agent-briefing|\b[0-9a-f]{7}_[0-9]+\b", re.I,
)


def read(path):
    return json.loads(path.read_bytes())


def check_manifest(directory, name):
    for line in (directory / name).read_text().splitlines():
        digest, relative = line.split("  ", 1)
        require(sha256((directory / relative).read_bytes()).hexdigest() == digest,
                f"Source digest differs for {directory / relative}")


def base_files(path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        require(len(set(names)) == len(names) and archive.testzip() is None, "Invalid base ZIP")
        files = {}
        for info in archive.infolist():
            member = Path(info.filename)
            require(len(member.parts) > 1 and member.parts[0] == PREFIX and ".." not in member.parts
                    and not S_ISLNK(info.external_attr >> 16), "Unexpected base ZIP entry")
            files[member.relative_to(PREFIX).as_posix()] = archive.read(info)
    old_manifest = files.pop("SHA256SUMS")
    require(old_manifest == manifest(files), "Base ZIP contents differ from its manifest")
    return files


def manifest(files):
    return "".join(f"{sha256(value).hexdigest()}  {name}\n" for name, value in sorted(files.items())).encode()


def scenario_patterns(control, treatment, scenarios):
    histogram = Counter()
    for group in scenarios.values():
        outcomes = Counter((control[task], treatment[task]) for task in group)
        histogram[(outcomes[True, True], outcomes[False, True],
                   outcomes[True, False], outcomes[False, False])] += 1
    return [
        {**dict(zip(PATTERN_FIELDS, pattern, strict=True)), "scenarios": count}
        for pattern, count in sorted(histogram.items())
    ]


def bootstrap_counts(control, treatment, scenarios, paired):
    delta = {
        "tgc": [sum(treatment[task] - control[task] for task in group)
                for group in scenarios.values()],
        "sgc": [int(all(treatment[task] for task in group)) - int(all(control[task] for task in group))
                for group in scenarios.values()],
    }
    result = {}
    for metric, clusters in delta.items():
        rng = random.Random(paired["bootstrap_seed"])
        counts = Counter(sum(rng.choices(clusters, k=len(clusters)))
                         for _ in range(paired["bootstrap_samples"]))
        result[metric] = sorted(counts.items())
    return result


def audited_pair(study, model, split, audit_path, data, arm_paths, arm_names, comparison, triggered):
    report = read(audit_path)
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    require((len(ids), digest) == SPLITS[split] and all(len(group) == 3 for group in scenarios.values()),
            "Expected original official scenario groups")
    arms, settings, results_sha256, grades = {}, {}, {}, []
    manifest_paths = {}
    for role, path, name in zip(("control", "treatment"), arm_paths, arm_names, strict=True):
        results = path / "results.json"
        metrics = report["arms"][name]
        if study == "fresh_page_review":
            digest_results = metrics["results_sha256"]
        else:
            digest_results = report["results_sha256"][name]
        grades.append(load_grades(results, digest_results, ids))
        results_sha256[role] = digest_results
        run = read(path / "run.json")
        require(run["task_ids"] == ids and run["split_sha256"] == digest and run["model"] == model
                and run["data_version"] == "0.1.0", "Run manifest does not match the official split")
        settings[role] = {key: run[key] for key in SETTINGS}
        manifest_paths[role] = sha256((path / "run.json").read_bytes()).hexdigest()
        arms[role] = {key: metrics[key] for key in ("tgc", "sgc")}
        arms[role].update({key: metrics[key]["total"] for key in COSTS})
        if "triggered" in metrics:
            arms[role]["reviewed_episodes"] = metrics["triggered"]
        if "new_model_calls" in metrics:
            arms[role]["new_model_calls"] = metrics["new_model_calls"]["total"]

    case = {
        "study": study, "model": model, "split": split, "split_sha256": digest,
        "native_grades_audited": report.get("native_grades_audited", len(ids) * 2),
        "audit_sha256": sha256(audit_path.read_bytes()).hexdigest(),
        "run_sha256": manifest_paths,
        "results_sha256": results_sha256,
        "settings": settings, "arms": arms, "triggered": triggered, "paired": report[comparison],
        "scenario_patterns": scenario_patterns(*grades, scenarios),
        "bootstrap_delta_counts": bootstrap_counts(*grades, scenarios, report[comparison]),
    }
    return case


def runtime_evidence(archive, files, fresh=None):
    paths = {study: archive / name for study, name in RUNS.items()}
    if fresh is not None:
        paths["fresh-review"] = fresh
    data = archive / "egab-appworld-agent-20261119/data"
    combined_dir = archive / "egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW"
    check_manifest(combined_dir, "action-recovery.sha256")
    combined_path = combined_dir / "verified-action-recovery/aggregate.json"
    live, cache = [], []
    staged = {}
    for study, directory in paths.items():
        check_manifest(directory, "frozen.sha256")
        if (directory / "audit.sha256").is_file():
            check_manifest(directory, "audit.sha256")
        frozen = directory / "frozen"
        pieces = {code.relative_to(frozen).as_posix(): code.read_bytes()
                  for code in sorted(frozen.rglob("*.py"))}
        if study == "fresh-review":
            require("audit/appworld_fresh_page_review.py" in pieces
                    and (directory / "audit.sha256").is_file(), "Missing frozen fresh audit")
        if study == "recovery":
            # The live paired audit extends the original recovery-only CLI.
            pieces["audit/appworld_action_recovery.py"] = (
                ROOT / "paper/analysis/appworld_action_recovery.py").read_bytes()
        for relative, content in pieces.items():
            name = f"frozen/runtime/{study}/{relative}"
            staged[name] = sha256(content).hexdigest()
            files[name] = content

    recovery = paths["recovery"]
    control = paths["live-control"]
    matches = paths["matched-review"]
    default = paths["default-cache"]
    check_manifest(default, "aggregate.sha256")
    cached_rows = {(row["model"], row["split"]): row for row in read(default / "aggregate.json")["cases"]}

    for combined in read(combined_path)["cases"]:
        model, split = "qwen3.5-9b", combined["split"]
        artifact = control / model / split
        report_path = artifact / "paired-audit.json"
        report = read(report_path)
        require((artifact / "live-control.exit").read_text().strip() == "0", "Incomplete live control")
        require((recovery / model / split / "recovery.exit").read_text().strip() == "0",
                "Incomplete live recovery")
        pair = audited_pair(
            "recovery", model, split, report_path, data,
            (artifact / "live-control", recovery / model / split / "recovery"),
            ("live_control", "recovery"), "paired_vs_live_control", report["events"]["eligible_episodes"],
        )
        require(combined["paired_recovery_results_sha256"] == pair["results_sha256"]["treatment"]
                and combined["paired_outcomes"] == pair["paired"]
                and combined["baseline"] == pair["arms"]["control"]["tgc"]
                and combined["optimized"] == pair["arms"]["treatment"]["tgc"],
                "Recovery results differ from the combined dispatch audit")
        pair["arms"]["control"]["native_dispatches"] = combined["baseline_native_dispatches"]
        pair["arms"]["treatment"]["native_dispatches"] = combined["recovery_native_dispatches"]
        pair["dispatch_audit_sha256"] = sha256(combined_path.read_bytes()).hexdigest()
        pair["control_events"] = report["live_control_events"]
        pair["treatment_events"] = report["events"]
        live.append(pair)

    for model in MODELS:
        for split, (count, split_digest) in SPLITS.items():
            artifact = matches / model / split
            report_path = artifact / "paired-audit.json"
            report = read(report_path)
            modes = ("commit-page-check-history", "commit-page-check-receipt")
            require(all((artifact / f"{mode}.exit").read_text().strip() == "0" for mode in modes),
                    "Incomplete matched review arm")
            pair = audited_pair(
                "successor-index", model, split, report_path, data,
                tuple(artifact / mode for mode in modes), modes,
                "paired_receipt_over_history", report["first_reviews"],
            )
            if "dev_first_checkpoint_followup" in report:
                pair["dev_first_checkpoint_followup"] = report["dev_first_checkpoint_followup"]
            live.append(pair)

            artifact = default / model / split
            report_path = artifact / "audit.json"
            report = read(report_path)
            require((artifact / "cached.exit").read_text().strip() == "0",
                    "Incomplete fixed actor replay")
            run = read(artifact / "cached/run.json")
            require(run["replay_only"] and run["policy"] == "selective-page-receipts"
                    and run["split_sha256"] == split_digest and run["model"] == model
                    and run["driver_sha256"] == report["driver_sha256"]
                    and all(run[key] is True for key in (
                        "repair_empty_action", "reuse_observed_pages", "reuse_observed_details",
                        "reuse_api_docs", "reuse_supervisor_reads", "reuse_rejected_writes",
                    ))
                    and sha256((artifact / "cached/results.json").read_bytes()).hexdigest()
                    == report["results_sha256"]["treatment"]
                    and sha256((recovery / model / split / "recovery/results.json").read_bytes()).hexdigest()
                    == report["results_sha256"]["control"],
                    "Replay results do not match the audited bytes")
            row = cached_rows[model, split]
            require(row["tasks"] == count and row["results_sha256"] == report["results_sha256"]
                    and row["tasks_passed_in_both"] == report["scores"]["tgc"]["successes"]
                    and row["scenarios_passed_in_both"] == report["scores"]["sgc"]["successes"]
                    and all(row[key] == report["counts"][key] for key in (
                        "native_dispatches_before", "native_dispatches_after", "avoided_native_dispatches"
                    )), "Fixed actor results differ from the frozen aggregate")
            cache.append({
                **{key: report[key] for key in ("model", "split", "native_grades_audited",
                                               "results_sha256", "counts", *EQUIVALENCE)},
                "scores": {key: report["scores"][key] for key in ("tgc", "sgc")},
                "split_sha256": split_digest,
                "audit_sha256": sha256(report_path.read_bytes()).hexdigest(),
                "settings": {key: run[key] for key in SETTINGS},
            })

    if fresh is not None:
        for split in ("test_normal", "test_challenge"):
            case = fresh / split
            report_path = case / "paired-audit.json"
            report = read(report_path)
            modes = ("commit-page-check-history", "commit-page-check-receipt")
            require(report["study"] == "fresh_page_review" and report["model"] == "qwen3.5-4b"
                    and report["split"] == split and all(
                        (case / f"{mode}.exit").read_text().strip() == "0" for mode in modes
                    ), "Incomplete fresh review pair")
            agreement = report["first_review_agreement"]
            pair = audited_pair(
                "fresh_page_review", "qwen3.5-4b", split, report_path, data,
                tuple(case / mode for mode in modes), modes, "paired_receipt_over_history",
                SPLITS[split][0] - agreement.get("neither_reviewed", {}).get("tasks", 0),
            )
            pair["first_review_agreement"] = agreement
            live.append(pair)

    return {
        "format": "appworld-runtime-v1",
        "engine": "AppWorld 0.1.3.post1",
        "frozen_sha256": staged,
        "live": live,
        "fixed_actor_cache": cache,
    }


def stage_additional_checkpoints(archive, files):
    campaign = archive / "egab-appworld-small-models-20261120.4lj7thQ0"
    verified = campaign / "verified-evidence"
    counts_path = verified / "audit-counts.json"
    counts_bytes = counts_path.read_bytes()
    require(counts_bytes == (ROOT / "paper/results/appworld-additional-small-models-20261121.json").read_bytes(),
            "The extra checkpoint results differ from the verified archive")
    counts = json.loads(counts_bytes)
    rows = {(row["model"], row["split"]): row for row in counts["rows"]}
    require(len(counts["rows"]) == len(rows) == 12 and not counts["pending"] and not counts["preview"]
            and counts["native_grades_audited"] == 4 * 4 * sum(count for count, _ in SPLITS.values())
            and rows.keys() == {(model, split) for model in ADDITIONAL_MODELS for split in SPLITS},
            "The additional checkpoint grid is incomplete")
    pairs = set()
    for path in sorted((verified / "paired").glob("*.json")):
        paired = read(path)
        summary = summarize_pairs(paired)
        model, split, control = (paired[key] for key in ("model", "split", "control"))
        key = model, split, control
        row = rows[model, split]
        require(key not in pairs and paired["audit_sha256"] == row["audit_sha256"]
                and all(summary[metric][f"{role}_successes"] == row["arms"][paired[role]][metric]["successes"]
                        for role in ("control", "treatment") for metric in ("tgc", "sgc")),
                "The extra checkpoint paired and aggregate results differ")
        files[f"aggregate/paired/{path.name}"] = path.read_bytes()
        pairs.add(key)
    require(pairs == {(model, split, control) for model in ADDITIONAL_MODELS
                      for split in SPLITS if split != "dev" for control in PAGINATION_CONTRASTS},
            "Expected all 16 extra checkpoint held-out comparisons")
    files["aggregate/additional-checkpoints.json"] = counts_bytes
    files["paper/analysis/appworld_aggregate_pairs.py"] = (
        verified / "appworld_aggregate_pairs.py").read_bytes()
    for source in sorted((campaign / "frozen-ministral").glob("*.py")):
        files[f"frozen/ministral/{source.name}"] = source.read_bytes()
    files["frozen/ministral/appworld_chat.py"] = files["frozen/appworld_chat.py"]


def stage_response_templates(files):
    materialized = {}
    for name, content in list(files.items()):
        if not name.endswith(".py") or b"MEMBERSHIP_WRITES = {" not in content:
            continue
        tree = ast.parse(content)
        responses = next(ast.literal_eval(node.value) for node in tree.body
                         if isinstance(node, ast.Assign) and len(node.targets) == 1
                         and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "MEMBERSHIP_WRITES")
        require(responses.keys() == MESSAGE_HASHES.keys(), f"Unexpected AppWorld response table in {name}")
        template = content
        for endpoint, (_, _, accepted, duplicate) in responses.items():
            messages = (accepted, duplicate)
            require(tuple(sha256(value.encode()).hexdigest() for value in messages) == MESSAGE_HASHES[endpoint],
                    f"Response text differs from the official 0.1.3.post1 installation in {name}")
            for outcome, message in zip(("accepted", "duplicate"), messages, strict=True):
                literal = json.dumps(message).encode()
                require(template.count(literal) == 1, f"Expected one AppWorld response literal in {name}")
                template = template.replace(literal, json.dumps(marker(endpoint, outcome)).encode())
        del files[name]
        files[name + ".in"] = template
        materialized[name] = sha256(content).hexdigest()
    return materialized


def stage_smoke_fixture(files):
    name = "tests/smoke.py"
    original = b"from scripts import benchmark_appworld_agent as runner"
    require(files[name].count(original) == 1, "The base smoke fixture changed")
    files[name] = files[name].replace(original, (
        "from importlib.machinery import SourceFileLoader\n\n"
        'loader = SourceFileLoader("runtime_template", str(root / "scripts/benchmark_appworld_agent.py.in"))\n'
        "runtime_spec = spec_from_file_location(loader.name, loader.path, loader=loader)\n"
        "runner = module_from_spec(runtime_spec)\n"
        "runtime_spec.loader.exec_module(runner)"
    ).encode())
    for before, after in (
        (b'== ({target: 1}, "write")', b'== ({target: 1}, "write", 2)'),
        (b'== ({}, "write")', b'== ({}, "write", None)'),
    ):
        require(files[name].count(before) == 1, "The base follow-up fixture changed")
        files[name] = files[name].replace(before, after)


def write_zip(path, files):
    with ZipFile(path, "x", ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            member = ZipInfo(f"{PREFIX}/{name}")
            member.external_attr = 0o100644 << 16
            member.create_system = 3
            archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    path.with_suffix(".zip.sha256").write_text(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Root of the internal frozen runs")
    parser.add_argument("--base", type=Path, required=True, help="Checked combined reviewer supplement")
    parser.add_argument("--fresh", type=Path, help="Include the complete fresh Qwen3.5-4B campaign")
    parser.add_argument("--out", type=Path, required=True, help="New staging directory")
    args = parser.parse_args()
    files = base_files(args.base)
    stage_additional_checkpoints(args.archive, files)
    evidence = runtime_evidence(args.archive, files, args.fresh)
    summarize(evidence)
    evidence["materialized_sha256"] = stage_response_templates(files)
    stage_smoke_fixture(files)
    for name in evidence["frozen_sha256"].keys() & evidence["materialized_sha256"].keys():
        require(evidence["frozen_sha256"].pop(name) == evidence["materialized_sha256"][name],
                f"Wrong archived runner digest for {name}")
        template = name + ".in"
        evidence["frozen_sha256"][template] = sha256(files[template]).hexdigest()
    files[EVIDENCE] = (json.dumps(evidence, indent=2) + "\n").encode()
    files["aggregate/dev-first-read.json"] = (
        ROOT / "paper/results/appworld-dev-first-read-20261121.json").read_bytes()
    for name in ("REPRODUCE.md", "report_runtime.py", "materialize_runtime.py"):
        files[f"paper/acl-appworld/{name}"] = (ROOT / "paper/acl-appworld" / name).read_bytes()
    for name in ("appworld_agent_results.py", "appworld_cross_model_results.py",
                 "appworld_matched_page_review.py", "appworld_model_effect_figure.py"):
        files[f"paper/analysis/{name}"] = (ROOT / "paper/analysis" / name).read_bytes()
    for name in ("continue_appworld_replica_run.py", "resume_appworld_run.py"):
        files[f"scripts/{name}"] = (ROOT / "scripts" / name).read_bytes()
    files["README.md"] += (
        "\nThe [runtime evidence](aggregate/runtime.json) covers matched action recovery, "
        "the scope history and successor index control, and the fixed actor replay of "
        "the default cache. The reproduction guide includes a local report command for these comparisons. "
        "The [additional checkpoint audits](aggregate/additional-checkpoints.json) cover four "
        "further small models, with 16 more held-out comparisons in the paired evidence directory. "
        "The [Dev read diagnostic](aggregate/dev-first-read.json) counts the GET attempts "
        "through the first matching read after the shared checkpoint.\n"
    ).encode()
    if args.fresh is not None:
        files["README.md"] += (
            "\nThe runtime evidence also includes independently generated Qwen3.5-4B rollouts "
            "on both official test splits, with the generation seed held fixed.\n"
        ).encode()
    for name, data in files.items():
        require(NON_ANONYMOUS.search(name.encode()) is None and NON_ANONYMOUS.search(data) is None,
                f"Potential identity or protected task identifier in {name}")
    files["SHA256SUMS"] = manifest(files)
    args.out.mkdir(parents=False)
    software = {name: data for name, data in files.items() if not name.startswith("aggregate/")}
    aggregates = {name: data for name, data in files.items() if name.startswith("aggregate/")}
    for role, members in (("supplement", files), ("software", software), ("evidence", aggregates)):
        write_zip(args.out / f"{PREFIX}-{role}.zip", members)
    print(args.out)


if __name__ == "__main__":
    main()
