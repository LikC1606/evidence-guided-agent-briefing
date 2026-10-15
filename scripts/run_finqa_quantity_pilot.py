#!/usr/bin/env python3
"""A four-question FinQA quantity pilot with a frozen baseline ceiling gate."""
from __future__ import annotations

import argparse
import ast
import collections
from decimal import Decimal, localcontext
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

from run_penguins_prior_pilot import config, write_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/dataset-scout-20261009/finqa-dev-api.json"
OUTPUT = ROOT / "artifacts/finqa-quantity-pilot-20261009"
PROTOCOL = ROOT / "docs/finqa-quantity-pilot-protocol-20261009.md"
SELECTION = ((16, "C/2010/page_223.pdf-3"), (119, "ETR/2008/page_355.pdf-2"),
             (224, "CDNS/2018/page_31.pdf-2"), (370, "C/2008/page_102.pdf-1"))
SYSTEM = (
    'Answer the financial question using only the supplied report text and table. '
    'Return exactly one JSON object {"expression": "arithmetic expression"}. '
    'Use numerical literals, parentheses and only +, -, *, /; do not use names, functions or code. '
    'Include the arithmetic calculation rather than only an already calculated answer. '
    'The harness evaluates the expression. Express percentages on the 0-100 scale '
    'and ratios as decimal numbers. Do not round intermediate values. '
    'Do not include explanations or additional JSON properties.'
)
QUANTITY = """Reusable definitions of requested quantities:
Before returning the expression, identify which quantity the question requests.
1. A difference of amounts is subtraction, retaining the measurement unit and the stated comparison direction. A count of occurrences answers how many events, not how large an amount is.
2. A ratio of one amount to another divides the first by the second. A percentage share divides the part by the stated whole and multiplies by one hundred.
3. Relative change from an initial value to a final value subtracts the initial from the final, then divides by the initial. Percentage change multiplies this relative change by one hundred.
4. A difference between two percentage returns compares the two returns in percentage points; it is not a relative change between their final amounts.
Return only the required JSON object."""
FORMAT = """Reusable checks of response formatting:
Before returning the expression, check that the response follows the required format.
1. Write one JSON object containing the expression property exactly once, with a string as its value. Make sure the property name and string value both use double quotation marks.
2. Keep all arithmetic inside that string. Include no variables, function calls, executable statements, imports, or additional properties anywhere in the response.
3. Check that braces and parentheses are balanced. Use only the allowed arithmetic characters, numerical literals and whitespace within the expression, and make sure JSON quotation marks are correctly escaped.
4. Place no Markdown headings, code fences, bullet lists, explanatory prose, alternative responses or comments before or after the object. Review the complete response once for any accidental extra text.
Return only the required JSON object."""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def cell_number(value):
    value = str(value).strip().replace("$", "").replace(",", "").strip()
    return Decimal(value)


def source_program(program):
    results = []

    def operand(value):
        value = value.strip()
        if value.startswith("#"):
            return results[int(value[1:])]
        if value.startswith("const_"):
            return Decimal(value[6:].replace("_", "."))
        return Decimal(value.rstrip("%")) / (100 if value.endswith("%") else 1)

    steps = re.findall(r"(add|subtract|multiply|divide)\(([^(),]+),\s*([^(),]+)\)", program)
    if ", ".join(f"{op}({a}, {b})" for op, a, b in steps) != program:
        raise ValueError("Unsupported source program")
    with localcontext() as context:
        context.prec = 40
        for op, first, second in steps:
            a, b = operand(first), operand(second)
            if op == "add":
                value = a + b
            elif op == "subtract":
                value = a - b
            elif op == "multiply":
                value = a * b
            else:
                value = a / b
            results.append(value)
    return results[-1]


