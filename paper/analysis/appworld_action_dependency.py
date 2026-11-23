#!/usr/bin/env python3
"""Count visible data paths to held actions on complete official AppWorld splits."""

import argparse
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

from appworld_agent_audit import audit_case
from appworld_agent_results import load_arm, load_split, read_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from benchmark_appworld_agent import (
    APP_WRITES, changes_page_state, commit_page_gaps, page_position, public_api_docs,
)


ARM = "commit-page-check-receipt"
UNKNOWN = frozenset({"unknown"})
OTHER_API = frozenset({"other_api"})
LITERAL = frozenset()
TECHNICAL_ARGS = {"access_token", "client", "raise_on_failure", "show", "track"}
PURE_FUNCTIONS = {
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "len", "list", "max",
    "min", "next", "print", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip",
}
PURE_METHODS = {
    "copy", "count", "endswith", "get", "index", "intersection", "items", "join", "keys",
    "lower", "replace", "split", "startswith", "strip", "union", "upper", "values",
}
MUTATORS = {"add", "append", "clear", "discard", "extend", "insert", "pop", "remove", "reverse",
            "setdefault", "sort", "update"}
CATEGORIES = ("visible_page_dependency", "literal_only", "other_data", "unsupported", "no_material_args")


@dataclass(frozen=True)
class PageRead:
    scope: tuple
    epoch: int
    turn: int


def scope_key(receipt, limit):
    return (receipt["app"], receipt["api"], receipt["path"], receipt["scope"], limit)


def names_in_target(target):
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(names_in_target(item) for item in target.elts))
    if isinstance(target, (ast.Attribute, ast.Subscript, ast.Starred)):
        return names_in_target(target.value)
    return set()


def affected_names(node):
    names = {item.id for item in ast.walk(node)
             if isinstance(item, ast.Name) and isinstance(item.ctx, (ast.Store, ast.Del))}
    for item in ast.walk(node):
        if isinstance(item, (ast.Attribute, ast.Subscript)) and isinstance(item.ctx, (ast.Store, ast.Del)):
            names.update(names_in_target(item))
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr in MUTATORS:
            names.update(names_in_target(item.func.value))
        if isinstance(item, ast.alias):
            names.add(item.asname or item.name.split(".")[0])
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(item.name)
    return names


