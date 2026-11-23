"""Verify the matched native AppWorld runs and summarize next-read choices."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_results import compare, load_arm, load_split, read_json, summarize


POLICIES = ("direct", "effect", "information")
MODE = "commit-page-check-receipt"
MARKERS = {"from_reference", "from_model_replay"}
AUTH_NAMES = {"login", "logout"}
WRITES = {"post", "put", "patch", "delete"}
SETTINGS = ("split_sha256", "data_version", "image", "model", "seed", "thinking", "driver_sha256",
            "next_read_sha256", "steps", "apis", "step_apis", "output_tokens", "jobs", "api_base",
            "task_ids", "prompt_sha256", "reference")


def read_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def normalized(trace):
    return [{k: v for k, v in row.items() if k not in MARKERS} for row in trace]


def intervention(trace):
    positions = [i for i, step in enumerate(trace) if "next_read" in step]
    if len(positions) > 1:
        raise ValueError("More than one next-read decision in a single episode")
    return positions[0] if positions else None


def accepted(call):
    return 200 <= (call.get("status") or 0) < 300


def attempted_effect(call):
    endpoint = call["app"], call["api"]
    return (endpoint == ("supervisor", "complete_task")
            or (call["method"] in WRITES and endpoint[0] not in {"api_docs", "supervisor", "admin"}
                and endpoint[1] not in AUTH_NAMES))


def inspect(case, row, config):
    native = read_json(case / "score.json")
    if (row != read_json(case / "summary.json") or any(row[k] != native[k] for k in native)
            or native["success"] != (native["tests"] == native["tests_passed"] > 0)):
        raise ValueError(f"Native score or summary differs in {case}")
    trace = read_lines(case / "trajectory.jsonl")
    index = intervention(trace)
    events = [step["next_read"] for step in trace if "next_read" in step]
    call_rows = [(i, call) for i, step in enumerate(trace) for call in step["api_calls"]]
    if (row["complete"] != trace[-1]["complete"] or row["model_calls"] != len(trace) + len(events)
            or row["model_calls"] > config["steps"] or row["api_calls"] != len(call_rows)
            or row["api_calls"] > config["apis"]):
        raise ValueError(f"Episode budget could not be reconciled in {case}")
    for key in ("prompt_tokens", "completion_tokens"):
        if row[key] != sum(item["usage"][key] for item in [*trace, *events]):
            raise ValueError(f"Model token counts differ in {case}")
    native_path = case / "experiments/outputs/run/tasks" / case.name / "logs/api_calls.jsonl"
    receipts = [(i, call) for i, call in call_rows if call.get("exception") != "NumRequestsLimitError"]
    native_calls = read_lines(native_path)
    if [(c["method"], c["path"]) for _, c in receipts] != [(c["method"], c["url"]) for c in native_calls]:
        raise ValueError(f"Request log differs in {case}")
    metrics = {"native_api_dispatches": len(native_calls)}
    if index is None:
        return trace, None, metrics
    step = trace[index]
    event = events[0]
    choice = event["choice"]
    candidates = {c["index"]: c for c in event["candidates"]}
    continued = event.get("continued_queries", [])
    candidate_requests = [{key: c[key] for key in ("app", "api", "arguments")}
                          for c in candidates.values()]
    requests = step["api_calls"]
    alternative = config.get("next_read_alternative")
    bound_choice, bound_request = None, None
    if alternative and alternative < len(candidates):
        expected_choice = list(candidates)[alternative]
    elif config["next_read_policy"] == "bound":
        bound_choice, bound_request = next(((i, r) for i, r in enumerate(continued, 2)
                                            if r not in candidate_requests), (None, None))
        expected_choice = event["top_indices"]["direct"] if bound_request is None else bound_choice
    else:
        policy = "direct" if alternative else config["next_read_policy"]
        expected_choice = event["top_indices"][policy]
    if (not step["pending"] or len(requests) > 1 or choice != expected_choice
            or (choice is None and (candidates or requests))):
        raise ValueError(f"Unexpected decision or request count in {case}")
    if choice is not None and requests:
        call = requests[0]
        expected = bound_request if bound_request is not None else candidates[choice]
        if call["method"] != "get" or any(call[k] != expected[k] for k in ("app", "api")):
            raise ValueError(f"The policy issued a different read in {case}")
        if bound_request is not None:
            dispatched = [native for (i, _), native in zip(receipts, native_calls) if i == index]
            if (len(dispatched) != 1 or not isinstance(dispatched[0]["data"], dict)
                    or not all(dispatched[0]["data"].get(k) == v
                               for k, v in bound_request["arguments"].items())):
                raise ValueError(f"The dispatched bound read has different arguments in {case}")
    signatures = []
    for (i, call), native_call in zip(receipts, native_calls):
        if i > index and attempted_effect(call):
            params = native_call["data"] or {}
            if isinstance(params, dict):
                params = {k: v for k, v in params.items() if k != "access_token"}
            signature = (call["app"], call["api"], params)
            signatures.append(sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest())
    metrics.update({
        "selected": choice, "valid_candidates": len(candidates),
        "bound_candidates_offered": len(continued),
        "bound_candidates_valid": sum(i >= 2 for i in candidates),
        "bound_candidates_reproposed": sum(
            any(c["index"] < 2 and request == r for c, request in zip(candidates.values(), candidate_requests))
            for r in continued
        ),
        "bound_override": bound_request is not None,
        "bound_candidates_selected": int(bool(continued) and choice is not None and choice >= 2),
        "read_dispatched": bool(requests), "read_succeeded": any(map(accepted, requests)),
        "known_http_status": requests[0].get("status") if requests else None,
        "first_subsequent_effect": signatures[0] if signatures else None,
        "positive_effect_score": any(c["separated_effect_pairs"] > 0 for c in candidates.values()),
        "different_effect_scores": len({c["separated_effect_pairs"] for c in candidates.values()}) > 1,
        "tied_top_effect_score": bool(len(candidates) > 1 and sum(
            c["separated_effect_pairs"] == candidates[event["top_indices"]["effect"]]["separated_effect_pairs"]
            for c in candidates.values()
        ) > 1),
    })
    return trace, index, metrics


def require_match(direct, compared, choice_point, case):
    left, right = normalized(direct), normalized(compared)
    if choice_point is None:
        if left != right:
            raise ValueError(f"The continuation with no intervention differs in {case}")
        return
    if left[:choice_point] != right[:choice_point]:
        first = next(i for i, (a, b) in enumerate(zip(left, right)) if a != b)
        raise ValueError(f"Shared prefix differs at step {first + 1} in {case}")
    pending_keys = ("step", "response", "code", "usage", "finish_reason")
    base, other = left[choice_point], right[choice_point]
    if any(base[k] != other[k] for k in pending_keys):
        raise ValueError(f"Pending proposal differs in {case}")
    event_base, event_other = (dict(row["next_read"]) for row in (base, other))
    same_read = event_base.pop("choice") == event_other.pop("choice")
    if event_base != event_other:
        raise ValueError(f"Candidate slates differ in {case}")
    if same_read and (base["api_calls"] != other["api_calls"]
                      or base["observation"] != other["observation"] or left[choice_point + 1:] != right[choice_point + 1:]):
        raise ValueError(f"Identical read led to a different replay in {case}")


def summarize_run(args):
    task_ids, scenarios, split_digest = load_split(args.data / "datasets" / f"{args.split}.txt")
    split_root = args.run / args.split
    arms = list(POLICIES)
    if args.bound:
        arms.append("bound")
    alternatives = [f"alternative-{position}" for position in range(1, args.alternatives + 1)]
    arms.extend(alternatives)
    directories = {policy: split_root / policy for policy in arms}
    runs = {arm: read_json(path / "run.json") for arm, path in directories.items()}
    rows = {arm: load_arm(path, MODE, task_ids, args.split, split_digest) for arm, path in directories.items()}
    for arm in arms:
        alternate = int(arm.rsplit("-", 1)[-1]) if arm.startswith("alternative-") else None
        policy = "effect" if alternate else arm
        settings = [key for key in SETTINGS if not ((alternate or arm == "bound") and key == "driver_sha256")]
        if (runs[arm]["next_read_policy"] != policy or runs[arm]["task_ids"] != task_ids
                or runs[arm].get("next_read_alternative") != alternate
                or any(runs[arm][key] != runs["direct"][key] for key in settings)
                or set(rows[arm]) != set(task_ids) or any("error" in row for row in rows[arm].values())
                or (arm != "direct" and Path(runs[arm]["model_replay"]) != directories["direct"])):
            raise ValueError(f"Unmatched or incomplete official evaluation for {arm}")
    details = {}
    counts = {arm: Counter() for arm in arms}
    differences = {}
    shared_alternative_reads = []
    differing_shared_observations = []
    differing_shared_scores = []
    information_with_shared_rollouts = {}
    exhaustive = Counter()
    recovered = []
    for task_id in task_ids:
        checked = {arm: inspect(path / task_id, rows[arm][task_id], runs[arm])
                   for arm, path in directories.items()}
        direct, point, primary = checked["direct"]
        details[task_id] = {}
        for arm, (trace, index, stats) in checked.items():
            if index != point:
                raise ValueError(f"Different choice points in {arm}/{task_id}")
            if arm != "direct":
                require_match(direct, trace, index, f"{arm}/{task_id}")
                changed = stats.get("selected") != primary.get("selected")
                counts[arm]["different_read_than_direct"] += changed
                counts[arm]["different_read_on_direct_failure"] += changed and not rows["direct"][task_id]["success"]
                counts[arm]["changed_first_effect"] += (
                    changed and stats["first_subsequent_effect"] != primary["first_subsequent_effect"]
                )
            counts[arm]["native_api_dispatches"] += stats["native_api_dispatches"]
            if point is not None:
                counts[arm].update({
                    "choice_points": 1, "at_least_one_candidate": int(stats["valid_candidates"] >= 1),
                    "at_least_two_candidates": int(stats["valid_candidates"] >= 2),
                    "at_least_two_on_direct_failure": int(
                        stats["valid_candidates"] >= 2 and not rows["direct"][task_id]["success"]
                    ),
                    "with_bound_candidates": int(stats["bound_candidates_offered"] > 0),
                    "with_valid_bound_candidates": int(stats["bound_candidates_valid"] > 0),
                    "with_reproposed_bound_candidates": int(stats["bound_candidates_reproposed"] > 0),
                    "bound_override": int(stats["bound_override"]),
                    "bound_read_selected": stats["bound_candidates_selected"],
                    "positive_effect_score": int(stats["positive_effect_score"]),
                    "different_effect_scores": int(stats["different_effect_scores"]),
                    "tied_top_effect_score": int(stats["tied_top_effect_score"]),
                    "read_dispatched": int(stats["read_dispatched"]), "read_succeeded": int(stats["read_succeeded"]),
                })
            details[task_id][arm] = stats | {"passed": rows[arm][task_id]["success"]}
        effect, information = (details[task_id][arm] for arm in ("effect", "information"))
        same_read = effect.get("selected") == information.get("selected")
        # For an agreed query, share the effect arm's outcome instead of comparing
        # two independently generated continuations after the same API response.
        information_with_shared_rollouts[task_id] = rows["effect" if same_read else "information"][task_id]
        if same_read:
            if effect["passed"] != information["passed"]:
                differing_shared_scores.append(task_id)
            if effect.get("selected") != primary.get("selected"):
                shared_alternative_reads.append(task_id)
                if checked["effect"][0][point]["observation"] != checked["information"][0][point]["observation"]:
                    differing_shared_observations.append(task_id)
        if point is not None:
            choices = direct[point]["next_read"]["top_indices"]
            if len(set(choices.values())) > 1:
                differences[task_id] = choices
        if args.alternatives:
            diagnostics = [details[task_id]["direct"]]
            diagnostics.extend(details[task_id][arm] for arm in alternatives)
            if point is not None:
                candidates = {row["index"] for row in direct[point]["next_read"]["candidates"]}
                attempted = {row["selected"] for row in diagnostics if row["selected"] is not None}
                if candidates != attempted:
                    raise ValueError(f"An alternative read did not run in {task_id}")
                exhaustive["additional_candidate_continuations"] += max(0, len(candidates) - 1)
            exhaustive["best_observed_candidate_passes"] += any(d["passed"] for d in diagnostics)
            if not diagnostics[0]["passed"] and any(d["passed"] for d in diagnostics[1:]):
                recovered.append(task_id)
    return {
        "split": args.split, "native_grades_checked": len(task_ids) * len(arms),
        "split_sha256": split_digest, "counts": {arm: dict(n) for arm, n in counts.items()},
        "summary": {arm: summarize(m, task_ids, scenarios)[0] for arm, m in rows.items()},
        "paired": {f"{a}_vs_{b}": compare(rows[a], rows[b], scenarios, 10000, 20261122)
                   for a, b in (("effect", "direct"), ("effect", "information"), ("information", "direct"))},
        "effect_vs_information_sharing_agreed_rollouts": {
            "different_reads": sum(v["effect"] != v["information"] for v in differences.values()),
            "shared_alternative_reads": shared_alternative_reads,
            "different_observations_on_shared_alternative": differing_shared_observations,
            "different_scores_on_shared_read": differing_shared_scores,
            "paired": compare(rows["effect"], information_with_shared_rollouts, scenarios, 10000, 20261122),
        },
        **({"bound_vs_direct": compare(rows["bound"], rows["direct"], scenarios, 10000, 20261122)}
           if args.bound else {}),
        "different_choices": differences, "episodes": details,
        **({"exhaustive_alternatives": dict(exhaustive) | {"recovered_over_direct": recovered}}
           if args.alternatives else {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--split", default="dev", choices=("dev", "test_normal", "test_challenge"))
    parser.add_argument("--alternatives", type=int, nargs="?", const=3, default=0, choices=(1, 2, 3),
                        help="Audit this many alternative arms and require coverage of every valid read")
    parser.add_argument("--bound", action="store_true", help="Audit the bound candidate diagnostic")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(summarize_run(args), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