def independent_reference(row, index):
    table = row["table"]
    with localcontext() as context:
        context.prec = 40
        if index == 16:
            assert table[1][0] == "beginning balance" and table[8][0].startswith("balance at december 31 2010")
            initial = cell_number(table[1][2]) - cell_number(table[1][3])
            final = cell_number(table[8][2]) - cell_number(table[8][3])
            return 100 * (final - initial) / initial, "percentage_change", "(ending net carrying amount - beginning net carrying amount) / beginning net carrying amount * 100"
        if index == 119:
            assert table[1][0] == "2007 net revenue" and table[4][0] == "rider revenue" and table[7][0] == "2008 net revenue"
            delta = cell_number(table[7][1]) - cell_number(table[1][1])
            return 100 * cell_number(table[4][1]) / delta, "percentage_of_change", "rider revenue contribution / (2008 net revenue - 2007 net revenue) * 100"
        if index == 224:
            assert table[1][0] == "cadence design systems inc ." and table[2][0] == "nasdaq composite"
            first = (cell_number(table[1][-1]) - cell_number(table[1][1])) / cell_number(table[1][1])
            second = (cell_number(table[2][-1]) - cell_number(table[2][1])) / cell_number(table[2][1])
            return 100 * (first - second), "return_difference_percentage_points", "(Cadence cumulative return - Nasdaq cumulative return) * 100"
        assert index == 370 and table[1][0] == "tier 1 capital" and table[2][0] == "total capital ( tier 1 and tier 2 )"
        first = cell_number(table[2][1]) - cell_number(table[1][1])
        second = cell_number(table[2][2]) - cell_number(table[1][2])
        return first / second, "ratio", "2008 tier 2 capital / 2007 tier 2 capital, each derived as total capital minus tier 1"


def evaluate(expression):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 2000:
        return {"status": "delivery_failure"}
    try:
        tree = ast.parse(expression, mode="eval")
        nodes = list(ast.walk(tree))
        if len(nodes) > 150:
            raise ValueError("Too many expression nodes")

        def visit(node):
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                value = float(node.value)
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                first, second = visit(node.left), visit(node.right)
                if isinstance(node.op, ast.Add):
                    value = first + second
                elif isinstance(node.op, ast.Sub):
                    value = first - second
                elif isinstance(node.op, ast.Mult):
                    value = first * second
                else:
                    value = first / second
            else:
                raise ValueError("Disallowed expression")
            if not math.isfinite(value) or abs(value) > 1e15:
                raise ValueError("Out-of-range expression")
            return value

        value = visit(tree.body)
        if not any(isinstance(node, ast.BinOp) for node in nodes):
            return {"status": "delivery_failure", "reason": "calculation_required"}
        return {"status": "executed", "value": value}
    except (ValueError, SyntaxError, OverflowError, ZeroDivisionError, RecursionError) as error:
        return {"status": "expression_failure", "error": str(error)[:200]}


def parse_reply(text):
    try:
        body = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return None
    return body["expression"] if isinstance(body, dict) and set(body) == {"expression"} and isinstance(body["expression"], str) else None


