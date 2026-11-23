"""Run an agent-authored selection program, then apply its materialized calls."""

import ast
from hashlib import sha256
import json
import re


API_WRITES = {"POST", "PUT", "PATCH", "DELETE"}
READ_HELPERS = {"read", "rows"}
PLAN_HELPERS = READ_HELPERS | {"emit", "submit"}
BUILTINS = {
    fn.__name__: fn for fn in (abs, all, any, bool, dict, enumerate, float, int, len, list,
                              max, min, print, range, reversed, round, set, sorted, str, sum, tuple, zip)
}
METHODS = {"get", "items", "keys", "values", "append", "extend", "add", "update",
           "lower", "upper", "strip", "casefold", "startswith", "endswith", "split",
           "replace", "join", "count", "intersection", "union", "difference",
           "datetime", "date", "timedelta", "now", "today", "fromisoformat", "strptime", "strftime",
           "year", "month", "day", "days", "isoformat"}
DATE_MEMBERS = {"date", "datetime", "timedelta"}
NODES = (
    ast.Module, ast.Assign, ast.AugAssign, ast.Expr, ast.For, ast.If, ast.Pass,
    ast.Break, ast.Continue, ast.Constant, ast.Name, ast.Load, ast.Store,
    ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.operator,
    ast.unaryop, ast.boolop, ast.cmpop, ast.ListComp, ast.DictComp, ast.SetComp,
    ast.GeneratorExp, ast.comprehension, ast.Call, ast.keyword, ast.Attribute,
    ast.Lambda, ast.arguments, ast.arg, ast.JoinedStr, ast.FormattedValue,
    ast.FunctionDef, ast.Return, ast.ImportFrom, ast.Import, ast.alias,
)


def json_digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def import_plan_datetime(name, _globals=None, _locals=None, fromlist=(), level=0):
    if name != "datetime" or level or set(fromlist or ()) - DATE_MEMBERS:
        raise ValueError("The plan can only import datetime, date or timedelta from datetime")
    return __import__(name)


def compile_plan(source):
    tree = ast.parse(source)
    local_functions = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    reserved = PLAN_HELPERS | BUILTINS.keys()
    for node in ast.walk(tree):
        if not isinstance(node, NODES):
            raise ValueError(f"Unsupported plan syntax: {type(node).__name__}")
        if isinstance(node, ast.FunctionDef) and (
            node.decorator_list or node.name.startswith("_") or node.name in reserved
        ):
            raise ValueError("Define local helpers with ordinary names and no decorators")
        if isinstance(node, ast.ImportFrom) and (
            node.module != "datetime" or node.level or any(alias.name not in DATE_MEMBERS for alias in node.names)
        ) or isinstance(node, ast.Import) and any(alias.name != "datetime" for alias in node.names):
            raise ValueError("The plan can only import datetime, date or timedelta from datetime")
        if isinstance(node, ast.alias):
            binding = node.asname or node.name
            if binding.startswith("_") or binding in reserved:
                raise ValueError(f"Reserved name: {binding}")
        if isinstance(node, (ast.Name, ast.arg)):
            name = node.id if isinstance(node, ast.Name) else node.arg
            if name.startswith("_") or (
                name in reserved and (isinstance(node, ast.arg) or not isinstance(node.ctx, ast.Load))
            ):
                raise ValueError(f"Reserved name: {name}")
        if isinstance(node, ast.Attribute) and (node.attr not in METHODS or not isinstance(node.ctx, ast.Load)):
            raise ValueError(f"Unsupported plan method: {node.attr}")
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in reserved | local_functions | DATE_MEMBERS
            or isinstance(node.func, ast.Attribute) and node.func.attr in METHODS
        ):
            raise ValueError("Use read, rows, emit, submit, or a collection helper")
    if tree.body and isinstance(last := tree.body[-1], ast.Return):
        tree.body[-1] = ast.copy_location(ast.Expr(value=last.value) if last.value else ast.Pass(), last)
    return compile(tree, "<action plan>", "exec")


def maximum_page_size(parameter):
    # The pinned public signatures document the maximum as "<= N".
    for condition in parameter.get("constraints", ()):
        if match := re.search(r"<= (\d+)(?:\.\d+)?", condition):
            return min(20, int(match[1]))
    return parameter["default"]