class Cell:
    """Track lexical data flow through the common forms in these archived Python cells."""

    def __init__(self, tree, docs, receipts, turn, epoch):
        self.tree = tree
        call_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
        direct_calls = [node for node in call_nodes if isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Attribute)
                        and isinstance(node.func.value.value, ast.Name)
                        and node.func.value.value.id == "apis"]
        self.calls = {node: (node.func.value.attr, node.func.attr) for node in direct_calls}
        frequencies = Counter(self.calls.values())
        observed = defaultdict(list)
        for receipt in receipts:
            endpoint = receipt.get("app"), receipt.get("api")
            if changes_page_state(receipt["method"], endpoint, docs):
                epoch += 1
            observed[endpoint].append((receipt, epoch))
        self.epoch = epoch
        self.reads = {}
        self.action_args = {}
        for node, endpoint in self.calls.items():
            definition = docs.get(endpoint, {})
            if endpoint == ("supervisor", "complete_task"):
                values = [arg.value for arg in node.keywords if arg.arg in ("answer", None)]
                self.action_args[node] = node.args + values
            elif (endpoint[0] not in {"api_docs", "supervisor"}
                  and endpoint[1] not in {"login", "logout"}
                  and definition.get("method") in APP_WRITES):
                self.action_args[node] = node.args + [arg.value for arg in node.keywords
                                                       if arg.arg not in TECHNICAL_ARGS]
            if frequencies[endpoint] != 1 or len(observed[endpoint]) != 1:
                continue
            receipt, read_epoch = observed[endpoint][0]
            if (receipt.get("status") == 200 and "list_length" in receipt and "scope" in receipt
                    and not changes_page_state(receipt["method"], endpoint, docs)):
                position = page_position(receipt, docs)
                if position is not None:
                    self.reads[node] = PageRead(scope_key(receipt, position[1]), read_epoch, turn)
        self.actions = {}

    def expression(self, node, env, control=LITERAL):
        if node is None or isinstance(node, ast.Constant):
            return LITERAL
        if isinstance(node, ast.Name):
            return env.get(node.id, UNKNOWN)
        if isinstance(node, ast.Call):
            args = node.args + [item.value for item in node.keywords]
            dependencies = frozenset().union(*(self.expression(item, env, control) for item in args))
            if node in self.action_args:
                values = self.action_args[node]
                self.actions[node] = (frozenset().union(*(self.expression(item, env, control)
                                                         for item in values)) | control if values else None)
            if node in self.reads:
                return frozenset({self.reads[node]})
            if node in self.calls:
                return (OTHER_API if args or node not in self.action_args else UNKNOWN) | dependencies
            if isinstance(node.func, ast.Name) and node.func.id in PURE_FUNCTIONS and node.func.id not in env:
                return dependencies
            if isinstance(node.func, ast.Attribute):
                receiver = self.expression(node.func.value, env, control)
                if node.func.attr in PURE_METHODS:
                    return receiver | dependencies
                if node.func.attr in MUTATORS and isinstance(node.func.value, ast.Name):
                    env[node.func.value.id] = receiver | dependencies | control
            return UNKNOWN
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            local = env.copy()
            dependencies = LITERAL
            for clause in node.generators:
                source = self.expression(clause.iter, local, control)
                local.update(dict.fromkeys(names_in_target(clause.target), source))
                dependencies |= source | frozenset().union(*(self.expression(item, local, control)
                                                              for item in clause.ifs))
            values = (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
            return dependencies | frozenset().union(*(self.expression(item, local, control) for item in values))
        if isinstance(node, (ast.BinOp, ast.BoolOp, ast.Compare, ast.Dict, ast.FormattedValue, ast.IfExp,
                             ast.JoinedStr, ast.List, ast.Set, ast.Slice, ast.Starred, ast.Subscript,
                             ast.Tuple, ast.UnaryOp)):
            return frozenset().union(*(self.expression(item, env, control) for item in ast.iter_child_nodes(node)
                                        if isinstance(item, (ast.expr, ast.Slice))))
        return UNKNOWN

    def block(self, statements, env, retained, control=LITERAL):
        for node in statements:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = self.expression(node.value, env, control)
                direct = self.reads.get(node.value)
                if isinstance(node.value, ast.Name):
                    direct = retained.get(node.value.id)
                for target in node.targets if isinstance(node, ast.Assign) else (node.target,):
                    for name in names_in_target(target):
                        if isinstance(target, ast.Name):
                            env[name] = value | control
                            if direct is not None:
                                retained[name] = direct
                                continue
                        else:
                            env[name] = env.get(name, UNKNOWN) | value | control | UNKNOWN
                        retained.pop(name, None)
            elif isinstance(node, ast.AugAssign):
                value = self.expression(node.value, env, control)
                for name in names_in_target(node.target):
                    env[name] = env.get(name, UNKNOWN) | value | control
                    retained.pop(name, None)
            elif isinstance(node, ast.Expr):
                self.expression(node.value, env, control)
                for name in affected_names(node):
                    retained.pop(name, None)
            elif isinstance(node, (ast.If, ast.For, ast.While)):
                local, local_retained = env.copy(), retained.copy()
                if isinstance(node, ast.For):
                    qualifier = self.expression(node.iter, env, control)
                    for name in names_in_target(node.target):
                        local[name] = qualifier
                        local_retained.pop(name, None)
                else:
                    qualifier = self.expression(node.test, env, control)
                self.block(node.body, local, local_retained, control | qualifier)
                self.block(node.orelse, env, retained, control | qualifier)
                for name in env.keys() | local.keys():
                    env[name] = env.get(name, UNKNOWN) | local.get(name, UNKNOWN)
                    if name in retained and retained[name] != local_retained.get(name):
                        retained.pop(name)
            else:
                # Runtime errors, imports, custom functions and opaque code cannot
                # establish a supported derivation or keep an old binding alive.
                for name in affected_names(node):
                    env[name] = UNKNOWN
                    retained.pop(name, None)


def action_dependencies(cell, env, retained):
    cell.actions.clear()
    cell.block(cell.tree.body, env.copy(), retained.copy())
    return frozenset().union(*(cell.actions.get(node, UNKNOWN) or LITERAL for node in cell.action_args))


def classify(cell, env, retained, gaps, turn):
    dependencies = action_dependencies(cell, env, retained)
    gap_sources = {source for source in dependencies
                   if isinstance(source, PageRead) and source.scope in gaps and source.turn < turn}
    if gap_sources:
        current = {source for source in gap_sources if source.epoch == cell.epoch}
        bound = current & set(retained.values())
        immediate = False
        if bound:
            # Remove upstream derivations while keeping direct response bindings.
            # This isolates visible dependencies that can be evaluated in this cell.
            direct_env = {name: frozenset({retained[name]}) if name in retained else UNKNOWN for name in env}
            immediate = bool(bound & action_dependencies(cell, direct_env, retained))
        return "visible_page_dependency", (bool(current), bool(bound), immediate)
    if not cell.action_args:
        category = "unsupported"
    elif all(node in cell.actions and cell.actions[node] is None for node in cell.action_args):
        category = "no_material_args"
    elif not dependencies:
        category = "literal_only"
    elif dependencies & UNKNOWN:
        category = "unsupported"
    else:
        category = "other_data"
    return category, (False, False, False)


def audit_arm(data, run_path, docs, split="dev"):
    task_ids, scenarios, split_digest = load_split(data / "datasets" / f"{split}.txt")
    run = read_json(run_path / "run.json")
    grades = load_arm(run_path, ARM, task_ids, split, split_digest)
    if (run["task_ids"] != task_ids or grades.keys() != set(task_ids)
            or run["data_version"] != (data / "version.txt").read_text().strip()
            or run["review_on_page_gap"] is not True or run.get("smoke") or run.get("task_id")
            or {p.parent.name for p in run_path.glob("*/score.json")} != set(task_ids)
            or any("error" in row for row in grades.values())):
        raise ValueError(f"Expected a complete native {split} run at {run_path}")

    counts = Counter(dict.fromkeys(CATEGORIES, 0))
    first_counts = counts.copy()
    stages = defaultdict(Counter)
    levels = ("current_epoch_dependency", "current_epoch_dependency_and_retained_direct_response",
              "current_epoch_dependency_through_direct_response_in_proposal")
    level_counts = Counter(dict.fromkeys(levels, 0))
    first_level_counts = level_counts.copy()
    tasks_by_level = {level: set() for level in levels}
    dependent_tasks = set()
    for task_id in task_ids:
        env, retained, receipts = {}, {}, []
        epoch, first = 0, True
        for turn, step in enumerate(audit_case(run_path / task_id, grades[task_id]), start=1):
            try:
                tree = ast.parse(step["code"])
            except SyntaxError:
                if step.get("pending"):
                    raise ValueError("Held proposal cannot be parsed")
                tree = ast.parse("")
            calls = step["api_calls"]
            cell = Cell(tree, docs, calls, turn, epoch)
            if step.get("pending"):
                if calls:
                    raise ValueError("This audit expects receipt-only reviews")
                gaps = {scope_key({**page, "scope": page["scope_digest"]}, page["limit"])
                        for page in commit_page_gaps(receipts, docs,
                                                     merge_page_sizes=run.get("merge_page_sizes", False))}
                if not gaps:
                    raise ValueError("No receipt gap at held proposal")
                category, coverage = classify(cell, env, retained, gaps, turn)
                counts[category] += 1
                stages[step["checkpoint"]][category] += 1
                for level, covered in zip(levels, coverage):
                    if covered:
                        level_counts[level] += 1
                        tasks_by_level[level].add(task_id)
                        if first:
                            first_level_counts[level] += 1
                if first:
                    first_counts[category] += 1
                    first = False
                if category == "visible_page_dependency":
                    dependent_tasks.add(task_id)
            elif step.get("observation", "").startswith("Execution failed."):
                for name in affected_names(tree):
                    env[name] = UNKNOWN
                    retained.pop(name, None)
            else:
                cell.block(tree.body, env, retained)
            epoch = cell.epoch
            receipts.extend(calls)
        if first == grades[task_id]["reviewed"]:
            raise ValueError("Review flag differs from trajectory")
    return {
        "model": run["model"],
        "tasks": len(task_ids),
        "scenarios": len(scenarios),
        "native_passes": sum(row["success"] for row in grades.values()),
        "native_grades_audited": len(grades),
        "held_proposals": sum(counts.values()),
        "proposals_by_category": counts,
        "proposals_by_stage": dict(stages),
        "episodes_with_hold": sum(first_counts.values()),
        "first_proposal_by_category": first_counts,
        "episodes_with_visible_page_dependency": len(dependent_tasks),
        "proposals_by_coverage_level": level_counts,
        "episodes_by_coverage_level": {level: len(tasks) for level, tasks in tasks_by_level.items()},
        "first_proposals_by_coverage_level": first_level_counts,
        "results_sha256": sha256((run_path / "results.json").read_bytes()).hexdigest(),
        "run": str(run_path),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path, action="append")
    parser.add_argument("--split", choices=("dev", "test_normal", "test_challenge"), default="dev")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    docs = public_api_docs(args.data)
    report = {
        "split": args.split,
        "scope": "Static diagnostic of archived receipt-only trajectories.",
        "categories": {
            "visible_page_dependency": "Recognized code path to a prior successful list GET matching a reported gap.",
            "literal_only": "All material arguments trace to constants or supported local computations on constants.",
            "other_data": "Visible path to an API result or a list from a scope outside the reported gaps.",
            "unsupported": "A material value, action binding, or control construct could not be resolved.",
            "no_material_args": "Submission without an answer or another material application write argument.",
        },
        "current_epoch": "The responses share the same native state epoch as the held proposal.",
        "retained_direct_response": "A simple name still refers to the matched response by direct assignment or alias.",
        "direct_response_in_proposal": "The visible path from named response to material argument stays inside the held cell.",
        "limits": [
            "Dependencies are lexical candidates and may follow conditional code or values that ignore added rows.",
            "Copied literals and unknown functions break traceable data paths.",
            "Each matched list response requires one syntactic call and one native receipt for that endpoint in a cell.",
            "Failed cells invalidate the bindings they could have modified. Loops and branches merge possible flows.",
            "Authentication, technical API options and completion status are excluded as action arguments.",
        ],
        "runs": [audit_arm(args.data, run, docs, args.split) for run in args.run],
    }
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