def prepare(output, model):
    rows = json.loads(SOURCE.read_text())
    tasks = []
    assert not list((ROOT / "artifacts").glob("finqa-quantity-*/results.json")), "Use a new protocol for any previously run FinQA tasks"
    for index, item_id in SELECTION:
        row = rows[index]
        assert row["id"] == item_id
        expected, kind, independent_formula = independent_reference(row, index)
        program_value = source_program(row["qa"]["program"])
        assert abs(program_value - Decimal(str(row["qa"]["exe_ans"]))) <= Decimal("0.0000050001")
        source_scale = 1 if kind == "ratio" else 100
        assert abs(program_value * source_scale - expected) < Decimal("1e-25")
        tasks.append({"task_id": f"F{index}", "source_index": index, "source_id": item_id,
                      "question": row["qa"]["question"], "kind": kind, "expected": float(expected),
                      "expected_decimal": str(expected), "independent_formula": independent_formula,
                      "source_program": row["qa"]["program"], "source_exe_ans": row["qa"]["exe_ans"],
                      "source_answer": row["qa"]["answer"], "source_to_output_scale": source_scale,
                      "independently_checked": True, "pre_text": row["pre_text"], "table": row["table"], "post_text": row["post_text"]})
    cards = {"N": "", "Q": QUANTITY, "P": FORMAT}
    assert abs(len(QUANTITY.split()) - len(FORMAT.split())) <= 5
    cells, messages = [], {}
    # All baselines precede interventions; an all-correct baseline ends the run at four requests.
    for task in tasks:
        cells.append({"cell_id": f"{task['task_id']}-N", "task_id": task["task_id"], "arm": "N"})
    for index, task in enumerate(tasks):
        for arm in (("Q", "P") if index % 2 == 0 else ("P", "Q")):
            cells.append({"cell_id": f"{task['task_id']}-{arm}", "task_id": task["task_id"], "arm": arm})
    by_id = {t["task_id"]: t for t in tasks}
    for cell in cells:
        task = by_id[cell["task_id"]]
        prompt = "Financial report text before table:\n" + json.dumps(task["pre_text"], ensure_ascii=False)
        prompt += "\n\nReport table (header then rows):\n" + json.dumps(task["table"], ensure_ascii=False)
        prompt += "\n\nFinancial report text after table:\n" + json.dumps(task["post_text"], ensure_ascii=False)
        if cards[cell["arm"]]:
            prompt += "\n\n" + cards[cell["arm"]]
        prompt += "\n\nQuestion:\n" + task["question"]
        messages[cell["cell_id"]] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    configured, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or configured
    if base != "http://47.114.62.223/v1":
        raise SystemExit("Protocol requires the configured http://47.114.62.223/v1 endpoint")
    paths = [Path(__file__), PROTOCOL, SOURCE, ROOT / "scripts/run_penguins_prior_pilot.py", ROOT / "scripts/egab_llm_client.py"]
    manifest = {"cells": cells, "maximum_calls": 12, "minimum_calls": 4, "model": model, "base_url": base,
                "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1, "http_timeout_s": 90,
                "ceiling_gate": "Stop after four baseline cells if all are correct; otherwise run both frozen interventions on every task.",
                "primary_endpoint": "numeric_execution_accuracy_on_four_original_questions",
                "files_sha256": {str(p.relative_to(ROOT)): digest(p) for p in paths},
                "messages_sha256": text_hash(messages), "tasks_sha256": text_hash(tasks), "cards_sha256": text_hash(cards),
                "card_words": {arm: len(text.split()) for arm, text in cards.items()},
                "card_characters": {arm: len(text) for arm, text in cards.items()}}
    output.mkdir(parents=True, exist_ok=True)
    for name, body in (("tasks", tasks), ("cards", cards), ("messages", messages), ("manifest", manifest)):
        write_json(output / f"{name}.json", body)
    return manifest, tasks, messages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-root", type=Path, default=OUTPUT)
    parser.add_argument("--model", default="glm-flash")
    args = parser.parse_args()
    output = args.output_root.resolve()
    if (output / "manifest.json").exists():
        manifest, tasks, messages = [json.loads((output / f"{name}.json").read_text()) for name in ("manifest", "tasks", "messages")]
        assert manifest["model"] == args.model
        for name, value in manifest["files_sha256"].items():
            assert digest(ROOT / name) == value, f"Frozen file changed: {name}"
        for name in ("messages", "tasks", "cards"):
            assert text_hash(json.loads((output / f"{name}.json").read_text())) == manifest[f"{name}_sha256"]
    else:
        manifest, tasks, messages = prepare(output, args.model)
    if not args.run:
        print(json.dumps({"status": "prepared", "maximum_calls": 12, "minimum_calls": 4,
                          "card_words": manifest["card_words"], "reference_values": {t["task_id"]: t["expected"] for t in tasks}}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = manifest["base_url"].rstrip("/")
    by_id = {t["task_id"]: t for t in tasks}
    results, ceiling = [], False
    for index, cell in enumerate(manifest["cells"]):
        if index == 4 and all(r["correct"] for r in results):
            ceiling = True
            break
        path = output / f"{cell['cell_id']}.json"
        if path.exists():
            results.append(json.loads(path.read_text()))
            continue
        result = {**cell, "correct": False}
        started = output / f"{cell['cell_id']}.started.json"
        if started.exists():
            result.update(status="service_failure", reason="interrupted_started_cell_no_retry")
        else:
            write_json(started, {"started_at": time.time(), "cell_id": cell["cell_id"]})
            try:
                reply = llm.chat(messages[cell["cell_id"]], model=args.model, temperature=0, max_tokens=8192,
                                 timeout=90, retries=1, expand_on_length=False)
                expression = parse_reply(reply["text"])
                execution = evaluate(expression)
                correct = execution["status"] == "executed" and math.isclose(execution["value"], by_id[cell["task_id"]]["expected"], rel_tol=1e-9, abs_tol=1e-6)
                result.update(expression=expression, execution=execution, correct=correct, transport=reply)
                result["status"] = "correct" if correct else "wrong_result" if execution["status"] == "executed" else execution["status"]
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "status": result["status"], "value": result.get("execution", {}).get("value")}), flush=True)
    summary = {"maximum_calls": 12, "recorded_cells": len(results), "baseline_ceiling": ceiling,
               "decision": "stop_after_four_baseline_requests_at_ceiling" if ceiling else "stop_after_frozen_twelve_requests", "arms": {}}
    for arm in ("N", "Q", "P"):
        rows = [r for r in results if r["arm"] == arm]
        summary["arms"][arm] = {"correct": sum(r["correct"] for r in rows), "total": len(rows),
                                "statuses": dict(collections.Counter(r["status"] for r in rows)),
                                "usage": {field: sum(r.get("transport", {}).get(field, 0) for r in rows) for field in ("prompt_tokens", "completion_tokens")}}
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