class ActionPlan:
    """A read program with staged application writes and one optional submission."""

    def __init__(self, docs, request, readonly, authenticated, budget, *, read_limit, step_limit):
        self.docs = docs
        self.request = request
        self.readonly = readonly
        self.authenticated = authenticated
        self.budget = budget
        self.read_limit = read_limit
        self.step_limit = step_limit
        self.inputs = []
        self.calls = []
        self.cache = {}

    def _parameters(self, endpoint, arguments, *, managed=()):
        definition = self.docs.get(endpoint)
        if not definition or endpoint[1] in {"login", "logout"}:
            raise ValueError(f"Unknown or unavailable plan endpoint: {'.'.join(endpoint)}")
        parameters = {item["name"]: item for item in definition["parameters"]}
        allowed = parameters.keys() - {"access_token", *managed}
        unexpected = arguments.keys() - allowed
        if unexpected:
            raise ValueError(f"{'.'.join(endpoint)} does not take {', '.join(sorted(unexpected))} in a plan")
        missing = {name for name in allowed if parameters[name]["required"]} - arguments.keys()
        if missing:
            raise ValueError(f"{'.'.join(endpoint)} requires {', '.join(sorted(missing))}")
        return parameters

    def _dispatch(self, endpoint, arguments):
        if self.budget() <= 0:
            raise ValueError("Episode API budget exhausted")
        return self.request(endpoint, arguments)

    def _read(self, endpoint, arguments, *, take=None, collection=False):
        if not self.readonly(endpoint) or endpoint[0] == "api_docs" or endpoint == ("supervisor", "show_account_passwords"):
            raise ValueError(f"{'.'.join(endpoint)} is unavailable for plan reads")
        page_fields = {"page_index", "page_limit"}
        parameters = self._parameters(endpoint, arguments, managed=page_fields if collection else ())
        paginated = page_fields <= parameters.keys()
        if collection != paginated:
            raise ValueError(f"Use {'rows' if paginated else 'read'} for {'.'.join(endpoint)}")
        if take is not None and (type(take) is not int or take < 1):
            raise ValueError("take must be a positive integer")
        key = json_digest([endpoint, arguments, collection, take])
        if key in self.cache:
            return json.loads(self.cache[key])

        def next_response(params):
            if self.start_apis - self.budget() >= self.read_limit:
                raise ValueError("Plan exhausted its read budget before completing a collection")
            return self._dispatch(endpoint, params)

        pages = 0
        if collection:
            page_size = (parameters["page_limit"]["default"] if take is not None
                         else maximum_page_size(parameters["page_limit"]))
            result = []
            while True:
                page = next_response(arguments | {"page_index": pages, "page_limit": page_size})
                if not isinstance(page, list):
                    raise ValueError(f"{'.'.join(endpoint)} did not return a list")
                pages += 1
                result.extend(page)
                if len(page) < page_size or take is not None and len(result) >= take:
                    exhausted = len(page) < page_size
                    break
            if take is not None:
                result = result[:take]
        else:
            result = next_response(arguments)
            exhausted = None
        self.inputs.append({
            "endpoint": ".".join(endpoint), "arguments": arguments, "take": take,
            "pages": pages, "exhausted": exhausted, "value": result,
        })
        self.cache[key] = json.dumps(result, ensure_ascii=False, allow_nan=False)
        return json.loads(self.cache[key])

    def read(self, app, api, /, **arguments):
        return self._read((app, api), arguments)

    def rows(self, app, api, /, *, take=None, **arguments):
        return self._read((app, api), arguments, take=take, collection=True)

    def emit(self, app, api, /, **arguments):
        endpoint = (app, api)
        if app in {"api_docs", "supervisor"} or self.docs.get(endpoint, {}).get("method") not in API_WRITES:
            raise ValueError("emit requires a documented application write")
        self._parameters(endpoint, arguments)
        self._stage(endpoint, arguments)

    def submit(self, **arguments):
        if self.stage != "submit":
            raise ValueError("Finish from the actor after applying a write plan")
        if arguments.keys() - {"answer"}:
            raise ValueError("submit accepts only the requested answer")
        if "answer" in arguments and type(arguments["answer"]) not in (dict, float, int, str, list, bool):
            raise ValueError("Unsupported submitted answer")
        self._stage(("supervisor", "complete_task"), arguments)

    def _stage(self, endpoint, arguments):
        if self.calls and self.calls[-1][0] == ("supervisor", "complete_task"):
            raise ValueError("A submission must be last")
        if len(self.calls) >= self.step_limit:
            raise ValueError("The plan exceeds the per-cell write budget")
        self.calls.append((endpoint, json.loads(json.dumps(arguments, allow_nan=False))))

    def prepare(self, source, stage):
        self.stage = stage
        self.start_apis = self.budget()
        program = compile_plan(source)
        namespace = {
            "__builtins__": {"__import__": import_plan_datetime},
            **BUILTINS, **{name: getattr(self, name) for name in PLAN_HELPERS},
        }
        exec(program, namespace)
        if not self.inputs or not self.calls:
            raise ValueError("The plan must acquire evidence and produce a call")
        if stage == "submit" and self.calls[-1][0] != ("supervisor", "complete_task"):
            raise ValueError("End the submission plan with submit")
        for endpoint in dict.fromkeys(endpoint for endpoint, _ in self.calls):
            self.authenticated(endpoint)
        if len(self.calls) > self.budget():
            raise ValueError("The remaining episode budget cannot apply the plan")
        return {
            "inputs": self.inputs, "calls": self.payloads(),
            "evidence_sha256": json_digest(self.inputs), "calls_sha256": json_digest(self.calls),
        }

    def payloads(self):
        return [{"endpoint": ".".join(endpoint), "arguments": arguments} for endpoint, arguments in self.calls]

    def apply(self):
        for endpoint, arguments in self.calls:
            self._dispatch(endpoint, arguments)


def planner_messages(instruction, held_code, stage, docs, apps, preferred):
    names = {}
    signatures = {}
    for (app, api), spec in docs.items():
        endpoint = (app, api)
        if app not in apps or app in {"api_docs", "supervisor"} or api in {"login", "logout"}:
            continue
        names.setdefault(app, []).append(api)
        if endpoint in preferred:
            signatures[f"{app}.{api}"] = {
                "method": spec["method"],
                "description": spec["description"],
                "parameters": {
                    item["name"]: item["type"] + (" (required)" if item["required"] else "")
                    for item in spec["parameters"]
                    if item["name"] not in {"access_token", "page_index", "page_limit"}
                },
                "return_example": spec.get("response_schemas", {}).get("success"),
            }
    return [{"role": "user", "content": (
        "Write one fenced Python cell for an app action plan. The held cell has not run. "
        "The runtime executes your read program and applies the calls it computes. "
        "Bind every needed collection, carry IDs in variables and compute the actual arguments. "
        "Use rows(app, endpoint, **filters) for a paginated collection. It reads from page zero "
        "until a short page. Use take=N only if the first N results suffice. "
        "Search results may contain nonmatches. Apply the task's exact predicates to the records. "
        "Use read(app, endpoint, **arguments) for a detail or other nonpaginated read. "
        "Compute dependent reads in loops if needed. emit(app, endpoint, **arguments) queues a write. "
        "The runtime supplies access_token. Use normal variables, loops, if statements, comprehensions, "
        "sets and collection helpers. Plan cells have no apis, imports, print, or previous Python variables.\n"
        "An example in a fictional app: "
        "people = rows('directory', 'search_people', query='Pat', take=5) "
        "followed by a loop over people that calls emit('phone', 'send_message', "
        "recipient=person['phone'], message='Thanks') only on exact matches.\n"
        + ("End with submit(answer=the_computed_answer).\n" if stage == "submit" else
           "Queue all matching writes with emit. Leave final task submission to the actor.\n")
        + "Use a fenced Python cell containing pass if this plan format cannot express the correct action.\n"
        + "\nTask: " + instruction + "\nHeld Python code:\n" + held_code
        + "\n\nRelevant public endpoint signatures:\n"
        + json.dumps(signatures, ensure_ascii=False)[:12500]
        + "\n\nPublic API names by app:\n"
        + "\n".join(app + ": " + ", ".join(apis) for app, apis in names.items())
    )}]


def grounded_planner_messages(instruction, held_code, stage, docs, apps, preferred, readonly):
    index = []
    for endpoint, spec in docs.items():
        app, api = endpoint
        if app not in apps or app in {"api_docs", "supervisor"} or api in {"login", "logout"}:
            continue
        fields = {item["name"]: item for item in spec["parameters"]}
        if readonly(endpoint):
            helper = "rows" if {"page_index", "page_limit"} <= fields.keys() else "read"
        elif spec["method"] in API_WRITES:
            helper = "emit"
        else:
            continue
        fields = [name + ("" if item["required"] else "?") for name, item in fields.items()
                  if name not in {"access_token", "page_index", "page_limit"}]
        index.append((endpoint, f"{helper} {app}.{api}({', '.join(fields)})"))
    signatures = dict(index)
    details = []
    for endpoint in dict.fromkeys(preferred):
        if endpoint not in signatures:
            continue
        spec = docs[endpoint]
        sample = json.dumps(spec.get("response_schemas", {}).get("success"), ensure_ascii=False)
        details.append(f"{signatures[endpoint]}\n{spec['description']}\nOutput example: {sample[:550]}")
        if len(details) == 12:
            break
    last_action = ("End with submit(answer=value)." if stage == "submit"
                   else "Queue the intended writes with emit. The actor handles final submission.")
    return [{"role": "user", "content": (
        "Draft one executable AppWorld plan in a fenced Python block. The held cell has not run.\n"
        "Use rows('app', 'endpoint', **filters) for a complete paginated collection, or add take=N "
        "for just the first N. Apply exact identity and selection conditions to returned records. "
        "Use read('app', 'endpoint', **arguments) for unpaginated reads and "
        "emit('app', 'endpoint', **arguments) to queue writes. The runtime manages login and pages. "
        "Use assignment, if, for, comprehensions, sets, collection helpers and local functions. "
        "Use Python datetime.now() for task time after importing datetime from datetime. "
        "The runtime starts a fresh namespace. Do not use while, apis, access_token or previous variables. "
        "Compute the real arguments from records. Return a cell with pass if you cannot build it. "
        + last_action + "\n\nRequest:\n" + instruction + "\n\nHeld Python cell:\n" + held_code
        + "\n\nPublic signatures. A parameter followed by ? is optional.\n"
        + "\n".join(signatures.values()) + "\n\nDetails for held or recently used endpoints:\n"
        + "\n\n".join(details)
    )}]


def repair_messages(messages, reply, error):
    return [*messages, {"role": "assistant", "content": reply}, {"role": "user", "content": (
        "Plan preparation failed before any queued action ran. Fix this diagnostic in a complete "
        "replacement fenced Python cell, keeping the task's other requirements. "
        "Use the helper listed for each endpoint and provide its required fields. "
        "Return a cell with pass if you cannot repair the plan.\nDiagnostic: " + error
    )}]


def render_packet(packet, *, maximum=14500):
    """Render the staged arguments and evidence. The actor can inspect full rows in Python."""
    inputs = packet["inputs"]
    calls = json.dumps(packet["calls"], ensure_ascii=False)
    calls = calls if len(calls) <= 4000 else calls[:4000] + "\n[Remaining calls in egab_plan_calls]"
    each = max(350, (maximum - len(calls)) // max(1, len(inputs)))
    rendered = []
    for item in inputs:
        header = {key: value for key, value in item.items() if key != "value"}
        data = item["value"]
        header["record_count"] = len(data) if isinstance(data, list) else None
        serialized = json.dumps(data, ensure_ascii=False)
        rendered.append(json.dumps(header, ensure_ascii=False) + "\n" + (
            serialized if len(serialized) <= each else serialized[:each] + "\n[More records in egab_plan_inputs]"
        ))
    return ("Computed tool calls:\n" + calls + "\nRecords used by the plan:\n" +
            "\n".join(rendered)[:maximum])


def reviewer_messages(instruction, plan_cell, packet):
    return [{"role": "user", "content": (
        "Independently check the actual computed AppWorld calls against the user's request. "
        "Check the endpoint, output arguments, selection, cross-app identity, and whether the plan "
        "read every source needed for this action. A short page only ends its own query. "
        "A sample from an already collected source may be abbreviated below. "
        "The calls have not run. Return APPROVE on the first line if the calls are ready to execute, "
        "or REJECT and one concrete correction on the next line.\n\nTask:\n"
        + instruction + "\n\nExecutable plan:\n" + plan_cell + "\n\n" + render_packet(packet)
    )}]
