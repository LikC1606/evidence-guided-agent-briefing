"""Run a code agent on an official AppWorld split with isolated native execution.

The driver sends a single Python cell at a time to a networkless world. The
native evaluator runs separately against the saved state after the world closes.
External requirements: AppWorld 0.1.3.post1, Jinja2 and a local chat endpoint.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request


SPLIT_SIZES = {"dev": 57, "test_normal": 168, "test_challenge": 417}
FENCE = chr(96) * 3
METHODS = ("get", "post", "put", "patch", "delete")
EXPERIMENT = "run"
COLLECTION_TASK = re.compile(r"\b(all|every|each|ever|total|how many)\b", re.I)
EMAIL_QUERY = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# These search APIs return candidate people with a documented email field.
EMAIL_SEARCH_APIS = {
    ("gmail", "search_users"), ("phone", "search_contacts"),
    ("splitwise", "search_users"), ("todoist", "search_users"),
    ("venmo", "search_users"), ("venmo", "search_friends"),
}
MAX_FOLLOWUP_READS = 8
MAX_CURSOR_READS = 16
REQUEST_COUNTS = "observed_requests_by_status"
PAGE_GAPS = "full_pages_without_observed_successor"
WRITES_WITHOUT_LATER_READ = "write_apps_without_a_later_successful_read"
PAGE_CHECK_MODES = ("commit-page-check", "commit-page-check-history", "commit-page-check-receipt")
VERIFIER_MODES = ("verify-counts", "verify-pages")
VERIFIER_ROUNDS = 5
VERIFIER_REJECTIONS = 3
COMMIT_RECEIPT_FIELDS = {
    "commit-status": (REQUEST_COUNTS,),
    "commit-pagination": (REQUEST_COUNTS, PAGE_GAPS),
    "commit-write-read": (REQUEST_COUNTS, WRITES_WITHOUT_LATER_READ),
    "commit-evidence": (REQUEST_COUNTS, PAGE_GAPS, WRITES_WITHOUT_LATER_READ),
    "commit-page-check": (REQUEST_COUNTS,),
    "commit-page-check-history": (REQUEST_COUNTS, PAGE_GAPS),
    "commit-page-check-receipt": (REQUEST_COUNTS, PAGE_GAPS),
}
COMMIT_MODES = ("commit-review", *COMMIT_RECEIPT_FIELDS)
SELECTIVE_PAGES = "selective-pages"
SELECTIVE_PAGE_RECEIPTS = "selective-page-receipts"
APP_WRITES = {"POST", "PUT", "PATCH", "DELETE"}
PAGE_CHECK = (
    "If the proposed action or answer depends on a paginated collection, identify the relevant "
    "query and check which pages it returned. A response at the page limit can have a successor. "
    "Keep the same filters and ordering when you continue a query. Gather enough items for the "
    "requested set, count, or selection, and use the results to revise the action if needed. "
    "Stop once the request is supported, such as when the relevant query is exhausted or "
    "the task only needs the first few items. Skip pages that cannot change the action."
)
# These Spotify GETs can initialize persistent player state. Documented
# download_* GETs can write to the filesystem app.
LAZY_PLAYER_READS = {"show_current_song", "show_song_queue", "show_volume"}
# In the pinned simulator these handlers read fixed task metadata. Its
# public task and application APIs do not change these supervisor tables.
SUPERVISOR_READ_PATHS = {
    ("supervisor", "show_profile"): "/supervisor/profile",
    ("supervisor", "show_account_passwords"): "/supervisor/account_passwords",
}
# These AppWorld 0.1.3.post1 GETs only read and serialize stored records.
OBSERVED_DETAIL_APIS = {
    ("amazon", "show_product"),
    ("file_system", "show_file"),
    ("gmail", "show_email"),
    ("gmail", "show_thread"),
    ("simple_note", "show_note"),
    ("spotify", "show_album"),
    ("spotify", "show_playlist"),
    ("spotify", "show_song"),
}
# These AppWorld 0.1.3.post1 handlers slice the final collection and
# serialize every row in the slice. A short slice proves later pages empty.
OFFSET_SLICE_APIS = {
    ("spotify", "show_album_library"),
    ("spotify", "show_following_artists"),
    ("spotify", "show_liked_albums"),
    ("spotify", "show_liked_playlists"),
    ("spotify", "show_liked_songs"),
    ("spotify", "show_playlist_library"),
    ("spotify", "show_song_library"),
    ("venmo", "show_sent_payment_requests"),
    ("venmo", "show_social_feed"),
}
# These pinned AppWorld handlers check the same membership before any
# mutation, and the duplicate response has no additional side effects.
MEMBERSHIP_WRITES = {
    ("spotify", "like_song"): ("song_id", "/spotify/songs/{song_id}/like", "Song liked.",
                               "You have already liked this song in the past."),
    ("spotify", "download_song"): ("song_id", "/spotify/downloaded_songs/{song_id}", "Song downloaded.",
                                   "The song is already downloaded."),
    ("venmo", "like_transaction"): ("transaction_id", "/venmo/transactions/{transaction_id}/likes",
                                    "Liked transaction.", "You have already liked this transaction."),
}
GUIDED_ACTOR = """\
Use the public API index below to find an existing endpoint. Read its full
specification before using unfamiliar arguments. Look at a sample of the actual
result before writing parsing or matching logic.

Before you finish, distinguish the requested deliverable from a progress report.
For a request to perform actions only, call apis.supervisor.complete_task() once
the actions are done. Leave the answer argument empty. For example, after
renaming a file, call apis.supervisor.complete_task(). Only pass an answer when
the user requests information, such as a name, value, list, or count. For
example, when asked how many files are in a folder, pass the observed count.

Public API index, grouped by app:
"""


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def record_step(trace, record, progress):
    trace.write(json.dumps(record, ensure_ascii=False) + "\n")
    trace.flush()
    if not progress:
        return
    if record.get("pending"):
        event = "hold " + record.get("checkpoint", "action") + " for review"
    elif record.get("empty_action"):
        event = "request a complete Python cell"
    elif record["complete"]:
        event = "submit to the native evaluator"
    else:
        event = "execute cell"
    endpoints = Counter(f"{call['app']}.{call['api']}" for call in record["api_calls"]
                        if "app" in call and "api" in call)
    calls = ", ".join(f"{endpoint} ×{count}" for endpoint, count in endpoints.most_common(5))
    print(f"[{progress}] turn {record['step']:02d} · {event}" + (f" · {calls}" if calls else ""),
          file=sys.stderr, flush=True)


def clip(text, limit):
    if len(text) <= limit:
        return text
    head = limit * 3 // 4
    return text[:head] + "\n[Output clipped]\n" + text[-(limit - head):]


def public_api_docs(data):
    return {
        (app_file.stem, name): definition
        for app_file in sorted((data / "api_docs/standard").glob("*.json"))
        for name, definition in json.loads(app_file.read_text()).items()
    }


def observe_in_actor_world(world, code):
    """Allow a verifier to read actor variables, with separate temporary bindings."""
    namespace = world.shell.user_ns
    saved = namespace.copy()
    try:
        for name, value in saved.items():
            if not name.startswith("_") and name not in {"In", "Out"}:
                if type(value) in (dict, list, set, tuple):
                    try:
                        namespace[name] = deepcopy(value)
                    except (TypeError, ValueError):
                        del namespace[name]
        return world.execute(code)
    finally:
        namespace.clear()
        namespace.update(saved)


def read_in_actor_world(world, proposal, docs, sessions):
    app, api = proposal["app"], proposal["api"]
    if changes_page_state("get", (app, api), docs):
        raise ValueError("Next-read requests must use a documented read-only API")
    namespace = world.shell.user_ns
    try:
        arguments = {
            key: namespace[value["var"]] if isinstance(value, dict) else value
            for key, value in proposal["arguments"].items()
        }
        if read_requires_session((app, api), docs):
            arguments["access_token"] = sessions[app]
    except KeyError as exc:
        return f"The read could not bind the existing session or variable {exc}."
    argument_name = "_egab_next_read_arguments"
    previous = {argument_name: namespace[argument_name]} if argument_name in namespace else {}
    namespace[argument_name] = arguments
    try:
        return world.execute(f"egab_next_read = apis.{app}.{api}(**{argument_name})\nprint(egab_next_read)")
    finally:
        namespace.pop(argument_name, None)
        namespace.update(previous)


def changes_page_state(method, endpoint, docs):
    if method != "get" or endpoint not in docs:
        return True
    app, api = endpoint
    return api.startswith("download_") or (app == "spotify" and api in LAZY_PLAYER_READS)


def read_requires_session(endpoint, docs):
    definition = docs.get(endpoint, {})
    return (definition.get("method") == "GET"
            and not changes_page_state("get", endpoint, docs)
            and any(item["name"] == "access_token" and item.get("required")
                    for item in definition.get("parameters", ())))


def membership_write_key(endpoint, path, arguments):
    if endpoint not in MEMBERSHIP_WRITES or not isinstance(arguments, dict):
        return None
    target_name, route, _, _ = MEMBERSHIP_WRITES[endpoint]
    target, token = arguments.get(target_name), arguments.get("access_token")
    if (arguments.keys() == {target_name, "access_token"} and type(target) is int and target > 0
            and type(token) is str and token and path == route.format(**{target_name: target})):
        return (*endpoint, path, token)
    return None


def page_position(receipt, docs):
    params = docs.get((receipt.get("app"), receipt.get("api")), {}).get("parameters", [])
    defaults = {param["name"]: param.get("default") for param in params}
    if not {"page_limit", "page_index"} <= defaults.keys():
        return None
    index = receipt.get("page_index", defaults["page_index"])
    limit = receipt.get("page_limit", defaults["page_limit"])
    if type(index) is int and type(limit) is int and limit > 0:
        return index, limit
    return None


def read_page_prefix(limit, max_pages, observed, read):
    """Return the contiguous prefix and whether the observed query is exhausted."""
    if type(max_pages) is not int or not 1 <= max_pages <= MAX_CURSOR_READS:
        raise ValueError(f"max_pages must be an integer from 1 to {MAX_CURSOR_READS}")
    index = reads = 0
    items = []
    while True:
        page = observed(index)
        if page is None:
            if reads == max_pages:
                return {"items": items, "complete": False, "next_page": index}
            page = read(index)
            reads += 1
            if page is None:
                return {"items": items, "complete": False, "next_page": index}
        if not isinstance(page, list):
            raise RuntimeError("The paginated API did not return a list")
        items.extend(page)
        if len(page) < limit:
            return {"items": items, "complete": True, "next_page": None}
        index += 1


PROJECTION_FUNCTIONS = {
    fn.__name__: fn for fn in (abs, all, any, bool, dict, enumerate, float, int, len,
                              list, max, min, round, set, sorted, str, sum, tuple, zip)
}
PROJECTION_METHODS = {"get", "items", "keys", "values", "lower", "upper", "strip",
                      "casefold", "startswith", "endswith", "split", "replace", "join", "count"}
PROJECTION_NODES = (
    ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store, ast.List, ast.Tuple, ast.Dict,
    ast.Set, ast.Subscript, ast.Slice, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.ListComp, ast.DictComp, ast.SetComp,
    ast.GeneratorExp, ast.comprehension, ast.Call, ast.keyword, ast.Attribute,
    ast.Lambda, ast.arguments, ast.arg,
)


def compile_page_projection(expression, bindings):
    """Build a read-only computation on JSON rows and explicit JSON inputs."""
    if not isinstance(expression, str):
        raise ValueError("Pass a Python expression as a string")
    tree = ast.parse(expression, mode="eval")
    nodes = list(ast.walk(tree))
    if not any(isinstance(node, ast.Name) and node.id == "rows" and isinstance(node.ctx, ast.Load)
               for node in nodes):
        raise ValueError("The expression must use rows")
    for node in nodes:
        if not isinstance(node, PROJECTION_NODES):
            raise ValueError(f"Unsupported expression: {type(node).__name__}")
        if isinstance(node, ast.Name) and (node.id.startswith("_") or
                isinstance(node.ctx, ast.Store) and (node.id == "rows" or node.id in PROJECTION_FUNCTIONS)):
            raise ValueError("Unsupported name in page expression")
        if isinstance(node, ast.Attribute) and node.attr not in PROJECTION_METHODS:
            raise ValueError(f"Unsupported method: {node.attr}")
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in PROJECTION_FUNCTIONS
            or isinstance(node.func, ast.Attribute) and node.func.attr in PROJECTION_METHODS
        ):
            raise ValueError("Only collection and scalar helpers can be called in a page expression")
    if bindings.keys() & {"rows", "__builtins__", *PROJECTION_FUNCTIONS}:
        raise ValueError("Do not bind rows or the names of collection and scalar helpers")
    inputs = json.loads(json.dumps(bindings, allow_nan=False))
    code = compile(tree, "<page projection>", "eval")

    def project(rows):
        result = eval(code, {"__builtins__": {}, **PROJECTION_FUNCTIONS, **inputs, "rows": rows})
        return json.loads(json.dumps(result, allow_nan=False))

    return project


def page_action_effect(limit, observed, read, project):
    """Project the same computation on a witnessed prefix and one native successor."""
    prefix = []
    index = 0
    while (page := observed(index)) is not None:
        if len(page) < limit:
            raise ValueError("The cursor has no unchecked successor to its observed prefix")
        prefix.extend(page)
        index += 1
    if not index:
        raise ValueError("The current state has no observed prefix for this cursor")
    before = project(prefix)
    extra = read(index)
    if not isinstance(extra, list):
        raise ValueError("The native successor did not return a list")
    try:
        after = project(prefix + extra)
    except (TypeError, ValueError, LookupError, NameError, ArithmeticError, AttributeError):
        return extra, {"page_index": index, "items": len(extra), "status": "unsupported_on_new_rows"}
    equivalent = json.dumps(before, sort_keys=True) == json.dumps(after, sort_keys=True)
    effect = {"page_index": index, "items": len(extra), "status": "stable" if equivalent else "changed"}
    if not equivalent:
        effect.update(before=before, after=after)
    return extra, effect


def try_application_write(requester, docs, app, endpoint, parameters):
    if not isinstance(app, str) or not isinstance(endpoint, str):
        raise TypeError("Pass the app and endpoint names as quoted strings, such as 'spotify', 'like_song'.")
    method = docs.get((app, endpoint), {}).get("method", "")
    if not application_write({"app": app, "api": endpoint, "method": method}, docs):
        raise ValueError("Use a documented application write with its API arguments.")
    response = requester._request(
        app, endpoint, client=requester.client, raise_on_failure=False, track=True, **parameters,
    )
    try:
        body = response.json()
    except ValueError:
        body = response.text
    return {"status_code": response.status_code, "body": body}


def email_search_page(row, query, items):
    """Record whether the observed candidate rows contain the queried email."""
    if ((row.get("app"), row.get("api")) not in EMAIL_SEARCH_APIS
            or "scope" not in row or not isinstance(query, str)
            or not EMAIL_QUERY.fullmatch(query.strip())
            or not all(isinstance(item, dict) and "email" in item for item in items)):
        return None
    email = query.strip().casefold()
    return {
        "endpoint": f"{row['app']}.{row['api']}", "scope": row["scope"], "candidates": len(items),
        "exact": sum(isinstance(item["email"], str) and item["email"].casefold() == email
                     for item in items),
    }


def world_process(args):
    from appworld import AppWorld
    from httpx import Response

    def send(value):
        print(json.dumps(value, ensure_ascii=False), flush=True)

    # Keep stdout reserved for one JSON message per command.
    with redirect_stdout(sys.stderr):
        world = AppWorld(
            task_id=args.task_id, experiment_name=EXPERIMENT, load_ground_truth=False,
            random_seed=args.seed, max_interactions=args.steps,
            max_api_calls_per_interaction=args.step_apis, timeout_seconds=30,
        )
    with world:
        assert world.task.ground_truth is None
        if args.reuse_rejected_writes or args.reuse_api_docs:
            from importlib.metadata import version

            if version("appworld") != "0.1.3.post1":
                raise RuntimeError("Native response reuse requires AppWorld 0.1.3.post1.")
        if args.reuse_api_docs:
            from appworld.apps.api_lib import get_local_show_api_response_schemas

        send({
            "instruction": world.task.instruction,
            "supervisor": dict(world.task.supervisor),
            "app_descriptions": dict(world.task.app_descriptions),
        })
        receipts = []
        bound_reads = {}
        prefetched = {}
        observed_reads = {}
        observed_static_reads = {}
        short_pages = {}
        plan_mode = getattr(args, "action_plan", False)
        keep_pages = args.reuse_observed_pages or args.page_cursors
        docs = (
            public_api_docs(Path("/episode/data"))
            if args.reuse_probes or keep_pages or args.verifier or args.batch_recovery
            or args.batch_write_feedback or args.reuse_rejected_writes or args.search_scope_review
            or args.session_recovery or args.bind_session or args.check_repeated_read_successor
            or args.reuse_read_session or args.reuse_api_docs or plan_mode else {}
        )
        cursor_bindings = {}
        cursor_uses = []
        cursor_serial = 0
        preview_mode = getattr(args, "page_action_preview", None)
        preview_available = False
        page_action_previews = []
        active_api = None
        active_arguments = None
        read_sessions = {} if args.reuse_read_session else None
        actor_sessions = {} if plan_mode or args.next_read_binding else None
        actor_executing = session_token_reused = False
        recording = True
        probing = False
        verifying = False
        remaining_apis = args.apis
        identity_searches = []
        write_outcomes = []
        observed_write = None
        request = world.requester._request
        client = world.requester.client
        native_dispatches = 0
        reused_pages = reused_details = reused_empty_tails = 0
        reused_api_docs = reused_supervisor_reads = 0
        repeated_write_rejections = 0
        confirmed_memberships = set()
        check_response = world.requester.raise_if_failure

        if args.batch_write_feedback:
            write_history = {}

            def observe_write_response(response, raise_on_failure=None):
                if observed_write is not None:
                    outcome = native_write_outcome(observed_write, response)
                    write_outcomes.append(outcome)
                    if args.batch_write_feedback == "progress":
                        arguments = deepcopy(active_arguments)
                        token = arguments.pop("access_token", None)
                        if token is None or isinstance(token, str):
                            write_history.setdefault((*active_api, token), []).append({
                                "arguments": arguments, "status": outcome["status"], "message": outcome["message"],
                            })
                return check_response(response, raise_on_failure)

            world.requester.raise_if_failure = observe_write_response
            if args.batch_write_feedback == "progress":
                def egab_write_history(app, endpoint, /, *, access_token=None):
                    return deepcopy(write_history.get((app, endpoint, access_token), []))

                world.shell.user_ns["egab_write_history"] = egab_write_history

        count_dispatches = (args.reuse_observed_pages or args.reuse_rejected_writes
                            or args.reuse_api_docs or args.count_native_dispatches or plan_mode)
        if count_dispatches:
            client_request = client.request

            def record_client_request(*positional, **kwargs):
                nonlocal native_dispatches
                if recording:
                    native_dispatches += 1
                return client_request(*positional, **kwargs)

            client.request = record_client_request

        def instrument_request(_app_name, _api_name, *positional, **kwargs):
            nonlocal active_api, active_arguments, session_token_reused
            active_api = (_app_name, _api_name)
            learn_session = False
            learn_actor_session = False
            if actor_sessions is not None and _api_name in ("login", "logout"):
                actor_sessions.pop(_app_name, None)
                field = login_profile_field(docs, _app_name)
                learn_actor_session = (_api_name == "login" and field
                                       and kwargs.get("username") == world.task.supervisor.get(field))
            if (read_sessions is not None and actor_executing and not positional
                    and (kwargs.get("client") is None or kwargs["client"] is client)):
                if _api_name in ("login", "logout"):
                    read_sessions.pop(_app_name, None)
                    field = login_profile_field(docs, _app_name)
                    username = kwargs.get("username")
                    learn_session = (_api_name == "login" and field and isinstance(username, str)
                                     and username == world.task.supervisor.get(field))
                elif (_app_name in read_sessions and "access_token" not in kwargs
                      and read_requires_session(active_api, docs)):
                    kwargs["access_token"] = read_sessions[_app_name]
                    session_token_reused = True
            active_arguments = {key: value for key, value in kwargs.items()
                                if key not in ("client", "raise_on_failure", "track")}
            try:
                response = request(_app_name, _api_name, *positional, **kwargs)
                if (learn_session or learn_actor_session) and response.status_code == 200:
                    token = response.json().get("access_token")
                    if isinstance(token, str) and token:
                        if learn_session:
                            read_sessions[_app_name] = token
                        if learn_actor_session:
                            actor_sessions[_app_name] = token
                return response
            finally:
                active_api = None
                active_arguments = None
                session_token_reused = False

        world.requester._request = instrument_request

        def instrument_dispatch(method, dispatch):
            def call(url, *positional, **kwargs):
                nonlocal remaining_apis, reused_pages, reused_details, reused_empty_tails, observed_write
                nonlocal repeated_write_rejections, reused_api_docs, reused_supervisor_reads
                if not recording:
                    return dispatch(url, *positional, **kwargs)
                if verifying and (kwargs.get("client") is not client
                                  or changes_page_state(method, active_api, docs)):
                    raise PermissionError("Verifier observations can only use documented read-only APIs.")
                if method != "get":
                    prefetched.clear()
                cacheable = False
                if keep_pages:
                    local = kwargs.get("client") is client
                    if not local or changes_page_state(method, active_api, docs):
                        observed_reads.clear()
                        short_pages.clear()
                        if preview_mode:
                            cursor_bindings.clear()
                    else:
                        cacheable = docs[active_api]["method"] == "GET" and (
                            not args.reuse_api_docs or active_api[0] != "api_docs"
                        )
                if remaining_apis <= 0:
                    raise RuntimeError("Episode API budget exhausted.")
                remaining_apis -= 1
                row = {"method": method, "path": url}
                if active_api is not None:
                    row["app"], row["api"] = active_api
                    if session_token_reused:
                        row["session_token_reused"] = True
                data = kwargs.get("data", positional[0] if positional else None)
                membership = None
                if args.reuse_rejected_writes:
                    if method == "post" and kwargs.get("client") is client:
                        membership = membership_write_key(active_api, url, active_arguments)
                    if membership is None and (kwargs.get("client") is not client
                                               or changes_page_state(method, active_api, docs)):
                        confirmed_memberships.clear()
                cache_key = None
                detail = False
                if method == "get" and isinstance(data, dict):
                    # Include filters and authentication in identity but do not
                    # include their literal values in the derived receipt.
                    scope = {key: value for key, value in data.items()
                             if key not in ("page_index", "page_limit")}
                    body = json.dumps(scope, sort_keys=True, default=str)
                    row["scope"] = hashlib.sha256(body.encode()).hexdigest()
                    for arg in ("page_index", "page_limit"):
                        if type(data.get(arg)) is int:
                            row[arg] = data[arg]
                    # The native client can stringify more complex parameters
                    # differently than the receipt's scope encoder.
                    cacheable = cacheable and all(
                        type(value) in (str, int, bool, float, type(None)) for value in scope.values()
                    )
                    if cacheable and args.page_cursors:
                        cacheable = all(type(value) in (str, int, bool, float, type(None))
                                        for value in active_arguments.values())
                    # Treat an omitted page argument as its documented default.
                    # Other argument spellings and types must match the original.
                    if ((probing or prefetched or cacheable) and active_api
                        and all(key not in data or type(data[key]) is int
                                for key in ("page_index", "page_limit"))):
                        position = page_position(row, docs)
                        if position is not None:
                            cache_key = (*active_api, url, row["scope"], *position)
                        elif (args.reuse_observed_details and cacheable and len(scope) == len(data)
                              and active_api in OBSERVED_DETAIL_APIS):
                            detail = True
                            cache_key = (*active_api, url, row["scope"])
                receipts.append(row)
                try:
                    if membership in confirmed_memberships:
                        if kwargs.get("track", True):
                            world.requester.request_tracker.add_request(method=method, url=url, data=data)
                        repeated_write_rejections += 1
                        body = json.dumps({"message": MEMBERSHIP_WRITES[active_api][3]}, separators=(",", ":"))
                        response = Response(422, content=body)
                        world.requester.raise_if_failure(response, kwargs.get("raise_on_failure"))
                        row["status"] = response.status_code
                        return response
                    tail_key = None
                    if (args.reuse_empty_page_tails and cacheable and active_api in OFFSET_SLICE_APIS
                            and cache_key is not None and not detail and cache_key[-2] >= 0):
                        index, limit = cache_key[-2:]
                        tail_key = cache_key[:-2] + (limit,)
                    response = observed_reads.get(cache_key) if cacheable and args.reuse_observed_pages else None
                    reused_read = response is not None
                    if response is None and not probing:
                        response = prefetched.pop(cache_key, None)
                    inferred_empty = (response is None and tail_key in short_pages
                                      and index > short_pages[tail_key])
                    if inferred_empty:
                        response = Response(200, json=[])
                    static_key = None
                    if (args.reuse_api_docs and method == "get" and active_api
                            and kwargs.get("client") is client and kwargs.get("track", True)
                            and isinstance(data, dict)):
                        if (active_api[0] == "api_docs" and docs.get(active_api, {}).get("path") == url
                                and all(type(value) in (str, int, bool, float, type(None)) for value in data.values())):
                            static_key = ("api_docs", url, get_local_show_api_response_schemas(),
                                          json.dumps(data, sort_keys=True))
                        elif args.reuse_supervisor_reads and not data and SUPERVISOR_READ_PATHS.get(active_api) == url:
                            static_key = ("supervisor", url)
                    if response is None:
                        if static_key in observed_static_reads:
                            world.requester.request_tracker.add_request(method=method, url=url, data=data)
                            if static_key[0] == "supervisor":
                                reused_supervisor_reads += 1
                            else:
                                reused_api_docs += 1
                            response = observed_static_reads[static_key]
                        else:
                            if args.batch_write_feedback and kwargs.get("client") is client:
                                observed_write = application_write(row, docs)
                            response = dispatch(url, *positional, **kwargs)
                            if static_key is not None and response.status_code == 200:
                                observed_static_reads[static_key] = response
                    else:
                        # Charge and log a hit the same way as a native GET.
                        if kwargs.get("track", True):
                            world.requester.request_tracker.add_request(method="get", url=url, data=data)
                        if inferred_empty:
                            reused_empty_tails += 1
                        elif reused_read:
                            if detail:
                                reused_details += 1
                            else:
                                reused_pages += 1
                        else:
                            row["reused_probe"] = True
                    row["status"] = response.status_code
                    if membership is not None and row["status"] == 200:
                        if response.json() == {"message": MEMBERSHIP_WRITES[active_api][2]}:
                            confirmed_memberships.add(membership)
                    if detail and row["status"] == 200:
                        observed_reads[cache_key] = response
                    # List length and page are enough to audit collection coverage.
                    if method == "get" and row["status"] == 200:
                        try:
                            result = response.json()
                        except ValueError:
                            result = None
                        if isinstance(result, list):
                            row["list_length"] = len(result)
                            if args.identity_search and isinstance(data, dict):
                                page = email_search_page(row, data.get("query"), result)
                                if page is not None:
                                    identity_searches.append(page)
                            if tail_key is not None and len(result) < limit:
                                short_pages[tail_key] = min(index, short_pages.get(tail_key, index))
                            if probing and cache_key is not None:
                                prefetched[cache_key] = response
                            if cacheable and cache_key is not None:
                                observed_reads[cache_key] = response
                            if active_api and "scope" in row:
                                key = (*active_api, url, row["scope"])
                                if args.page_cursors:
                                    if cacheable and cache_key is not None:
                                        bound_reads[(*key, cache_key[-1])] = dict(active_arguments)
                                elif args.check_repeated_read_successor:
                                    if kwargs.get("client") is client:
                                        bound_reads[key] = deepcopy(active_arguments)
                                    else:
                                        bound_reads[key] = dict(active_arguments)
                                elif args.next_read_binding and kwargs.get("client") is client:
                                    bound_reads[key] = dict(active_arguments)
                    return response
                except Exception as exc:
                    row["exception"] = type(exc).__name__
                    raise
                finally:
                    observed_write = None
            return call

        for method in METHODS:
            dispatch = getattr(world.requester, "_" + method)
            setattr(world.requester, "_" + method, instrument_dispatch(method, dispatch))

        if args.session_recovery:
            def egab_login(app_name):
                if not isinstance(app_name, str) or app_name not in world.task.app_descriptions:
                    raise ValueError("Use the name of an app exposed in this episode.")
                return login_in_world(world.requester.request, docs, app_name)

            world.shell.user_ns["egab_login"] = egab_login

        if args.batch_recovery:
            def egab_try_write(app, endpoint, /, **parameters):
                return try_application_write(world.requester, docs, app, endpoint, parameters)

            world.shell.user_ns["egab_try_write"] = egab_try_write

        def offer_cursors(pages):
            nonlocal cursor_serial, preview_available
            cursor_bindings.clear()
            preview_available = True
            offers = []
            for page in pages:
                key = page["app"], page["api"], page["path"], page["scope_digest"], page["limit"]
                if key not in bound_reads:
                    continue
                if preview_mode and ((*key[:-1], 0, key[-1]) not in observed_reads or not any(
                    (*key[:-1], successor - 1, key[-1]) in observed_reads
                    for successor in page["unread_after_full_page"]
                )):
                    continue
                cursor_serial += 1
                cursor = f"p{cursor_serial}"
                cursor_bindings[cursor] = key
                offer = {"cursor": cursor, "endpoint": ".".join(key[:2]),
                         "scope": page["scope"], "page_limit": page["limit"]}
                if preview_mode:
                    first_page = observed_reads[(*key[:-1], 0, key[-1])].json()
                    if first_page and isinstance(first_page[0], dict):
                        offer["example_row"] = {
                            name: clip(value, 120) if isinstance(value, str) else value
                            for name, value in first_page[0].items()
                            if type(value) in (str, int, float, bool, type(None))
                            and name not in ("access_token", "password")
                        }
                    arguments = bound_reads[key]
                    offer["filters"] = {
                        name: clip(value, 120) if isinstance(value, str) else value
                        for name, value in arguments.items()
                        if name not in ("access_token", "password", "page_index", "page_limit")
                    }
                offers.append(offer)
            return offers

        def read_pages(cursor, max_pages=8):
            if not isinstance(cursor, str) or cursor not in cursor_bindings:
                raise ValueError("Use a page cursor from the most recent review")
            key = cursor_bindings[cursor]
            app, api, _, _, limit = key
            params = bound_reads[key]

            def observed(index):
                response = observed_reads.get((*key[:-1], index, limit))
                return world.requester.response_to_json(response) if response is not None else None

            def read(index):
                if remaining_apis == 0:
                    return None
                return world.requester.request(
                    app, api, **(params | {"page_index": index, "page_limit": limit}),
                )

            first_receipt = len(receipts)
            usage = {"cursor": cursor}
            try:
                result = read_page_prefix(limit, max_pages, observed, read)
                usage["complete"] = result["complete"]
                return result
            finally:
                usage["api_attempts"] = len(receipts) - first_receipt
                cursor_uses.append(usage)

        if args.page_cursors:
            world.shell.user_ns["egab_read_pages"] = read_pages

        def preview_page_action(cursor, expression, /, **bindings):
            nonlocal preview_available
            if not preview_available:
                raise ValueError("Use at most one action preview per review")
            if not isinstance(cursor, str) or cursor not in cursor_bindings:
                raise ValueError("Use a page cursor from the current review and app state")
            key = cursor_bindings[cursor]
            app, api, path, scope, limit = key
            params = bound_reads[key]
            project = compile_page_projection(expression, bindings)

            def observed(index):
                response = observed_reads.get((app, api, path, scope, index, limit))
                return world.requester.response_to_json(response) if response is not None else None

            def read(index):
                nonlocal preview_available
                preview_available = False
                return world.requester.request(
                    app, api, **(params | {"page_index": index, "page_limit": limit}),
                )

            extra, effect = page_action_effect(limit, observed, read, project)
            effect.update(
                cursor=cursor, endpoint=f"{app}.{api}",
                rows_sha256=hashlib.sha256(json.dumps(extra, ensure_ascii=False).encode()).hexdigest(),
            )
            page_action_previews.append(effect)
            world.shell.user_ns["egab_new_page"] = deepcopy(extra)
            return extra

        if preview_mode:
            world.shell.user_ns["egab_preview_page_action"] = preview_page_action

        prepared_plan = None
        plan_packet = None
        plan_error = None
        if plan_mode:
            from appworld_action_plan import ActionPlan

            def read_only(endpoint):
                return docs.get(endpoint, {}).get("method") == "GET" and not changes_page_state("get", endpoint, docs)

            def plan_token(endpoint):
                app, _ = endpoint
                if any(item["name"] == "access_token" for item in docs[endpoint]["parameters"]):
                    if app not in actor_sessions:
                        actor_sessions[app] = login_in_world(world.requester.request, docs, app)
                    return actor_sessions[app]
                return None

            def plan_request(endpoint, parameters):
                if token := plan_token(endpoint):
                    parameters = parameters | {"access_token": token}
                result = world.requester.request(*endpoint, **parameters)
                # The requester may return dict subclasses for actor convenience.
                return json.loads(json.dumps(result))

            def prepare_action_plan(source, stage):
                nonlocal prepared_plan, plan_packet, plan_error
                prepared_plan = None
                candidate = ActionPlan(docs, plan_request, read_only, plan_token, lambda: remaining_apis,
                                       read_limit=48, step_limit=args.step_apis)
                try:
                    plan_packet = candidate.prepare(source, stage)
                except Exception as error:
                    plan_error = clip(f"{type(error).__name__}: {error}", 900)
                    raise
                prepared_plan = candidate
                world.shell.user_ns["egab_plan_inputs"] = deepcopy(plan_packet["inputs"])
                world.shell.user_ns["egab_plan_calls"] = deepcopy(plan_packet["calls"])
                print(f"Prepared {len(plan_packet['calls'])} native call(s).")

            def apply_action_plan():
                nonlocal prepared_plan
                if prepared_plan is None:
                    raise ValueError("No prepared plan can be applied")
                candidate, prepared_plan = prepared_plan, None
                candidate.apply()
                print(f"Applied {len(candidate.calls)} native call(s).")

            world.shell.user_ns["egab_prepare_action_plan"] = prepare_action_plan
            world.shell.user_ns["egab_apply_action_plan"] = apply_action_plan

        def followup(pages, single_page=False):
            outstanding = deque(
                (page, index) for page in pages for index in page["unread_after_full_page"]
            )
            already_requested = set()
            seen = {}
            observed = []
            for _ in range(1 if single_page else MAX_FOLLOWUP_READS):
                if not outstanding or not remaining_apis:
                    break
                page, index = outstanding.popleft()
                key = page["app"], page["api"], page["path"], page["scope_digest"]
                limit = page["limit"]
                request_id = (*key, limit, index)
                if request_id in already_requested or str(index) in page["pages"]:
                    continue
                params = bound_reads.get(key)
                already_requested.add(request_id)
                name = f"{page['app']}.{page['api']}:{page['scope']}:{limit}"
                if single_page and (params is None or changes_page_state("get", key[:2], docs)
                                    or docs[key[:2]].get("method") != "GET"
                                    or any(field in params and type(params[field]) is not int
                                           for field in ("page_index", "page_limit"))):
                    observed.append({"scope": name, "page_index": index, "read_failed": True})
                    continue
                if params is None:
                    raise RuntimeError("A follow-up read has no matching native receipt")
                try:
                    items = world.requester.request(
                        page["app"], page["api"], **(params | {"page_index": index, "page_limit": limit}),
                    )
                except Exception:
                    observed.append({"scope": name, "page_index": index, "read_failed": True})
                    continue
                if not isinstance(items, list):
                    observed.append({"scope": name, "page_index": index, "list_returned": False})
                    continue
                if single_page:
                    world.shell.user_ns["egab_next_page"] = items
                seen.setdefault(name, {})[index] = items
                observed.append({"scope": name, "page_index": index, "items": len(items)})
                if len(items) >= limit:
                    outstanding.append((page, index + 1))
                if single_page:
                    observed[-1]["output"] = clip(json.dumps(items, ensure_ascii=False), 2400)
            if not single_page:
                world.shell.user_ns["egab_page_results"] = seen
            return observed

        for line in sys.stdin:
            action = json.loads(line)
            if action.get("close"):
                break
            if args.next_read_binding and action.get("next_read_sessions"):
                candidates = []
                for page in action.get("unchecked_pages", ()):
                    app, api = page["app"], page["api"]
                    key = app, api, page["path"], page["scope_digest"]
                    if key not in bound_reads or changes_page_state("get", (app, api), docs):
                        continue
                    if read_requires_session((app, api), docs) and app not in actor_sessions:
                        continue
                    arguments = {key: value for key, value in bound_reads[key].items()
                                 if key != "access_token"}
                    if not all(value is None or type(value) in (str, int, float, bool)
                               for value in arguments.values()):
                        continue
                    arguments.update(page_index=page["unread_after_full_page"][0], page_limit=page["limit"])
                    candidates.append({"app": app, "api": api, "arguments": arguments})
                    if len(candidates) == 2:
                        break
                send({"apps": sorted(actor_sessions), "candidates": candidates})
                continue
            if args.page_cursors and "page_cursors" in action:
                send({"page_cursors": offer_cursors(action["page_cursors"])})
                continue
            if args.search_scope_review and "search_scope_pages" in action:
                send({"search_scope_queries": search_scope_queries(action["search_scope_pages"], bound_reads, docs)})
                continue
            if args.bind_session and "bind_session" in action:
                binding = action["bind_session"]
                receipts.clear()
                with redirect_stdout(sys.stderr):
                    bound = bind_session_variable(world.requester.request, world.shell.user_ns, docs, binding)
                send({"bound": bound, "api_calls": receipts, "remaining_apis": remaining_apis})
                continue
            receipts.clear()
            identity_searches.clear()
            write_outcomes.clear()
            cursor_uses.clear()
            page_action_previews.clear()
            plan_packet = None
            plan_error = None
            native_dispatches = reused_pages = reused_details = reused_empty_tails = 0
            reused_api_docs = reused_supervisor_reads = 0
            repeated_write_rejections = 0
            short_pages.clear()
            with redirect_stdout(sys.stderr):
                if "probe" in action:
                    single_page = args.check_repeated_read_successor and action.get("single_page", False)
                    if not single_page:
                        world.requester.reset_request_count()
                    probing = args.reuse_probes
                    try:
                        probes = followup(action["probe"], single_page=single_page)
                    finally:
                        probing = False
                    send_probe = True
                else:
                    send_probe = False
            if send_probe:
                send({"probes": probes, "api_calls": receipts, "remaining_apis": remaining_apis})
                continue
            if args.verifier and ("observe" in action or "next_read" in action):
                verifying = True
                try:
                    with redirect_stdout(sys.stderr):
                        if "next_read" in action:
                            observation = read_in_actor_world(world, action["next_read"], docs, actor_sessions)
                        else:
                            observation = observe_in_actor_world(world, action["observe"])
                finally:
                    verifying = False
                send({"observation": clip(observation, 12000), "api_calls": receipts,
                      "remaining_apis": remaining_apis})
                continue
            with redirect_stdout(sys.stderr):
                previous_execution = world.shell.last_execution_result if args.observe_error_shape else None
                code = action.get("code")
                if plan_mode and "prepare_plan" in action:
                    plan = action["prepare_plan"]
                    code = f"egab_prepare_action_plan({plan['source']!r}, {plan['stage']!r})"
                elif plan_mode and action.get("apply_plan"):
                    code = "egab_apply_action_plan()"
                elif plan_mode:
                    # A plan commits only against the state it was prepared from.
                    prepared_plan = None
                actor_executing = True
                try:
                    observation = world.execute(code)
                finally:
                    actor_executing = False
                shape = None
                if args.observe_error_shape and observation.startswith("Execution failed. Traceback:"):
                    execution = world.shell.last_execution_result
                    if execution is not previous_execution:
                        shape = observe_error_shape(code, execution)
                # The benchmark's own termination flag is independent of grading.
                recording = False
                try:
                    complete = world.task_completed()
                finally:
                    recording = True
            send({
                "observation": clip(observation, 32000), "complete": complete,
                "api_calls": receipts, "remaining_apis": remaining_apis,
                **({"response_shape": shape} if shape else {}),
                **({"native_dispatches": native_dispatches} if count_dispatches else {}),
                **({"reused_observed_pages": reused_pages} if args.reuse_observed_pages else {}),
                **({"reused_write_rejections": repeated_write_rejections}
                   if args.reuse_rejected_writes else {}),
                **({"reused_observed_details": reused_details} if args.reuse_observed_details else {}),
                **({"reused_api_docs": reused_api_docs} if args.reuse_api_docs else {}),
                **({"reused_supervisor_reads": reused_supervisor_reads} if args.reuse_supervisor_reads else {}),
                **({"reused_empty_page_tails": reused_empty_tails} if args.reuse_empty_page_tails else {}),
                **({"cursor_uses": cursor_uses} if cursor_uses else {}),
                **({"page_action_previews": page_action_previews} if page_action_previews else {}),
                **({"plan_packet": plan_packet} if plan_packet is not None else {}),
                **({"plan_error": plan_error} if plan_error is not None else {}),
                **({"identity_searches": identity_searches} if identity_searches else {}),
                **({"native_write_outcomes": write_outcomes} if write_outcomes else {}),
            })


def score_process(task_id, case_dir):
    from appworld.evaluator import evaluate_task

    tracker = evaluate_task(task_id, EXPERIMENT, suppress_errors=True, save_report=False)
    if isinstance(tracker, tuple):
        tracker = tracker[0]
    if tracker.num_tests <= 0 or tracker.total_count != tracker.num_tests:
        raise RuntimeError("Native evaluation did not run its full test set")
    write_json(case_dir / "score.json", {
        "task_id": task_id, "success": tracker.success,
        "tests_passed": tracker.pass_count, "tests": tracker.num_tests,
    })


def setup_worker(args, task_id, case_dir):
    data = args.root / "data"
    task = data / "tasks" / task_id
    dest = f"/episode/data/tasks/{task_id}"
    (case_dir / "experiments").mkdir()
    args_list = [
        "docker", "run", "--rm", "-i", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--user", f"{os.getuid()}:{os.getgid()}",
        "--tmpfs", "/scratch:rw,size=256m,mode=1777",
        "-e", "TMPDIR=/scratch", "-e", "IPYTHONDIR=/scratch/ipython",
        "-e", "PYTHONHASHSEED=42",
        "-e", "APPWORLD_ROOT=/episode", "-e", "APPWORLD_CACHE=/scratch/cache",
    ]
    mounts = [
        (data / "api_docs", "/episode/data/api_docs", True),
        (data / "base_dbs", "/episode/data/base_dbs", True),
        (data / "version.txt", "/episode/data/version.txt", True),
        (task / "specs.json", f"{dest}/specs.json", True),
        (task / "dbs", f"{dest}/dbs", True),
        (case_dir / "experiments", "/episode/experiments", False),
        (Path(__file__).resolve(), "/episode/driver.py", True),
    ]
    if getattr(args, "action_plan", None):
        module = Path(__file__).resolve().with_name("appworld_action_plan.py")
        mounts.append((module, "/episode/appworld_action_plan.py", True))
    for source, target, read_only in mounts:
        opts = f"type=bind,src={source},dst={target}"
        args_list += ["--mount", opts + (",readonly" if read_only else "")]
    command = args_list + [
        args.image, "python", "/episode/driver.py", "_world", task_id,
        "--seed", str(args.seed), "--steps", str(args.steps),
        "--apis", str(args.apis), "--step-apis", str(args.step_apis),
    ]
    if args.mode == "reuse":
        command.append("--reuse-probes")
    if getattr(args, "reuse_observed_pages", False):
        command.append("--reuse-observed-pages")
    if getattr(args, "reuse_observed_details", False):
        command.append("--reuse-observed-details")
    if getattr(args, "reuse_empty_page_tails", False):
        command.append("--reuse-empty-page-tails")
    if getattr(args, "page_cursors", False):
        command.append("--page-cursors")
    if getattr(args, "page_action_preview", None):
        command.extend(("--page-action-preview", args.page_action_preview))
    if getattr(args, "action_plan", None):
        command.append("--action-plan")
    if args.mode in VERIFIER_MODES or getattr(args, "next_read_policy", None):
        command.append("--verifier")
    if getattr(args, "next_read_policy", None):
        command.append("--next-read-binding")
    if getattr(args, "write_recovery", None) == "batch":
        command.append("--batch-recovery")
    if getattr(args, "identity_check", None):
        command.append("--identity-search")
    if getattr(args, "batch_write_feedback", None):
        command.extend(("--batch-write-feedback", args.batch_write_feedback))
    if getattr(args, "reuse_rejected_writes", False):
        command.append("--reuse-rejected-writes")
    if getattr(args, "search_scope_review", None):
        command.append("--search-scope-review")
    binding_mode = getattr(args, "retry_session_binding", None)
    if (getattr(args, "session_recovery", None) == "tool" or binding_mode == "hint"
            or getattr(args, "native_login_helper", False)):
        command.append("--session-recovery")
    if binding_mode == "native":
        command.append("--bind-session")
    if getattr(args, "observe_error_shape", False):
        command.append("--observe-error-shape")
    if getattr(args, "check_repeated_read_successor", False):
        command.append("--check-repeated-read-successor")
    if getattr(args, "reuse_read_session", False):
        command.append("--reuse-read-session")
    if getattr(args, "reuse_api_docs", False):
        command.append("--reuse-api-docs")
    if getattr(args, "reuse_supervisor_reads", False):
        command.append("--reuse-supervisor-reads")
    if getattr(args, "source_review", None):
        command.append("--count-native-dispatches")
    return command


def receive(worker):
    line = worker.stdout.readline()
    if not line:
        raise RuntimeError("AppWorld stopped before returning a response. See world.log.")
    return json.loads(line)


def world_command(worker, action):
    worker.stdin.write(json.dumps(action) + "\n")
    worker.stdin.flush()
    return receive(worker)


def execute(worker, code):
    return world_command(worker, {"code": code})


def acquire_pages(worker, pages):
    return world_command(worker, {"probe": pages})


def app_api_calls(code):
    try:
        parsed = ast.parse(code)
    except SyntaxError:
        return
    for node in ast.walk(parsed):
        if not isinstance(node, ast.Call):
            continue
        api = node.func
        if (isinstance(api, ast.Attribute) and isinstance(api.value, ast.Attribute)
                and isinstance(api.value.value, ast.Name) and api.value.value.id == "apis"):
            yield (api.value.attr, api.attr), node


def planned_apis(code):
    return {endpoint for endpoint, _ in app_api_calls(code)}


def pagination_evidence(receipts, docs, *, merge_page_sizes=False):
    """Identify read scopes with a witnessed full page and an unobserved successor."""
    scopes = {}
    epoch = 0
    observed_in = {}
    explicit_ranges = {}
    for row in receipts:
        key = row.get("app"), row.get("api")
        if merge_page_sizes and changes_page_state(row["method"], key, docs):
            epoch += 1
        if (row.get("method") != "get" or row.get("status") != 200
                or "list_length" not in row or "scope" not in row):
            continue
        position = page_position(row, docs)
        if position is None:
            continue
        index, limit = position
        query = (*key, row["path"], row["scope"])
        scope = (*query, limit)
        size = row["list_length"]
        scopes.setdefault(scope, {})[index] = size
        if merge_page_sizes:
            observed_in[scope, index] = epoch
            if "page_index" in row and "page_limit" in row and index >= 0 and 0 <= size <= limit:
                explicit_ranges.setdefault((query, epoch), {})[index, limit] = size
    pages = []
    for (app, api, path, identity, limit), observed in scopes.items():
        pending = sorted(index + 1 for index, size in observed.items()
                         if size >= limit and index + 1 not in observed)
        if merge_page_sizes:
            query = (app, api, path, identity)
            scope = (*query, limit)
            pending = [n for n in pending if not any(
                width > limit and offset * width <= n * limit <= offset * width + size
                and (offset * width + size >= (n + 1) * limit or size < width)
                for (offset, width), size in explicit_ranges.get(
                    (query, observed_in[scope, n - 1]), {}
                ).items()
            )]
        pages.append({
            "app": app, "api": api, "path": path, "scope": identity[:10],
            "scope_digest": identity,
            "limit": limit, "pages": observed, "unread_after_full_page": pending,
        })
    return pages


def before_commit(code, instruction, receipts, docs):
    if not COLLECTION_TASK.search(instruction):
        return []
    plans = planned_apis(code)
    writes = {app for app, api in plans if api not in ("login", "logout") and
              docs.get((app, api), {}).get("method") in APP_WRITES}
    if not writes:
        return []
    finish = ("supervisor", "complete_task") in plans
    pages = [page for page in pagination_evidence(receipts, docs)
             if finish or page["app"] in writes]
    if any(page["unread_after_full_page"] for page in pages):
        return sorted(pages, key=lambda page: not page["unread_after_full_page"])[:16]
    return []


def review_feedback(mode, code, pages):
    rendered = [{key: value for key, value in page.items()
                 if key not in ("unread_after_full_page", "scope_digest")}
                for page in pages]
    prompt = (
        "The following proposed cell is pending and has not run.\n"
        + FENCE + "python\n" + code + "\n" + FENCE +
        "\nActual read receipts, by API and request scope. Pages map page index to item count.\n"
        + json.dumps(rendered, ensure_ascii=False)
    )
    if mode in ("receipt", "probe", "reuse"):
        prompt += "\nThe following observations lack a next page after a full page:\n"
        for page in pages:
            if page["unread_after_full_page"]:
                prompt += (f"\n{page['app']}.{page['api']} (scope {page['scope']}): "
                           f"unobserved page_index {page['unread_after_full_page']}.")
        prompt += ("\nIf the pending action depends on a complete collection, first continue "
                   "the corresponding read with the same filters and page size. Recompute "
                   "affected values from the resulting collection before committing.")
    else:
        prompt += ("\nCheck the pending action against the original request and observed "
                   "state. If any assumption needs verification, obtain the relevant "
                   "information using a read-only next cell before committing.")
    return prompt + "\nReturn the next Python cell."


def commit_stage(code, docs):
    """Find a proposed submission or a write to an application, excluding authentication."""
    calls = planned_apis(code)
    if ("supervisor", "complete_task") in calls:
        return "submit"
    if any(app not in ("api_docs", "supervisor") and api not in ("login", "logout")
           and docs.get((app, api), {}).get("method") in APP_WRITES for app, api in calls):
        return "write"
    return None


def action_preview_target(code, docs):
    """Require a pending material action, including an explicit answer."""
    for endpoint, call in app_api_calls(code):
        if endpoint == ("supervisor", "complete_task"):
            if any(keyword.arg in ("answer", None) for keyword in call.keywords):
                return True
        elif (endpoint[0] not in ("api_docs", "supervisor") and endpoint[1] not in ("login", "logout")
              and docs.get(endpoint, {}).get("method") in APP_WRITES):
            return True
    return False


def commit_checkpoint(code, receipts, docs, reviewed_stages, review_on_page_gap, *, merge_page_sizes=False):
    stage = commit_stage(code, docs)
    if stage is None or stage in reviewed_stages:
        return None
    if review_on_page_gap and not commit_page_gaps(receipts, docs, merge_page_sizes=merge_page_sizes):
        return None
    return stage


def commit_page_gaps(receipts, docs, *, merge_page_sizes=False):
    return [page for page in pagination_evidence(receipts, docs, merge_page_sizes=merge_page_sizes)
            if page["app"] not in ("supervisor", "api_docs") and page["unread_after_full_page"]][-12:]


def can_reuse_page_review(code, pages, reviewed_pages, later_receipts, docs):
    """Skip a repeated pagination hold for an action-only submission."""
    if (not pages or pages != reviewed_pages
            or not re.fullmatch(r"apis\.supervisor\.complete_task\(\s*\)", code)):
        return False
    scopes = {(page["app"], page["api"], page["path"], page["scope_digest"]) for page in pages}
    saw_write = False
    for call in later_receipts:
        if call["method"] == "get":
            key = call.get("app"), call.get("api"), call.get("path"), call.get("scope")
            if key in scopes:
                return False
        elif call.get("api") not in ("login", "logout"):
            if not application_write(call, docs) or not 200 <= call.get("status", 0) < 300:
                return False
            saw_write = True
    return saw_write


def commit_evidence(receipts, docs, *, merge_page_sizes=False):
    """Summarize witnessed request outcomes without claiming the task is complete."""
    by_endpoint = {}
    last_write = {}
    last_read = {}
    for index, receipt in enumerate(receipts):
        app, api = receipt.get("app"), receipt.get("api")
        if not app or not api or app in ("supervisor", "api_docs") or api in ("login", "logout"):
            continue
        method = receipt["method"]
        reading = method == "get"
        label = f"{method.upper()} {app}.{api}"
        tallies = by_endpoint.setdefault(label, {})
        status = str(receipt.get("status", "dispatch error"))
        tallies[status] = tallies.get(status, 0) + 1
        if status.startswith("2"):
            (last_read if reading else last_write)[app] = index
    pages = [
        {"endpoint": f"{page['app']}.{page['api']}", "scope": page["scope"],
         "limit": page["limit"], "last_pages": dict(sorted(page["pages"].items())[-4:]),
         "unobserved_next_pages": page["unread_after_full_page"][:4]}
        for page in commit_page_gaps(receipts, docs, merge_page_sizes=merge_page_sizes)
    ]
    return {
        REQUEST_COUNTS: dict(list(by_endpoint.items())[-32:]),
        PAGE_GAPS: pages,
        WRITES_WITHOUT_LATER_READ: sorted(
            app for app, index in last_write.items() if last_read.get(app, -1) < index
        ),
    }


def commit_feedback(mode, stage, instruction, code, receipts, docs, *, merge_page_sizes=False):
    prompt = ("The proposed cell below has not run.\n\nUser request:\n" + instruction +
              "\n\nProposed cell:\n" + FENCE + "python\n" + code + "\n" + FENCE)
    if mode in COMMIT_RECEIPT_FIELDS:
        evidence = commit_evidence(receipts, docs, merge_page_sizes=merge_page_sizes)
        evidence = {field: evidence[field] for field in COMMIT_RECEIPT_FIELDS[mode]}
        if mode == "commit-page-check-history":
            for scope in evidence[PAGE_GAPS]:
                del scope["unobserved_next_pages"]
        prompt += ("\n\nNative request receipts for this episode:\n" +
                   json.dumps(evidence, ensure_ascii=False) +
                   "\nA success status acknowledges the endpoint call. The receipts alone "
                   "cannot show whether it used the right records or covered all requested targets.")
    if stage == "write":
        prompt += ("\n\nBefore writing, check that the source records support the selected targets, "
                   "values and scope. When an operation crosses apps, check the identity or key "
                   "used to match the source and destination. Check whether the endpoint and "
                   "arguments implement the whole requested change without extra changes.")
    else:
        prompt += ("\n\nBefore declaring completion, check whether all requested changes or computed "
                   "values are supported by what actually happened. Check for missed or failed "
                   "items. Pass an answer only if the user requested information. For operations "
                   "alone, omit it.")
    if mode in PAGE_CHECK_MODES:
        prompt += "\n\n" + PAGE_CHECK
    return (prompt + "\nIf a concrete uncertainty can change the result, use a read-only next "
            "cell to resolve it. If a correction is needed, return a suitable next cell. "
            "If the pending cell is already correct, repeat it so it can run. "
            "Return one Python cell.")


def search_scope_queries(pages, bound_reads, docs):
    """Resolve the text query for each witnessed gap from the observed API arguments."""
    queries = []
    for page in pages:
        endpoint = page["app"], page["api"]
        definition = docs.get(endpoint, {})
        if (definition.get("method") != "GET"
                or not any(p["name"] == "query" for p in definition.get("parameters", ()))):
            continue
        args = bound_reads.get((*endpoint, page["path"], page["scope_digest"]), {})
        query = args.get("query")
        if isinstance(query, str) and query.strip():
            queries.append({"endpoint": ".".join(endpoint), "scope": page["scope"],
                            "limit": page["limit"], "query": clip(query, 160)})
    return queries


def search_scope_feedback(mode, queries):
    if not queries:
        return ""
    text = (
        "\n\nA full text-search page shows that the search may have more candidates. "
        "Check that the query and your selection criteria match the requested set before paging. "
        "For a scoped request, use a documented structured filter or confirm the exact match "
        "in the returned fields. When the task needs the whole set, continue the relevant "
        "query to exhaustion."
    )
    if mode == "receipts":
        text += "\nText queries for the matching page receipts: " + json.dumps(queries, ensure_ascii=False)
    return text


def named_read_sources(instruction, docs):
    """Match explicitly named collections to documented, session-scoped list reads."""
    request = re.sub(r'"[^"]*"', " ", instruction.lower())
    request = re.sub(r"\btext conversations?\b", "text messages", request)
    source_prefix = r"\b(?:from|across|based on|as per|according to|using|in|on|of)\s+"
    source_prefix += r"(?:(?:my|our|the|your)\s+)?"
    sources = []
    for (app, api), definition in docs.items():
        if app in ("supervisor", "api_docs") or not read_requires_session((app, api), docs):
            continue
        if not any(p["name"] == "page_index" for p in definition.get("parameters", ())):
            continue
        verb, _, label = api.partition("_")
        words = label.split("_")
        if verb not in ("show", "search") or len(words) < 2:
            continue
        app_prefix = re.escape(app.replace("_", " ")) + r"\s+"
        prefix = source_prefix + "(?:" + app_prefix + ")?"
        phrase = " ".join(words)
        patterns = [prefix + re.escape(phrase) + r"\b"]
        if len(words) == 2 and words[1] == "library":
            # A coordinated source such as "song and album libraries" shares its head noun.
            collection = r"[a-z]+(?:\s*(?:,\s*(?:and\s+)?|\s+and\s+)[a-z]+)*"
            for match in re.finditer(prefix + "(" + collection + r")\s+librar(?:y|ies)\b", request):
                if words[0] in re.findall(r"[a-z]+", match[1]):
                    break
            else:
                match = None
            if not match:
                # The app qualifier distinguishes a collection the user owns from a general search.
                patterns.append(r"\bfrom\s+(?:my|our|your)\s+" + app_prefix + words[0] + r"s\b")
        else:
            match = None
        if match or any(re.search(pattern, request) for pattern in patterns):
            sources.append({"endpoint": f"{app}.{api}", "source": phrase,
                            "description": definition["description"]})
    return sources


def missing_read_sources(sources, receipts, *, competing_reads=None, proposed=()):
    covered = {f"{call.get('app')}.{call.get('api')}" for call in receipts
               if call.get("method") == "get" and call.get("status") == 200}
    covered.update(".".join(endpoint) for endpoint in proposed)
    competitors = None
    if competing_reads is not None:
        if any(call.get("method", "").upper() in APP_WRITES
               and call.get("api") not in ("login", "logout") for call in competing_reads):
            return []
        competitors = {call["app"] for call in competing_reads
                       if call.get("method") == "get" and call.get("status") == 200
                       and "list_length" in call and "app" in call}
        # Reading one of the named collections is progress on the right sources.
        competitors.difference_update(source["endpoint"].split(".", 1)[0] for source in sources
                                      if source["endpoint"] in covered)
    return [source for source in sources if source["endpoint"] not in covered
            and (competitors is None or source["endpoint"].split(".", 1)[0] in competitors)][:4]


def source_review_text(mode, event):
    text = ""
    if event["trigger"] == "read":
        text += ("\n\nCheck whether the records just read come from the collection named "
                 "in the user request before using them to decide the result.")
    if mode == "receipts":
        text += (
            "\n\nThe user request names these possible source collections. "
            "The receipts contain no successful read from these endpoints:\n"
            + json.dumps(event["missing"], ensure_ascii=False)
            + "\nIf the result depends on one of these collections, read that source with its "
            "documented API before you page through a different collection or commit. "
            "Use the rows returned to decide the requested selection."
        )
    return text


def cursor_feedback(offers):
    return (
        "\n\nPage cursors for those exact queries:\n" + json.dumps(offers, ensure_ascii=False)
        + "\nIf the pending action needs all matches from a cursor, call "
        f'r = egab_read_pages("{offers[0]["cursor"]}", max_pages=8) with the relevant cursor ID. '
        "It returns r['items'] from the start of that query, including pages already read. "
        "If r['complete'] is false, call the same cursor again before relying on the full list. "
        "Use the returned items directly when recomputing the targets or answer."
    )


def page_action_preview_instruction(offers):
    return (
        "\n\nPage cursors for those exact queries:\n" + json.dumps(offers, ensure_ascii=False)
        + "\nThe runtime can recompute one target selection or answer on the observed pages and one "
        "new page from a cursor. The result will help decide how to revise the held cell."
    )


def page_action_preview_regex(offers):
    cursors = "|".join(re.escape(offer["cursor"]) for offer in offers)
    expression = r'"(?:[^"\\\n]|\\["\\])*"'
    call = rf'egab_preview_page_action\("(?:{cursors})", {expression}\)'
    skip = rf'print\("Skip: [^"\\\n]+"\)'
    return FENCE + r"python\n(?:" + call + "|" + skip + r")\n" + FENCE


def page_action_planner_input(instruction, code, offers):
    return [{
        "role": "user",
        "content": (
            "Write a Python expression to check a pending app action against a larger result set. "
            "The runtime calls the same expression on the already seen records and after adding one "
            "more page. Use the variable rows for the list of records and use literals for task "
            "conditions. Select the cursor whose additional result could change the pending action. "
            "Return a single fenced Python cell calling egab_preview_page_action.\n\n"
            "Example: When the task is to remove all archived emails and p1 supplies inbox rows, "
            "return egab_preview_page_action(\"p1\", \"[r['email_id'] for r in rows if r['archived']]\"). "
            "If the user requested a count, return the appropriate count expression. The expression "
            "must compute the write targets, values, or submitted answer using the fields in the "
            "bound query's example row. If a query cannot affect the action, return "
            'print("Skip: the query cannot affect the action") with the concrete reason.\n\n'
            + json.dumps({"request": instruction, "held_cell": code, "choices": offers}, ensure_ascii=False)
        ),
    }]


def repair_react_example(template):
    """Fix two broken steps in the upstream AppWorld ReAct demonstration."""
    replacements = (
        ('spotify_password = [account_password["account_name"] == "spotify" '
         'for account_password in passwords][0]["password"]',
         'spotify_password = [account_password["password"] for account_password in passwords '
         'if account_password["account_name"] == "spotify"][0]'),
        ("\nprint(login_result)\n", '\nspotify_access_token = login_result["access_token"]\nprint(login_result)\n'),
    )
    for old, corrected in replacements:
        if template.count(old) != 1:
            raise ValueError("--repair-react-example expects the original AppWorld ReAct demonstration")
        template = template.replace(old, corrected, 1)
    return template


def omit_react_example(template):
    """Retain the official environment instructions and live task, omitting the worked conversation."""
    introduction, example, demonstration = template.partition(" Let's start with the task\n")
    _, rules, instructions = demonstration.partition("\nUSER:\n**Key instructions**:")
    example_warning = (
        "- Remember that the email addresses, access tokens and variables "
        "(e.g. spotify_password) in the example above are not valid anymore."
    )
    if not example or not rules or example_warning not in instructions or "{{ instruction }}" not in instructions:
        raise ValueError("--omit-react-example expects the original AppWorld ReAct prompt")
    instructions = instructions.replace(example_warning, "- The live Python session starts with no task variables.", 1)
    return introduction + "\n" + rules + instructions


COMPACT_REACT_EXAMPLE = """\
Example task: How many playlists do I have in my Spotify playlist library?
Example account email: listener@example.test

ASSISTANT:
```python
spec = apis.api_docs.show_api_doc(app_name="spotify", api_name="login")
print([(p["name"], p["description"]) for p in spec["parameters"]])
```

USER:
Output:
```
[('username', 'Your account email.'), ('password', 'Your account password.')]
```

ASSISTANT:
```python
passwords = apis.supervisor.show_account_passwords()
spotify_password = next(row["password"] for row in passwords if row["account_name"] == "spotify")
spotify_token = apis.spotify.login(username="listener@example.test", password=spotify_password)["access_token"]
```

USER:
Output:
```
Execution successful.
```

ASSISTANT:
```python
spec = apis.api_docs.show_api_doc(app_name="spotify", api_name="show_playlist_library")
print([(p["name"], p["default"]) for p in spec["parameters"]])
```

USER:
Output:
```
[('access_token', None), ('is_public', None), ('page_index', 0), ('page_limit', 5)]
```

ASSISTANT:
```python
count = 0
page_index = 0
while True:
    page = apis.spotify.show_playlist_library(access_token=spotify_token, page_index=page_index)
    count += len(page)
    if len(page) < 5:
        break
    page_index += 1
print(count)
```

USER:
Output:
```
23
```

ASSISTANT:
```python
apis.supervisor.complete_task(answer=count)
```

USER:
Output:
Marked the active task complete.
"""


def compact_react_example(template):
    """Keep a short tool-use example between the original introduction and rules."""
    introduction, marker, demonstration = template.partition(" Let's start with the task\n")
    _, rules, instructions = demonstration.partition("\nUSER:\n**Key instructions**:")
    if not marker or not rules or "{{ instruction }}" not in instructions:
        raise ValueError("--compact-react-example expects the original AppWorld ReAct prompt")
    return introduction + "\n\n" + COMPACT_REACT_EXAMPLE + rules + instructions


def prompt_messages(template, task, guided_docs=None):
    from jinja2 import Template

    text = Template(template.lstrip()).render(
        instruction=task["instruction"], main_user=task["supervisor"],
        app_descriptions=json.dumps([
            {"name": name, "description": description}
            for name, description in task["app_descriptions"].items()
        ], indent=1),
    )
    pieces = re.split(r"(?m)^(USER|ASSISTANT|SYSTEM):\n", text)
    messages = [
        {"role": role.lower(), "content": content}
        for role, content in zip(pieces[1::2], pieces[2::2])
    ]
    if guided_docs is not None:
        endpoints = {}
        for app, api in guided_docs:
            if app in task["app_descriptions"] or app in ("api_docs", "supervisor"):
                endpoints.setdefault(app, []).append(api)
        index = "\n".join(f"{app}: {', '.join(names)}" for app, names in endpoints.items())
        messages[-1]["content"] += "\n\n" + GUIDED_ACTOR + index
        messages[-1]["content"] += "\n\nCurrent request:\n" + task["instruction"]
    return messages


def model_call(args, messages, *, prefix_size, on_trim=None, thinking_budget=None, action_regex=None):
    if __package__:
        from .appworld_chat import open_chat
    else:
        from appworld_chat import open_chat

    request = urllib.request.Request(
        args.api_base.rstrip("/") + "/chat/completions",
        data=json.dumps({
            "model": args.model, "messages": messages, "temperature": 0,
            "seed": args.seed, "max_tokens": args.output_tokens,
            "chat_template_kwargs": {"enable_thinking": args.thinking or thinking_budget is not None},
            **({"thinking_token_budget": thinking_budget} if thinking_budget is not None else {}),
            **({"structured_outputs": {"regex": action_regex}} if action_regex else {}),
        }).encode(),
        headers={"Content-Type": "application/json"},
    )
    with open_chat(
        request, urllib.request.urlopen, prefix_size=prefix_size, timeout=240, on_trim=on_trim,
    ) as response:
        body = json.load(response)
    if body.get("model") != args.model or "usage" not in body:
        raise RuntimeError("Unexpected model identity or missing model usage")
    choice = body["choices"][0]
    return choice["message"].get("content") or "", body["usage"], choice.get("finish_reason")


def extract_code(completion):
    block = re.search(r"(?ms)^" + FENCE + r"python[ \t]*\n(.*?)^" + FENCE, completion)
    if block:
        return block[1].strip(), completion[:block.end()]
    return "", completion


def reference_steps(args, task_id):
    for directory in getattr(args, "reference", ()):
        case = directory / task_id
        if (case / "summary.json").exists():
            return [json.loads(line) for line in
                    (case / "trajectory.jsonl").read_text().splitlines()]
    if getattr(args, "reference", ()):
        raise FileNotFoundError(f"No completed ReAct trajectory for {task_id}")
    return []


def trim_history(history):
    while sum(len(message["content"]) for message in history) > 42000:
        del history[:2]


def discard_history_pairs(history, count):
    if type(count) is not int or count < 0 or (count and 2 * count >= len(history)):
        raise ValueError("Context recovery must preserve the latest actor turn")
    del history[:2 * count]


def actor_messages(initial, history, empty_actions):
    messages = initial + history
    if empty_actions:
        feedback = (
            "The previous reply contained no complete Python cell. No code was executed. "
            "Continue from the last tool result. Start your reply with " + FENCE + "python on its own line, "
            "put a short next action in that cell, and close the fence. Start with the code block."
        )
        if empty_actions > 1:
            feedback += (f" Recovery attempt {empty_actions}: use a single short action. "
                         "If you cannot complete the request, report failure using the documented completion API.")
        messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n\n" + feedback}
    return messages


def verification_prompt(args, task, history, code, stage, receipts):
    observed = commit_evidence(receipts, args.docs)
    evidence = {REQUEST_COUNTS: observed[REQUEST_COUNTS]}
    if args.mode == "verify-pages":
        evidence[PAGE_GAPS] = observed[PAGE_GAPS]
    transcript = "\n\n".join(message["content"] for message in history)[-30000:]
    index = "\n".join(f"{app}.{api}" for app, api in sorted(args.docs))
    return [{"role": "user", "content": (
        "Independently check the proposed AppWorld action. Verify that the target, selection, "
        "values and action match the task. Before completion, check for omitted actions or an "
        "incomplete answer. Use the actor's observations first. If the evidence is insufficient, "
        "you can print a focused read-only query as a single fenced Python cell. The actor's "
        "earlier variables are visible. Query results will follow. Writes, login and completion "
        "are blocked in observations. " + PAGE_CHECK + "\n\n"
        "When ready, reply with DECISION: APPROVE or DECISION: REJECT on its own line and "
        "OBSERVE: one short statement of the evidence. Reject only if a concrete mismatch "
        "is supported by observations. If rejecting, give the actor the specific observation "
        "or read it needs to revise the code. Default to approve if the evidence cannot decide. "
        "Reply with a cell or a decision on each turn.\n\n"
        f"Task\n{task}\n\nPublic API names\n{index}\n\nActor trajectory\n{transcript}\n\n"
        f"Proposed {stage} cell\n{FENCE}python\n{code}\n{FENCE}\n\n"
        f"Observed request receipts\n{json.dumps(evidence, ensure_ascii=False)}"
    )}]


def verify_proposal(args, worker, task, history, code, stage, receipts, remaining_apis, rounds):
    messages = verification_prompt(args, task, history, code, stage, receipts)
    records = []
    for _ in range(rounds):
        response, usage, finish = model_call(args, messages, prefix_size=1)
        cell, retained = extract_code(response)
        decision = re.search(r"(?mi)^DECISION:\s*(APPROVE|REJECT)[ \t]*$", response)
        note = re.search(r"(?mis)^OBSERVE:[ \t]*(\S.*)", response)
        record = {"response": response, "usage": usage, "finish_reason": finish,
                  "code": cell, "api_calls": [], "remaining_apis": remaining_apis}
        records.append(record)
        if decision and not cell and note:
            return {"rounds": records, "decision": decision[1].lower(), "note": clip(note[1], 2400)}
        if cell and not decision:
            probe = world_command(worker, {"observe": cell})
            record.update(probe)
            remaining_apis = probe["remaining_apis"]
            follow = cell_observation({**probe, "observation": clip(probe["observation"], 4000)})
        else:
            follow = "Return one fenced Python observation or a decision and an OBSERVE note."
        messages += [{"role": "assistant", "content": retained}, {"role": "user", "content": follow}]
        if not remaining_apis:
            break
    return {"rounds": records, "decision": "approve", "note": "", "budget_default": True}


def application_write(receipt, docs):
    app, api = receipt.get("app"), receipt.get("api")
    method = receipt["method"].upper()
    if (app not in ("supervisor", "api_docs", "admin") and api not in ("login", "logout")
            and method in APP_WRITES and docs.get((app, api), {}).get("method") == method):
        return f"{method} {app}.{api}"
    return None


def native_write_outcome(endpoint, response):
    """Record the native result before the requester can raise an exception."""
    try:
        body = response.json()
    except ValueError:
        body = None
    message = body.get("message") if isinstance(body, dict) else None
    if message is None and isinstance(body, dict) and isinstance(body.get("detail"), dict):
        message = body["detail"].get("message")
    return {"endpoint": endpoint, "status": response.status_code,
            "message": clip(message, 160) if isinstance(message, str) else None}


def batch_write_feedback_event(result, prompted_endpoints, mode):
    if result["complete"] or not result["remaining_apis"]:
        return None
    by_endpoint = {}
    for outcome in result.get("native_write_outcomes", ()):
        endpoint = outcome["endpoint"]
        if endpoint not in prompted_endpoints:
            by_endpoint.setdefault(endpoint, Counter())[outcome["status"], outcome["message"]] += 1
    reports = []
    for endpoint, counts in by_endpoint.items():
        groups = {200 <= status < 300 for status, _ in counts}
        if len(groups) == 2:
            reports.append({"endpoint": endpoint, "responses": [
                {"status": status, "message": message, "count": count}
                for (status, message), count in counts.most_common(6)
            ]})
    if not reports:
        return None
    event = {"mode": mode, "reports": reports}
    if mode == "progress":
        event["interrupted"] = result["observation"].startswith("Execution failed.")
    return event


def batch_write_feedback_text(event):
    endpoints = ", ".join(report["endpoint"] for report in event["reports"])
    text = (
        f"\n\nThis cell received both successful and rejected responses from {endpoints}. "
        "Earlier successful writes can persist. Check the API's actual success response and "
        "separate completed targets from remaining targets before retrying. A rejection can "
        "mean a target already has the requested state. Continue only with targets that still "
        "need a change."
    )
    if event["mode"] in ("receipts", "progress"):
        text += ("\nNative write responses from this cell, grouped by HTTP status and message: "
                 + json.dumps(event["reports"], ensure_ascii=False))
    if event["mode"] == "progress":
        if event["interrupted"]:
            text += "\nThe cell stopped early. Later statements and loop iterations may still need to run."
        text += (
            "\nThese counts cover only requests that ran. Reuse the full planned target list and account "
            "for each target before submitting. Use egab_write_history(app, endpoint, access_token=token) "
            "with the app and API names as strings and the same token as the write. Omit the token for "
            "a public API. It returns the observed write results for that API and token in this episode, "
            "each with arguments, status, and message. Use the arguments to identify completed targets "
            "and carry out any remaining actions."
        )
    return text


def tool_feedback_event(result, docs, mode):
    """Expose confirmed request outcomes and the schema of a failed call."""
    if result["complete"] or not result["remaining_apis"]:
        return None
    application_calls = [
        r for r in result["api_calls"]
        if (r.get("app"), r.get("api")) in docs
        and r["app"] not in {"admin", "api_docs", "supervisor"}
        and r["api"] not in {"login", "logout"}
    ]
    failed = [
        r for r in application_calls
        if (r.get("status") or 0) >= 400
        or r.get("exception") not in {None, "NumRequestsLimitError"}
    ]
    if not failed:
        return None

    last = failed[-1]
    endpoint = last["app"], last["api"]
    acknowledged = [r for r in application_calls if 200 <= (r.get("status") or 0) < 300]
    return {
        "mode": mode,
        "failed_call": {
            "endpoint": ".".join(endpoint), "method": last["method"].upper(), "path": last["path"],
            "http_status": last.get("status"), "exception": last.get("exception"),
            "required_parameters": [p["name"] for p in docs[endpoint]["parameters"]
                                    if p["required"] and p["name"] != "access_token"],
        },
        "failed_attempts": len(failed),
        "acknowledged_calls": len(acknowledged),
        "recent_acknowledgements": [
            {"endpoint": f"{r['app']}.{r['api']}", "method": r["method"].upper(),
             "path": r["path"], "http_status": r["status"]}
            for r in acknowledged[-6:]
        ],
    }


def tool_feedback_text(event):
    text = (
        "\n\nReview the last cell's tool outcomes before continuing. If a request failed, "
        "use its native result and the public API definition to decide how to proceed. "
        "Account for changes already acknowledged and verify any unresolved target when needed."
    )
    if event["mode"] == "receipts":
        evidence = {key: value for key, value in event.items() if key != "mode"}
        text += "\nRecorded tool evidence from this cell\n" + json.dumps(evidence, ensure_ascii=False)
    return text


def write_recovery_event(result, prior_receipts, reviewed_writes, docs, mode):
    calls = result["api_calls"]
    if (not calls or result["complete"] or not result["remaining_apis"]
            or not result["observation"].startswith("Execution failed.")):
        return None
    last = calls[-1]
    endpoint = application_write(last, docs)
    if (not endpoint or endpoint in reviewed_writes or 200 <= last.get("status", 0) < 300
            or ("status" not in last and "exception" not in last)):
        return None
    event = {"endpoint": endpoint}
    if mode == "batch":
        # A batch may stop on its first target if the target is already in the requested state.
        repeated = sum(application_write(call, docs) == endpoint for call in calls) > 1
        if not repeated:
            try:
                detail = json.loads(result["observation"].rstrip().splitlines()[-1])
            except ValueError:
                return None
            message = detail.get("message") if isinstance(detail, dict) else None
            if not isinstance(message, str) or not re.search(r"\balready\b", message, re.I):
                return None
        event["batch_tool"] = True
    if mode not in ("receipts", "batch"):
        return event
    summary = {}
    confirmed_paths = []
    for call in calls:
        label = application_write(call, docs)
        if not label:
            continue
        confirmed = 200 <= call.get("status", 0) < 300
        totals = summary.setdefault(label, {"confirmed": 0, "unconfirmed": 0})
        totals["confirmed" if confirmed else "unconfirmed"] += 1
        if confirmed and label == endpoint:
            confirmed_paths.append(call["path"])
    event["receipts"] = {
        "interrupted_write": {"endpoint": endpoint, "path": clip(last["path"], 180)},
        "writes_in_this_cell": summary,
        "confirmed_path_examples_in_this_cell_for_interrupted_endpoint": [
            clip(path, 180) for path in dict.fromkeys(confirmed_paths[-8:])
        ],
        "earlier_confirmed_calls_to_interrupted_endpoint": sum(
            200 <= call.get("status", 0) < 300 and application_write(call, docs) == endpoint
            for call in prior_receipts
        ),
    }
    return event


def login_recovery_event(result, prompted_apps, docs):
    """Surface the documented username field after a native login rejection."""
    calls = result["api_calls"]
    observation = result["observation"]
    if (not calls or result["complete"] or not result["remaining_apis"]
            or not observation.startswith("Execution failed.")):
        return None
    last = calls[-1]
    app = last.get("app")
    if (last.get("api") != "login" or last["method"] != "post" or app in prompted_apps
            or not last.get("exception")):
        return None
    # The pinned requester raises before returning the response to our dispatcher.
    if observation.rstrip().splitlines()[-2:-1] != ["Exception: Response status code is 401:"]:
        return None
    definition = docs.get((app, "login"), {})
    if definition.get("path") != last["path"] or definition.get("method") != "POST":
        return None
    for parameter in definition.get("parameters", ()):
        if parameter["name"] == "username" and parameter.get("description"):
            return {"app": app, "username_description": parameter["description"]}
    return None


def execution_error_key(code, result):
    observation = result["observation"].rstrip()
    if not code.strip() or not observation.startswith("Execution failed. Traceback:"):
        return None
    status = re.search(r"(?m)^Exception: Response status code is (\d{3}):$", observation)
    calls = result["api_calls"]
    last = calls[-1] if calls else {}
    endpoint = (last["app"], last["api"]) if status and last.get("exception") and "app" in last else None
    return code.strip(), observation.splitlines()[-1].strip(), status[1] if status else None, endpoint


def actor_cell_requests(step):
    automatic = step.get("read_successor", {}).get("api_attempts", 0)
    return step["api_calls"][:-automatic] if automatic else step["api_calls"]


def repeated_read_event(previous, current, docs):
    if (previous is None or current["step"] != previous["step"] + 1
            or previous.get("pending") or current.get("pending")
            or not current["code"].strip() or current["code"] != previous["code"]
            or current["observation"] != previous["observation"]
            or current["observation"].startswith("Execution failed.")):
        return None
    calls = actor_cell_requests(current)
    if len(calls) != 1 or calls != actor_cell_requests(previous):
        return None
    call, = calls
    endpoint = call.get("app"), call.get("api")
    if (call.get("status") != 200 or call.get("exception") or "scope" not in call
            or changes_page_state(call["method"], endpoint, docs) or docs[endpoint].get("method") != "GET"):
        return None
    event = {"endpoint": list(endpoint)}
    position = page_position(call, docs)
    if position and position[0] >= 0 and "list_length" in call:
        index, limit = position
        event.update(page_index=index, page_limit=limit, items=call["list_length"])
    return event


def repeated_read_successor(event, call):
    if "page_index" not in event or event["items"] < event["page_limit"]:
        return None
    return {
        "app": call["app"], "api": call["api"], "path": call["path"],
        "scope": call["scope"][:10], "scope_digest": call["scope"],
        "limit": event["page_limit"], "pages": {str(event["page_index"]): event["items"]},
        "unread_after_full_page": [event["page_index"] + 1],
    }


def repeated_read_text(event, successor=None):
    endpoint = ".".join(event["endpoint"])
    text = f"\n\nThe same cell called {endpoint} and returned the same output twice in a row. "
    if "page_index" not in event:
        return text + "Use the observed result or API specification to choose a different next action."
    page, limit, items = event["page_index"], event["page_limit"], event["items"]
    text += f"The repeated page had page_index={page}, page_limit={limit}, and {items} items. "
    if successor:
        if "items" in successor:
            return text + (
                f"The runtime checked page_index={successor['page_index']} with the same query. "
                f"It returned {successor['items']} items in the Python list egab_next_page. "
                "Use this list with the repeated page to make progress on the task."
                "\nObserved next page:\n" + FENCE + "\n" + successor["output"] + "\n" + FENCE
            )
        text += "The runtime could not obtain a list from the next page. "
    if items >= limit:
        return text + (
            "If the request needs more items, keep the filters and ordering, "
            f"set page_index={page + 1}, and accumulate the items you need. "
            "Otherwise use the data you already observed."
        )
    return text + "Use these results or revise the query if the page does not contain what you need."


def execution_recovery_event(error, result, docs):
    _, detail, status, endpoint = error
    if endpoint:
        event = {"kind": "api_rejection", "endpoint": list(endpoint), "status": int(status)}
        if event["status"] == 401 and endpoint[1] == "login":
            parameters = docs.get(endpoint, {}).get("parameters", ())
            for parameter in parameters:
                if parameter["name"] == "username" and parameter.get("description"):
                    event["username_description"] = parameter["description"]
                    break
    elif detail.startswith("NameError:"):
        event = {"kind": "undefined_name"}
    elif detail.startswith(("TypeError:", "KeyError:", "IndexError:")):
        event = {"kind": "response_shape"}
    else:
        event = {"kind": "execution_error"}
    if any(200 <= call.get("status", 0) < 300 and application_write(call, docs)
           for call in result["api_calls"]):
        event["confirmed_writes"] = True
    return event


def execution_recovery_text(event):
    if count := event.get("compacted_failures"):
        text = (f"\n\nThe same Python cell returned this failure {count} times in a row. "
                "The latest failure is shown above. Change the next cell.")
    else:
        text = "\n\nThe same Python cell failed with the same error twice in a row. Change the next cell."
    if event.get("confirmed_writes"):
        text += " Some writes succeeded before the error. Check the current state before repeating any write."
    kind = event["kind"]
    if kind == "undefined_name":
        return text + (
            " Example variables are not initialized in this task. Define the missing name from "
            "this task's tool output in a short cell before you use it. For a login token, save "
            "the access_token field from the current app's successful login response."
        )
    if kind == "response_shape":
        return text + " Inspect the actual result and check its type and fields before indexing it."
    if kind == "api_rejection":
        app, api = event["endpoint"]
        if description := event.get("username_description"):
            return text + (
                f" The public {app}.login API describes username as {description!r}. "
                "Use the matching field from the current user's profile and the password for this app."
            )
        if event["status"] == 401:
            return text + (
                f" Check the authentication argument for {app}.{api} in the public API docs. "
                "Use the access_token from a successful login for this app."
            )
        return text + (
            f" Use apis.api_docs.show_api_doc(app_name={app!r}, api_name={api!r}) to check "
            "the accepted arguments, then change the rejected call."
        )
    return text + " Isolate the failing expression in a short cell and check its inputs."


def lookup_shape_receiver(node, frame):
    """Resolve a name or a literal index into a builtin container without evaluating actor code."""
    if isinstance(node, ast.Name):
        return frame.f_locals.get(node.id, frame.f_globals.get(node.id))
    if not isinstance(node, ast.Subscript) or not isinstance(node.slice, ast.Constant):
        return None
    value = lookup_shape_receiver(node.value, frame)
    index = node.slice.value
    if type(value) is dict and (type(index) is str or type(index) is int):
        return next((item for key, item in value.items() if type(key) is type(index) and key == index), None)
    if ((type(value) is list or type(value) is tuple) and type(index) is int
            and -len(value) <= index < len(value)):
        return value[index]
    return None


def describe_shape(value, *, sample=True):
    value_type = type(value)
    if value_type is dict:
        keys = [key for key in value if type(key) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}", key)]
        return {"type": "dict", "keys": keys[:12], "length": len(value)}
    if value_type is list or value_type is tuple:
        info = {"type": value_type.__name__, "length": len(value)}
        if value and sample and (first := describe_shape(value[0], sample=False)):
            info["first_item"] = first
        return info
    for scalar in (str, int, float, bool):
        if value_type is scalar:
            return {"type": scalar.__name__}
    return None


def observe_error_shape(code, execution):
    """Describe the actual receiver of an indexing or attribute error in the current cell."""
    code = code.strip()
    if sys.version_info < (3, 11) or execution is None or execution.info.raw_cell != code:
        return None
    error = execution.error_in_exec
    if type(error) not in (TypeError, KeyError, IndexError, AttributeError) or not error.__traceback__:
        return None
    tail = error.__traceback__
    cell_name = None
    while True:
        filename = tail.tb_frame.f_code.co_filename
        if cell_name is None and filename.startswith("<ipython-input-"):
            cell_name = filename
        if tail.tb_next is None:
            break
        tail = tail.tb_next
    if filename != cell_name:
        return None
    location = traceback.extract_tb(tail, limit=1)[0]
    span = location.lineno, location.end_lineno, location.colno, location.end_colno
    operation = ast.Attribute if type(error) is AttributeError else ast.Subscript
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, operation) and (node.lineno, node.end_lineno, node.col_offset, node.end_col_offset) == span:
            if isinstance(node.value, ast.Name) and type(error) is AttributeError and error.name == node.attr:
                # An inlined comprehension may already have restored the outer name.
                receiver = error.obj
            else:
                receiver = lookup_shape_receiver(node.value, tail.tb_frame)
            shape = describe_shape(receiver)
            if shape:
                return {"receiver": ast.unparse(node.value), "shape": shape}
            break
    return None


def required_arguments_event(error, result, docs):
    if error is None or error[2] != "422" or error[3] not in docs:
        return None
    code, _, _, endpoint = error
    body = result["observation"].partition("\nException: Response status code is 422:\n")[2]
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str):
        return None
    names = set(re.findall(r"(?im)^([a-z_]\w*): field required\.?[ \t]*$", message))
    parameters = {p["name"]: p for p in docs[endpoint].get("parameters", ())}
    missing = [{key: parameter[key] for key in ("name", "type", "description", "constraints") if key in parameter}
               for name, parameter in parameters.items() if name in names]
    if not missing:
        return None

    event = {"endpoint": list(endpoint), "missing": missing}
    calls = [call for called, call in app_api_calls(code) if called == endpoint]
    if len(calls) == 1:
        unknown = [kw.arg for kw in calls[0].keywords if kw.arg is not None and kw.arg not in parameters]
        if unknown:
            event["undocumented_keywords_in_cell"] = unknown
    if any(200 <= call.get("status", 0) < 300 and application_write(call, docs) for call in result["api_calls"]):
        event["confirmed_writes"] = True
    return event


def required_arguments_text(event):
    app, api = event["endpoint"]
    text = (
        f"\n\nThe native {app}.{api} call was rejected for missing arguments. "
        "Use the exact documented keywords and supply values from the current task.\n"
        + json.dumps(event["missing"], ensure_ascii=False)
    )
    if unknown := event.get("undocumented_keywords_in_cell"):
        text += "\nKeywords in the cell absent from the public signature: " + ", ".join(unknown) + "."
    if event.get("confirmed_writes"):
        text += " Earlier writes succeeded. Check their state before retrying any write."
    return text


def login_profile_field(docs, app):
    login = docs.get((app, "login"), {})
    fields = {item["name"]: item.get("description") for item in login.get("parameters", ())}
    if login.get("method") != "POST" or "password" not in fields:
        return None
    return {"Your account email.": "email", "Your account phone_number.": "phone_number"}.get(fields.get("username"))


def login_in_world(request, docs, app):
    """Use the current simulator profile and the documented native login."""
    field = login_profile_field(docs, app) if isinstance(app, str) else None
    if not field:
        raise ValueError("Choose an app with a documented account login.")
    profile = request("supervisor", "show_profile")
    passwords = request("supervisor", "show_account_passwords")
    password = next((item["password"] for item in passwords if item["account_name"] == app), None)
    if password is None:
        raise ValueError(f"The current profile has no account password for {app}.")
    return request(app, "login", username=profile[field], password=password)["access_token"]


def session_endpoint(docs, endpoint):
    if endpoint not in docs or not login_profile_field(docs, endpoint[0]):
        return ()
    if endpoint[1] == "login":
        return ("username", "password")
    if any(item["name"] == "access_token" for item in docs[endpoint].get("parameters", ())):
        return ("access_token",)
    return ()


def missing_session_app(code, observation, detail, docs):
    missing = re.fullmatch(r"NameError: name '([A-Za-z_]\w*)' is not defined", detail)
    frames = re.findall(r'(?m)^\s*File "<python-input>", line (\d+),', observation)
    if not missing or not frames:
        return None
    line = int(frames[0])

    def mentions(node, name):
        return any(isinstance(part, ast.Name) and part.id == name and isinstance(part.ctx, ast.Load)
                   for part in ast.walk(node))

    calls = []
    for endpoint, call in app_api_calls(code):
        names = session_endpoint(docs, endpoint)
        calls.extend((endpoint[0], call, keyword.value) for keyword in call.keywords if keyword.arg in names)
    candidates = {app for app, call, argument in calls
                  if call.lineno <= line <= call.end_lineno and mentions(argument, missing[1])}
    if not candidates and calls:
        # A failed assignment can feed a later login in the same cell.
        for assignment in ast.walk(ast.parse(code)):
            if (isinstance(assignment, ast.Assign) and assignment.lineno <= line <= assignment.end_lineno
                    and len(assignment.targets) == 1 and isinstance(assignment.targets[0], ast.Name)
                    and mentions(assignment.value, missing[1])):
                name = assignment.targets[0].id
                candidates.update(app for app, call, argument in calls
                                  if call.lineno > assignment.end_lineno and mentions(argument, name))
    return next(iter(candidates)) if len(candidates) == 1 else None


def session_recovery_event(error, result, offered, docs, mode):
    if error is None or result["complete"] or result["remaining_apis"] < 3:
        return None
    code, detail, status, endpoint = error
    if status == "401" and endpoint and session_endpoint(docs, endpoint):
        app, name = endpoint
        kind = "rejected_login" if name == "login" else "rejected_access"
    elif detail.startswith("NameError:"):
        app = missing_session_app(code, result["observation"], detail, docs)
        kind = "missing_binding"
    else:
        return None
    if not app or app in offered:
        return None
    return {"app": app, "kind": kind, "mode": mode, "profile_field": login_profile_field(docs, app)}


def session_recovery_text(event):
    app, field = event["app"], event["profile_field"]
    token = f"{app}_access_token"
    if event["mode"] == "tool":
        login = f"{token} = egab_login({app!r})"
    else:
        login = (
            "egab_profile = apis.supervisor.show_profile()\n"
            "egab_accounts = apis.supervisor.show_account_passwords()\n"
            f"egab_password = next(row['password'] for row in egab_accounts if row['account_name'] == {app!r})\n"
            f"{token} = apis.{app}.login(username=egab_profile[{field!r}], password=egab_password)['access_token']"
        )
    return (
        f"\n\nTo log in to {app} as the current task user, run this code in a separate cell.\n"
        f"{FENCE}python\n{login}\nprint({app + ' login succeeded'!r})\n{FENCE}\n"
        f"After login succeeds, use access_token={token} in the {app} API call. "
        "If earlier calls in the failed cell succeeded, check what is still needed before repeating them."
    )


def missing_session_binding(error, result, docs):
    """Identify a missing variable directly used as one app's access token."""
    if error is None or result["api_calls"] or result["remaining_apis"] < 3:
        return None
    code, detail, _, _ = error
    missing = re.fullmatch(r"NameError: name '([A-Za-z_]\w*)' is not defined", detail)
    frames = re.findall(r'(?m)^\s*File "<python-input>", line (\d+),', result["observation"])
    if not missing or not frames:
        return None
    name, line = missing[1], int(frames[-1])
    if name == "egab_login":
        return None
    apps = {
        endpoint[0] for endpoint, call in app_api_calls(code)
        if call.lineno <= line <= call.end_lineno and endpoint[1] != "logout"
        and session_endpoint(docs, endpoint) == ("access_token",)
        and any(kw.arg == "access_token" and isinstance(kw.value, ast.Name) and kw.value.id == name
                for kw in call.keywords)
    }
    if len(apps) == 1:
        return {"app": apps.pop(), "name": name}
    return None


def session_binding_text(event):
    app, name = event["app"], event["name"]
    if "bound" in event:
        if event["bound"]:
            return f"\n\nLogged in to {app} as the current task user. `{name}` is now defined. Retry the failed access."
        return f"\n\nThe login to {app} did not establish `{name}`. Check the public login documentation before retrying."
    return (
        f"\n\n`{name}` is missing in this Python session. Run this cell first.\n"
        f"{FENCE}python\n{name} = egab_login({app!r})\n{FENCE}\n"
        f"The tool logs in as the current task user. Then use `{name}` in the {app} API call."
    )


def bind_session_variable(request, namespace, docs, binding):
    name, app = binding["name"], binding["app"]
    if name in namespace:
        return False
    try:
        token = login_in_world(request, docs, app)
    except Exception:
        return False
    if not isinstance(token, str) or not token:
        return False
    namespace[name] = token
    return True


def identity_check_event(result, prompted_endpoints, mode):
    if (result["complete"] or not result["remaining_apis"]
            or result["observation"].startswith("Execution failed.")):
        return None
    by_endpoint = {}
    for page in result.get("identity_searches", []):
        endpoint = page["endpoint"]
        if endpoint in prompted_endpoints:
            continue
        scopes = by_endpoint.setdefault(endpoint, {})
        had_rows, had_exact = scopes.get(page["scope"], (False, False))
        scopes[page["scope"]] = (had_rows or page["candidates"] > 0, had_exact or page["exact"] > 0)
    reports = []
    for endpoint, scopes in by_endpoint.items():
        unresolved = [position for position, (had_rows, had_exact) in enumerate(scopes.values(), 1)
                      if had_rows and not had_exact]
        if unresolved:
            reports.append({
                "endpoint": endpoint, "query_scopes": len(scopes),
                "scopes_with_candidates_and_no_exact_email": len(unresolved),
                "positions_in_first_call_order": unresolved[:12],
            })
    return {"mode": mode, "reports": reports} if reports else None


def cell_observation(result):
    text = "Output:\n" + FENCE + "\n" + clip(result["observation"], 12000) + "\n" + FENCE
    if recovery := result.get("write_recovery"):
        text += (
            "\n\nAn application write interrupted this cell. Earlier successful writes can persist. "
            "Before retrying, determine whether the failed target already has the intended state. "
            "For batch work, continue with the remaining targets and avoid repeating confirmed writes. "
            "Read the relevant state if the outcome is uncertain."
        )
        if "receipts" in recovery:
            text += (
                "\nNative write receipts (a confirmed call returned success): "
                + json.dumps(recovery["receipts"], ensure_ascii=False)
            )
        if recovery.get("batch_tool"):
            _, name = recovery["endpoint"].split(" ", 1)
            app, endpoint = name.split(".", 1)
            text += (
                f"\nFor each remaining target, build a dictionary params with the original API arguments "
                f"and call result = egab_try_write({app!r}, {endpoint!r}, **params). "
                "Pass the two names as strings. This makes one native request and returns "
                "result['status_code'] and result['body'], even when the API rejects the target. "
                "Keep a result for each target. Check that any "
                "already-done message matches the requested state, and inspect other failures before "
                "reporting completion."
            )
    if recovery := result.get("login_recovery"):
        text += (
            f"\n\nThe public API documentation for {recovery['app']}.login gives "
            f"{recovery['username_description']!r} as the meaning of username. "
            "Use the matching field from the current user's profile and the password for this app "
            "if you need to retry."
        )
    if check := result.get("identity_check"):
        endpoints = ", ".join(report["endpoint"] for report in check["reports"])
        text += (
            f"\n\nCheck identity before using email search candidates from {endpoints}. "
            "Inspect the returned email fields and compare them with the queried addresses. "
            "If a person might use another address, check their verified name or another reliable "
            "identifier. Use the checked records when deciding who needs an action."
        )
        if check["mode"] == "receipts":
            text += ("\nObserved email matches in this cell, with distinct query scopes in first-call order: "
                     + json.dumps(check["reports"], ensure_ascii=False))
    if feedback := result.get("batch_write_feedback"):
        text += batch_write_feedback_text(feedback)
    if feedback := result.get("tool_feedback"):
        text += tool_feedback_text(feedback)
    if recovery := result.get("execution_recovery"):
        text += execution_recovery_text(recovery)
    if recovery := result.get("session_recovery"):
        text += session_recovery_text(recovery)
    if binding := result.get("session_binding"):
        text += session_binding_text(binding)
    if shape := result.get("response_shape"):
        text += (
            "\n\nPython inspected the object where the cell failed. "
            + json.dumps(shape, ensure_ascii=False)
            + "\nUse this type and these fields to revise the failed access."
        )
    if required := result.get("required_arguments"):
        text += required_arguments_text(required)
    if repeated := result.get("read_recovery"):
        text += repeated_read_text(repeated, result.get("read_successor"))
    for preview in result.get("page_action_previews", ()):
        text += (
            f"\n\nRead {preview['items']} records from page {preview['page_index']} "
            f"of cursor {preview['cursor']} ({preview['endpoint']}). The page is in egab_new_page."
        )
        if preview["status"] == "changed" and result.get("show_page_action_effect"):
            text += (
                "\nYour expression changed with those records. On the observed prefix: "
                + clip(json.dumps(preview["before"], ensure_ascii=False), 1800)
                + "\nAfter adding the new page: "
                + clip(json.dumps(preview["after"], ensure_ascii=False), 1800)
            )
    text += result.get("source_review_feedback", "")
    return text


def remember_actor_turn(history, retained, record):
    if record.get("execution_recovery", {}).get("compacted_failures"):
        del history[-2:]
    observation = (record["plan_observation"] if "plan_observation" in record else
                   record["observation"] if record.get("pending") else cell_observation(record))
    history.extend([{"role": "assistant", "content": retained}, {"role": "user", "content": observation}])


def model_replay_inputs(initial, trace):
    """Reconstruct the first request of each turn before any provider retry."""
    history = []
    empty_actions = 0
    receipt_history = None
    for step in trace:
        trim_history(history)
        yield actor_messages(initial, history, empty_actions)
        plan = step.get("action_plan")
        if plan and not plan.get("repair"):
            receipt_history = history.copy()
        discard_history_pairs(history, step.get("discarded_history_pairs", 0))
        if step.get("empty_action"):
            empty_actions += 1
            continue
        empty_actions = 0
        _, retained = extract_code(step["response"])
        if plan and plan.get("restored_receipt_context"):
            history[:] = receipt_history
        else:
            remember_actor_turn(history, retained, step)


def solve(args, task_id, template):
    case_dir = args.out / task_id
    case_dir.mkdir()
    started = time.monotonic()
    code_cells = api_calls = input_tokens = output_tokens = 0
    reused_api_calls = probe_api_calls = 0
    native_dispatches = reused_observed_pages = reused_observed_details = reused_empty_page_tails = 0
    reused_write_rejections = reused_api_docs = reused_supervisor_reads = 0
    new_model_calls = 0
    actor_calls = reviewer_calls = reviewer_rejections = 0
    independent = args.mode in VERIFIER_MODES
    next_read_policy = getattr(args, "next_read_policy", None)
    if next_read_policy:
        if __package__:
            from . import appworld_next_read as next_read
        else:
            import appworld_next_read as next_read
        read_endpoints = {
            name for name, doc in args.docs.items()
            if name[0] not in {"api_docs", "supervisor", "admin"}
            and doc["method"] == "GET" and not changes_page_state("get", name, args.docs)
        }
        read_attempted = False
    plan_mode = getattr(args, "action_plan", None)
    repair_plan = getattr(args, "repair_action_plan", False)
    restore_receipt = getattr(args, "restore_receipt_on_plan_failure", False)
    resume_after_plan_failure = getattr(args, "resume_after_plan_failure", False)
    if plan_mode:
        if __package__:
            from . import appworld_action_plan as plans
        else:
            import appworld_action_plan as plans
    plan_review_calls = 0
    reference = reference_steps(args, task_id)
    model_replay = getattr(args, "model_replay", None)
    replay_only = getattr(args, "replay_only", False)
    progress = task_id if getattr(args, "progress", False) else None
    with (case_dir / "world.log").open("wb") as stderr:
        worker = subprocess.Popen(
            setup_worker(args, task_id, case_dir), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=stderr, encoding="utf-8",
        )
        try:
            task = receive(worker)
            write_json(case_dir / "task.json", task)
            if getattr(args, "repair_react_example", False):
                template = repair_react_example(template)
            initial = prompt_messages(template, task, args.docs if getattr(args, "guided", False) else None)
            if getattr(args, "native_login_helper", False):
                apps = ", ".join(app for app in sorted(task["app_descriptions"]) if login_profile_field(args.docs, app))
                initial[-1]["content"] += (
                    "\n\nThe Python session provides egab_login(app_name) for these apps: " + apps + ". "
                    "For a task that needs an app account, use egab_login with the quoted app name. "
                    "It calls the Supervisor profile and password APIs and signs in through that app's "
                    "documented login. Store the returned token in an app-specific variable and pass "
                    "it as access_token to that app's protected APIs."
                )
            replay_rows = replay_inputs = None
            if model_replay:
                source = model_replay / task_id
                saved_task = json.loads((source / "task.json").read_text())
                if task != saved_task:
                    raise RuntimeError("Model replay task changed")
                replay_rows = [json.loads(line) for line in
                               (source / "trajectory.jsonl").read_text().splitlines()]
                replay_inputs = model_replay_inputs(initial, replay_rows)
            history = []
            receipts = []
            reviewed = False
            commit_stages = set()
            recovered_writes = set()
            write_recovery = getattr(args, "write_recovery", None)
            login_recovery = getattr(args, "login_recovery", False)
            prompted_login_apps = set()
            session_recovery = getattr(args, "session_recovery", None)
            offered_sessions = set()
            retry_session_binding = getattr(args, "retry_session_binding", False)
            offered_bindings = set()
            observe_required_arguments = getattr(args, "observe_required_arguments", False)
            recover_repeated_errors = getattr(args, "recover_repeated_errors", False)
            compact_repeated_errors = getattr(args, "compact_repeated_errors", False)
            previous_error = None
            recover_repeated_reads = getattr(args, "recover_repeated_reads", False)
            check_read_successor = getattr(args, "check_repeated_read_successor", False)
            checked_read_successor = False
            previous_cell = None
            in_read_repeat = False
            identity_check = getattr(args, "identity_check", None)
            prompted_identity_endpoints = set()
            batch_write_feedback = getattr(args, "batch_write_feedback", None)
            prompted_batch_endpoints = set()
            tool_feedback = getattr(args, "tool_feedback", None)
            tool_feedback_sent = False
            repair_empty_action = getattr(args, "repair_empty_action", False)
            resume_at_empty_action = getattr(args, "resume_at_empty_action", False)
            resume_at_page_review = getattr(args, "resume_at_page_review", False)
            review_thinking_budget = getattr(args, "review_thinking_budget", None)
            after_review = False
            action_regex = None
            action_planner_input = None
            pending_plan = None
            receipt_history = None
            plan_attempted = False
            empty_actions = 0
            remaining_apis = args.apis
            review_on_page_gap = getattr(args, "review_on_page_gap", False)
            page_cursors = getattr(args, "page_cursors", False)
            preview_mode = getattr(args, "page_action_preview", None)
            search_scope_review = getattr(args, "search_scope_review", None)
            source_review = getattr(args, "source_review", None)
            read_sources = named_read_sources(task["instruction"], args.docs) if source_review else []
            source_reviewed = False
            merge_page_sizes = getattr(args, "merge_page_sizes", False)
            reuse_page_review = getattr(args, "reuse_page_review", False)
            write_review = None
            fork_sha256 = None
            complete = False

            def on_trim():
                nonlocal discarded_pairs
                discarded_pairs += 1

            with (case_dir / "trajectory.jsonl").open("w") as trace:
                for step in range(args.steps):
                    available = args.steps - step - reviewer_calls
                    if not available:
                        break
                    actor_calls += 1
                    thinking_budget = review_thinking_budget if after_review else None
                    after_review = False
                    trim_history(history)
                    if restore_receipt and pending_plan and not pending_plan[2]:
                        receipt_history = history.copy()
                    messages = actor_messages(initial, history, empty_actions)
                    if replay_inputs is not None and next(replay_inputs, None) != messages:
                        replay_inputs = None
                    if pending_plan and replay_inputs is not None and (
                        replay_rows[step].get("plan_prompt_sha256") != plans.json_digest(pending_plan[1])
                    ):
                        replay_inputs = None
                    from_reference = bool(reference) and not reviewed and not recovered_writes
                    from_model_replay = not from_reference and replay_inputs is not None
                    discarded_pairs = 0
                    if from_reference:
                        prior = reference[step]
                        text, usage, finish = prior["response"], prior["usage"], prior["finish_reason"]
                        discarded_pairs = prior.get("discarded_history_pairs", 0)
                    elif from_model_replay:
                        prior = replay_rows[step]
                        text, usage, finish = prior["response"], prior["usage"], prior["finish_reason"]
                        discarded_pairs = prior.get("discarded_history_pairs", 0)
                    elif replay_only:
                        raise RuntimeError(f"No recorded model reply matches the input at turn {step + 1}")
                    else:
                        call_messages = pending_plan[1] if pending_plan else action_planner_input or messages
                        text, usage, finish = model_call(
                            args, call_messages,
                            prefix_size=1 if pending_plan or action_planner_input else len(initial), on_trim=on_trim,
                            **({"thinking_budget": thinking_budget} if thinking_budget is not None else {}),
                            **({"action_regex": action_regex} if action_regex is not None else {}),
                        )
                        new_model_calls += 1
                    replay_marker = {"from_model_replay": True} if from_model_replay else {}
                    if action_regex is not None:
                        replay_marker["action_projection_turn"] = True
                        replay_marker["action_projection_prompt_sha256"] = hashlib.sha256(
                            json.dumps(action_planner_input, ensure_ascii=False).encode(),
                        ).hexdigest()
                        action_regex = None
                        action_planner_input = None
                    if thinking_budget is not None:
                        replay_marker["thinking_budget"] = thinking_budget
                    if discarded_pairs:
                        discard_history_pairs(history, discarded_pairs)
                        replay_marker["discarded_history_pairs"] = discarded_pairs
                    input_tokens += usage["prompt_tokens"]
                    output_tokens += usage["completion_tokens"]
                    code, retained = extract_code(text)
                    if pending_plan:
                        plan_stage, plan_prompt, is_repair = pending_plan
                        pending_plan = None
                        empty_actions = 0
                        event = {"status": "skipped"}
                        feedback = "No executable action plan was prepared. Continue with a normal Python cell."
                        plan_calls = []
                        complete = False
                        dispatched = 0
                        if code and code != "pass":
                            attempt = world_command(worker, {"prepare_plan": {"source": code, "stage": plan_stage}})
                            remaining_apis = attempt["remaining_apis"]
                            plan_calls.extend(attempt["api_calls"])
                            dispatched += attempt["native_dispatches"]
                            code_cells += 1
                            if packet := attempt.get("plan_packet"):
                                event = {"status": "prepared", **packet}
                                feedback = (
                                    plans.render_packet(packet) + "\nThe runtime has prepared these calls. "
                                    "The full records are in egab_plan_inputs and the call arguments in "
                                    "egab_plan_calls. Use the records and return the next ordinary Python cell."
                                )
                                apply = plan_mode == "execute"
                                if plan_mode == "review":
                                    review_input = plans.reviewer_messages(task["instruction"], code, packet)
                                    review_text, review_usage, review_finish = model_call(
                                        args, review_input, prefix_size=1,
                                    )
                                    new_model_calls += 1
                                    reviewer_calls += 1
                                    plan_review_calls += 1
                                    input_tokens += review_usage["prompt_tokens"]
                                    output_tokens += review_usage["completion_tokens"]
                                    apply = bool(re.match(r"\A\s*APPROVE\b", review_text, re.I))
                                    reviewer_rejections += int(not apply)
                                    event["review"] = {
                                        "prompt_sha256": plans.json_digest(review_input),
                                        "reply": review_text, "usage": review_usage,
                                        "finish_reason": review_finish, "approved": apply,
                                    }
                                    if not apply:
                                        feedback += "\nIndependent reviewer:\n" + clip(review_text, 1800)
                                if apply:
                                    applied = world_command(worker, {"apply_plan": True})
                                    remaining_apis = applied["remaining_apis"]
                                    plan_calls.extend(applied["api_calls"])
                                    dispatched += applied["native_dispatches"]
                                    complete = applied["complete"]
                                    code_cells += 1
                                    event["apply_api_calls"] = applied["api_calls"]
                                    event["status"] = ("interrupted" if applied["observation"].startswith("Execution failed")
                                                       else "applied")
                                    feedback = (
                                        "Native action plan execution: " + clip(applied["observation"], 2200)
                                        + "\n" + plans.render_packet(packet)
                                    )
                                    if event["status"] == "interrupted":
                                        feedback += "\nEarlier successful writes can persist. Check the state before retrying."
                                    feedback += "\nContinue with one ordinary Python cell if needed."
                                if not apply:
                                    replay_inputs = None
                            else:
                                event["status"] = "failed_to_prepare"
                                error = attempt.get("plan_error", clip(attempt["observation"], 900))
                                if repair_plan:
                                    event["prepare_error"] = error
                                if repair_plan and not is_repair and available > 2 and remaining_apis:
                                    pending_plan = plan_stage, plans.repair_messages(plan_prompt, text, error), True
                                    event["repair_requested"] = True
                                    feedback = "The runtime requested one replacement plan. " + error
                                else:
                                    feedback = (
                                        "The runtime could not prepare the plan. No queued write or submission ran.\n"
                                        + clip(error if repair_plan else attempt["observation"], 2500)
                                        + "\nContinue with an ordinary Python cell."
                                    )
                        if is_repair:
                            event["repair"] = True
                        plan_failed = pending_plan is None and event["status"] in ("failed_to_prepare", "skipped")
                        restored = receipt_history is not None and plan_failed
                        if restored:
                            event["restored_receipt_context"] = True
                        if plan_failed and resume_after_plan_failure:
                            replay_inputs = None
                        receipts.extend(plan_calls)
                        api_calls += len(plan_calls)
                        native_dispatches += dispatched
                        record = {
                            "step": step + 1, "response": text, "code": code, "usage": usage,
                            "finish_reason": finish, "from_reference": from_reference, **replay_marker,
                            "observation": feedback, "plan_observation": feedback, "action_plan": event,
                            "plan_prompt_sha256": plans.json_digest(plan_prompt),
                            "api_calls": plan_calls, "remaining_apis": remaining_apis, "complete": complete,
                        }
                        record_step(trace, record, progress)
                        if restored:
                            history[:] = receipt_history
                        else:
                            remember_actor_turn(history, retained, record)
                        if pending_plan is None:
                            receipt_history = None
                        if complete or not remaining_apis:
                            break
                        continue
                    if resume_at_empty_action and not code:
                        # Control for the live continuation started by empty-action repair.
                        reference = []
                        replay_inputs = None
                    if repair_empty_action and not code:
                        empty_actions += 1
                        # Guided reference outputs after this point used a different model input.
                        reference = []
                        record_step(trace, {
                            "step": step + 1, "response": text, "code": "", "usage": usage,
                            "finish_reason": finish, "from_reference": from_reference, **replay_marker,
                            "empty_action": True, "observation": "No complete Python cell.",
                            "api_calls": [], "remaining_apis": remaining_apis, "complete": False,
                        }, progress)
                        continue
                    empty_actions = 0
                    if (next_read_policy and not read_attempted and available > 2 and remaining_apis
                            and action_preview_target(code, args.docs)
                            and any((r.get("app"), r.get("api")) in read_endpoints
                                    and r.get("status") == 200 for r in receipts)):
                        read_attempted = True
                        candidate = commit_stage(code, args.docs)
                        after_last_change = 0
                        for i, receipt in enumerate(receipts):
                            endpoint = receipt.get("app"), receipt.get("api")
                            if receipt.get("status") == 200 and changes_page_state(
                                receipt["method"], endpoint, args.docs
                            ):
                                after_last_change = i + 1
                        unchecked_pages = commit_page_gaps(receipts[after_last_change:], args.docs)
                        bindings = world_command(worker, {
                            "next_read_sessions": True, "unchecked_pages": list(reversed(unchecked_pages)),
                        })
                        sessions, continued = bindings["apps"], bindings["candidates"]
                        allowed = {name for name in read_endpoints
                                   if name[0] in sessions or not read_requires_session(name, args.docs)}
                        read_prompt = next_read.request_messages(
                            task["instruction"], candidate, code, history, receipts, args.docs, allowed, continued,
                        )
                        slate_hash = next_read.digest(read_prompt)
                        if next_read_policy == "direct":
                            reply, read_usage, read_finish = model_call(args, read_prompt, prefix_size=1)
                            new_model_calls += 1
                        else:
                            prior = replay_rows[step].get("next_read") if step < len(replay_rows) else None
                            if not prior or prior["prompt_sha256"] != slate_hash:
                                raise RuntimeError("Next-read policies did not share the choice point")
                            reply, read_usage, read_finish = (prior[k] for k in ("response", "usage", "finish_reason"))
                        reviewer_calls += 1
                        input_tokens += read_usage["prompt_tokens"]
                        output_tokens += read_usage["completion_tokens"]
                        choices, preferred, effects = next_read.parse_reads(reply, args.docs, allowed, continued)
                        rankings = {
                            policy: next_read.rank_reads(choices, preferred, effects, policy)
                            for policy in ("direct", "effect", "information")
                        }
                        rank = getattr(args, "next_read_alternative", None)
                        ranked = rankings["direct" if rank or next_read_policy == "bound" else next_read_policy]
                        position = rank if rank and rank < len(ranked) else 0
                        choice = ranked[position] if ranked else None
                        if next_read_policy == "bound":
                            proposed = [next_read.read_request(read) for read in choices]
                            extra = next(((i, read) for i, read in enumerate(continued, 2)
                                          if read not in proposed), None)
                            if extra is not None:
                                index, read = extra
                                choice = {"index": index, **read}
                        read_event = {
                            "prompt_sha256": slate_hash, "response": reply, "usage": read_usage,
                            "finish_reason": read_finish, "candidates": rankings["direct"],
                            "top_indices": {key: values[0]["index"] if values else None
                                            for key, values in rankings.items()},
                            "choice": choice["index"] if choice else None,
                            "effect_signatures": effects, "session_apps": sessions,
                            "continued_queries": continued,
                        }
                        read_request = next_read.read_request(choice) if choice else None
                        result = (world_command(worker, {"next_read": read_request}) if choice else
                                  {"observation": "No additional read was selected.", "api_calls": [],
                                   "remaining_apis": remaining_apis})
                        if len(result["api_calls"]) > 1:
                            raise RuntimeError("A next-read policy dispatched more than one API call")
                        receipts.extend(result["api_calls"])
                        api_calls += len(result["api_calls"])
                        probe_api_calls += len(result["api_calls"])
                        remaining_apis = result["remaining_apis"]
                        result_text = clip(result["observation"], 9000)
                        feedback = "The pending cell has not executed. "
                        if choice:
                            feedback += (
                                "One additional read was attempted before the action. "
                                "When successful, its response is available as egab_next_read.\n"
                                f"Request: {json.dumps(read_request, ensure_ascii=False)}\n"
                                f"Result:\n{result_text}\n\n"
                            )
                        else:
                            feedback += result_text + "\n\n"
                        feedback += "Continue the original task with one Python cell."
                        reviewed = True
                        record_step(trace, {
                            "step": step + 1, "response": text, "code": code, "usage": usage,
                            "finish_reason": finish, "from_reference": from_reference, **replay_marker,
                            "pending": True, "complete": False,
                            "observation": feedback, "api_calls": result["api_calls"], "next_read": read_event,
                            "remaining_apis": remaining_apis,
                        }, progress)
                        remember_actor_turn(history, retained, {
                            "pending": True, "observation": feedback,
                        })
                        if not remaining_apis:
                            break
                        continue
                    verification = None
                    if independent and available > 2 and reviewer_rejections < VERIFIER_REJECTIONS:
                        candidate = commit_stage(code, args.docs)
                        if candidate and (not review_on_page_gap or commit_page_gaps(receipts, args.docs)):
                            if not reviewed:
                                if resume_at_page_review:
                                    replay_inputs = None
                                fork_payload = {"messages": messages, "code": code, "receipts": receipts}
                                fork_sha256 = hashlib.sha256(json.dumps(
                                    fork_payload, sort_keys=True, ensure_ascii=False,
                                ).encode()).hexdigest()
                            reviewed = True
                            verification = verify_proposal(
                                args, worker, task["instruction"], history, code, candidate, receipts,
                                remaining_apis, min(VERIFIER_ROUNDS, available - 2),
                            )
                            verification["stage"] = candidate
                            records = verification["rounds"]
                            verifier_calls = [call for record in records for call in record["api_calls"]]
                            remaining_apis = records[-1]["remaining_apis"]
                            receipts.extend(verifier_calls)
                            api_calls += len(verifier_calls)
                            probe_api_calls += len(verifier_calls)
                            reviewer_calls += len(records)
                            new_model_calls += len(records)
                            input_tokens += sum(record["usage"]["prompt_tokens"] for record in records)
                            output_tokens += sum(record["usage"]["completion_tokens"] for record in records)
                            if verification["decision"] == "reject":
                                reviewer_rejections += 1
                                feedback = ("The proposed cell has not run. The reviewer reported the following "
                                            "observation. Revise and return one executable Python cell.\n\n"
                                            + verification["note"])
                            elif not remaining_apis:
                                feedback = "The API attempt budget was exhausted during verification."
                            else:
                                feedback = None
                            if feedback is not None:
                                record_step(trace, {
                                    "step": step + 1, "response": text, "code": code, "usage": usage,
                                    "finish_reason": finish, "from_reference": from_reference,
                                    **replay_marker,
                                    "pending": True, "complete": False, "checkpoint": candidate,
                                    "observation": feedback, "api_calls": [], "remaining_apis": remaining_apis,
                                    "verification": verification,
                                }, progress)
                                history += [{"role": "assistant", "content": retained},
                                            {"role": "user", "content": feedback}]
                                if not remaining_apis:
                                    break
                                continue
                    stage = (
                        commit_checkpoint(code, receipts, args.docs, commit_stages, review_on_page_gap,
                                          merge_page_sizes=merge_page_sizes)
                        if args.mode in COMMIT_MODES and step + 2 < args.steps else None
                    )
                    source_event = None
                    if read_sources and not source_reviewed and step + 2 < args.steps:
                        candidate = stage or commit_stage(code, args.docs)
                        if candidate and candidate not in commit_stages:
                            missing = missing_read_sources(read_sources, receipts, proposed=planned_apis(code))
                            if missing:
                                stage = candidate
                                source_event = {"trigger": stage, "missing": missing}
                    reused_page_review = False
                    if reuse_page_review and (stage == "write" or stage == "submit" and write_review):
                        pages = commit_page_gaps(receipts, args.docs, merge_page_sizes=merge_page_sizes)
                        if stage == "write":
                            write_review = (pages, len(receipts))
                        else:
                            reviewed_pages, receipt_count = write_review
                            reused_page_review = can_reuse_page_review(
                                code, pages, reviewed_pages, receipts[receipt_count:], args.docs,
                            )
                            if reused_page_review:
                                stage = write_review = None
                    evidence = (
                        before_commit(code, task["instruction"], receipts, args.docs)
                        if args.mode in ("generic", "receipt", "probe", "reuse")
                        and not reviewed and step + 2 < args.steps
                        else []
                    )
                    if evidence or stage:
                        if not reviewed:
                            if resume_at_page_review:
                                replay_inputs = None
                            fork_payload = {"messages": messages, "code": code,
                                            "receipts": receipts if stage else evidence}
                            fork_sha256 = hashlib.sha256(json.dumps(
                                fork_payload, sort_keys=True, ensure_ascii=False,
                            ).encode()).hexdigest()
                        reviewed = True
                        after_review = True
                        cursor_offers = []
                        search_queries = []
                        if stage:
                            commit_stages.add(stage)
                            feedback = commit_feedback(args.mode, stage, task["instruction"],
                                                       code, receipts, args.docs,
                                                       merge_page_sizes=merge_page_sizes)
                            if plan_mode and not plan_attempted and available > 2 and action_preview_target(code, args.docs):
                                plan_attempted = True
                                observed = [
                                    (row["app"], row["api"]) for row in reversed(receipts)
                                    if row.get("app") and row.get("api") and row["method"] == "get"
                                    and (not repair_plan or row.get("status") == 200)
                                ]
                                if repair_plan:
                                    preferred = [*sorted(planned_apis(code)), *observed]
                                    plan_prompt = plans.grounded_planner_messages(
                                        task["instruction"], code, stage, args.docs, task["app_descriptions"],
                                        preferred, lambda endpoint: not changes_page_state("get", endpoint, args.docs),
                                    )
                                else:
                                    preferred = planned_apis(code) | set(observed)
                                    plan_prompt = plans.planner_messages(
                                        task["instruction"], code, stage, args.docs, task["app_descriptions"], preferred,
                                    )
                                pending_plan = stage, plan_prompt, False
                            if page_cursors and (not preview_mode or action_preview_target(code, args.docs)):
                                cursor_offers = world_command(
                                    worker, {"page_cursors": commit_page_gaps(
                                        receipts, args.docs, merge_page_sizes=merge_page_sizes,
                                    )}
                                )["page_cursors"]
                                if cursor_offers:
                                    feedback += (page_action_preview_instruction(cursor_offers) if preview_mode
                                                 else cursor_feedback(cursor_offers))
                                    if preview_mode:
                                        action_regex = page_action_preview_regex(cursor_offers)
                                        action_planner_input = page_action_planner_input(
                                            task["instruction"], code, cursor_offers,
                                        )
                            if search_scope_review:
                                search_queries = world_command(worker, {"search_scope_pages": commit_page_gaps(
                                    receipts, args.docs, merge_page_sizes=merge_page_sizes,
                                )})["search_scope_queries"]
                                feedback += search_scope_feedback(search_scope_review, search_queries)
                            if source_event:
                                feedback += source_review_text(source_review, source_event)
                                source_reviewed = True
                                if not replay_only:
                                    replay_inputs = None
                        else:
                            feedback = review_feedback(args.mode, code, evidence)
                        probe = None
                        if args.mode in ("probe", "reuse"):
                            probe = acquire_pages(worker, evidence)
                            remaining_apis = probe["remaining_apis"]
                            receipts.extend(probe["api_calls"])
                            api_calls += len(probe["api_calls"])
                            probe_api_calls += len(probe["api_calls"])
                            # The model sees where the bounded reads stopped.
                            # The actual rows are available in its Python session.
                            feedback += (
                                "\nThe runtime has already made these read-only follow-up calls:\n"
                                + json.dumps(probe["probes"], ensure_ascii=False)
                                + "\nThe returned lists are available as "
                                "egab_page_results[scope][page_index]. Reuse those lists, "
                                "and fetch additional pages only if needed."
                            )
                        record_step(trace, {
                            "step": step + 1, "response": text, "code": code,
                            "usage": usage, "finish_reason": finish, "pending": True,
                            "from_reference": from_reference,
                            "observation": feedback, "api_calls": probe["api_calls"] if probe else [],
                            "probe": probe, "complete": False,
                            **replay_marker,
                            **({"checkpoint": stage} if stage else {}),
                            **({"page_cursors": cursor_offers} if cursor_offers else {}),
                            **({"search_scope_queries": search_queries} if search_queries else {}),
                            **({"source_review": source_event} if source_event else {}),
                        }, progress)
                        history += [{"role": "assistant", "content": retained},
                                    {"role": "user", "content": feedback}]
                        if probe and probe["remaining_apis"] == 0:
                            break
                        continue
                    result = execute(worker, code)
                    if plan_mode:
                        native_dispatches += result.pop("native_dispatches")
                    if preview_mode == "diff" and result.get("page_action_previews"):
                        result["show_page_action_effect"] = True
                    remaining_apis = result["remaining_apis"]
                    if from_reference and verification is None and (
                        code != prior["code"] or result["complete"] != prior["complete"]
                        or result["remaining_apis"] != prior["remaining_apis"]
                    ):
                        raise RuntimeError("Replay diverged in action, terminal flag, or API count")
                    if from_reference and verification is None:
                        same_receipt_format = args.split != "dev" or "scope" in next(
                            (row for row in prior["api_calls"] if row["method"] == "get"), {}
                        )
                        if (result["observation"] != prior["observation"] or
                                (same_receipt_format and result["api_calls"] != prior["api_calls"])):
                            raise RuntimeError("Replay diverged in observed responses or receipts")
                    if write_recovery and step + 1 < args.steps:
                        recovery = write_recovery_event(
                            result, receipts, recovered_writes, args.docs, write_recovery,
                        )
                        if recovery:
                            result["write_recovery"] = recovery
                            recovered_writes.add(recovery["endpoint"])
                    if login_recovery and available > 1:
                        recovery = login_recovery_event(result, prompted_login_apps, args.docs)
                        if recovery:
                            result["login_recovery"] = recovery
                            prompted_login_apps.add(recovery["app"])
                            reference = []
                    if identity_check and available > 1:
                        check = identity_check_event(result, prompted_identity_endpoints, identity_check)
                        if check:
                            result["identity_check"] = check
                            prompted_identity_endpoints.update(report["endpoint"] for report in check["reports"])
                            reference = []
                    if batch_write_feedback and available > 1:
                        feedback = batch_write_feedback_event(result, prompted_batch_endpoints, batch_write_feedback)
                        if feedback:
                            result["batch_write_feedback"] = feedback
                            prompted_batch_endpoints.update(report["endpoint"] for report in feedback["reports"])
                            reference = []
                    if tool_feedback and not tool_feedback_sent and available > 1:
                        feedback = tool_feedback_event(result, args.docs, tool_feedback)
                        if feedback:
                            result["tool_feedback"] = feedback
                            tool_feedback_sent = True
                            reference = []
                    if recover_repeated_errors or session_recovery or observe_required_arguments:
                        error = execution_error_key(code, result)
                    if session_recovery and available > 1:
                        session = session_recovery_event(error, result, offered_sessions, args.docs, session_recovery)
                        if session:
                            result["session_recovery"] = session
                            offered_sessions.add(session["app"])
                            reference = []
                    if available <= 1 or result["complete"] or not remaining_apis:
                        result.pop("response_shape", None)
                    else:
                        if observe_required_arguments:
                            required = required_arguments_event(error, result, args.docs)
                            if required:
                                result["required_arguments"] = required
                        if result.get("response_shape") or result.get("required_arguments"):
                            reference = []
                    if recover_repeated_errors:
                        evidence = None
                        if error is not None and compact_repeated_errors and all(
                            call["status"] >= 400 if "status" in call else call.get("exception")
                            for call in result["api_calls"]
                        ):
                            evidence = (result["observation"], result["api_calls"], cell_observation(result))
                        count = 1
                        if (error is not None and previous_error and previous_error[:2] == (step - 1, error)
                                and available > 1 and remaining_apis and not result["complete"]):
                            recovery = execution_recovery_event(error, result, args.docs)
                            if evidence is not None and evidence == previous_error[2] and history:
                                count = previous_error[3] + 1
                                recovery["compacted_failures"] = count
                            result["execution_recovery"] = recovery
                            if retry_session_binding and (retry_session_binding != "native" or remaining_apis > 3):
                                binding = missing_session_binding(error, result, args.docs)
                                if binding and binding["app"] in offered_sessions:
                                    key = binding["app"], binding["name"]
                                    if key not in offered_bindings:
                                        if retry_session_binding == "native":
                                            login = world_command(worker, {"bind_session": binding})
                                            result["api_calls"].extend(login["api_calls"])
                                            remaining_apis = result["remaining_apis"] = login["remaining_apis"]
                                            binding.update(bound=login["bound"], api_attempts=len(login["api_calls"]))
                                        result["session_binding"] = binding
                                        offered_bindings.add(key)
                            reference = []
                        previous_error = step, error, evidence, count
                    record = {
                        "step": step + 1, "response": text, "code": code,
                        "usage": usage, "finish_reason": finish,
                        "from_reference": from_reference, **replay_marker, **result,
                        **({"reused_page_review": True} if reused_page_review else {}),
                        **({"verification": verification} if verification is not None else {}),
                    }
                    if recover_repeated_reads:
                        repeated = repeated_read_event(previous_cell, record, args.docs)
                        if (repeated and not in_read_repeat and available > 1
                                and remaining_apis and not result["complete"]):
                            record["read_recovery"] = repeated
                            if check_read_successor and not checked_read_successor and remaining_apis > 1:
                                page = repeated_read_successor(repeated, result["api_calls"][0])
                                if page:
                                    followup = world_command(worker, {"probe": [page], "single_page": True})
                                    record["read_successor"] = followup["probes"][0] | {
                                        "api_attempts": len(followup["api_calls"]),
                                    }
                                    record["api_calls"] = record["api_calls"] + followup["api_calls"]
                                    remaining_apis = record["remaining_apis"] = followup["remaining_apis"]
                                    checked_read_successor = True
                        in_read_repeat = repeated is not None
                        previous_cell = record
                    receipts.extend(record["api_calls"])
                    if (read_sources and not source_reviewed and available > 1
                            and remaining_apis and not result["complete"]):
                        missing = missing_read_sources(read_sources, receipts, competing_reads=record["api_calls"])
                        if missing:
                            source_event = {"trigger": "read", "missing": missing}
                            record["source_review"] = source_event
                            record["source_review_feedback"] = source_review_text(source_review, source_event)
                            source_reviewed = True
                            reference = []
                            if not replay_only:
                                replay_inputs = None
                    code_cells += bool(code)
                    reused = sum(call.get("reused_probe", False) for call in record["api_calls"])
                    api_calls += len(record["api_calls"]) - reused
                    reused_api_calls += reused
                    native_dispatches += result.get("native_dispatches", 0)
                    reused_observed_pages += result.get("reused_observed_pages", 0)
                    reused_observed_details += result.get("reused_observed_details", 0)
                    reused_empty_page_tails += result.get("reused_empty_page_tails", 0)
                    reused_write_rejections += result.get("reused_write_rejections", 0)
                    reused_api_docs += result.get("reused_api_docs", 0)
                    reused_supervisor_reads += result.get("reused_supervisor_reads", 0)
                    record_step(trace, record, progress)
                    remember_actor_turn(history, retained, record)
                    complete = result["complete"]
                    if complete or remaining_apis == 0:
                        break
            worker.stdin.write('{"close": true}\n')
            worker.stdin.flush()
            if worker.wait(timeout=45):
                raise RuntimeError(f"Native world exited with code {worker.returncode}")
        finally:
            if worker.poll() is None:
                worker.stdin.close()
                worker.wait(timeout=45)
    (case_dir / "data").symlink_to(args.root / "data", target_is_directory=True)
    try:
        scorer_env = dict(os.environ, APPWORLD_ROOT=str(case_dir),
                          APPWORLD_CACHE=str(case_dir / "grade-cache"), PYTHONHASHSEED="42")
        with (case_dir / "grade.log").open("wb") as logs:
            subprocess.run(
                [sys.executable, __file__, "_grade", task_id, str(case_dir)],
                env=scorer_env, stdout=logs, stderr=logs, check=True, timeout=120,
            )
    finally:
        (case_dir / "data").unlink()
    result = json.loads((case_dir / "score.json").read_text())
    result.update(
        complete=complete, reviewed=reviewed, model_calls=actor_calls + reviewer_calls, code_cells=code_cells,
        new_model_calls=new_model_calls, fork_sha256=fork_sha256,
        api_calls=api_calls, reused_api_calls=reused_api_calls, probe_api_calls=probe_api_calls,
        prompt_tokens=input_tokens, completion_tokens=output_tokens,
        seconds=round(time.monotonic() - started, 3),
    )
    if args.mode in COMMIT_MODES:
        result["checkpoints"] = sorted(commit_stages)
    if independent or plan_mode or next_read_policy:
        result.update(actor_calls=actor_calls, reviewer_calls=reviewer_calls,
                      reviewer_rejections=reviewer_rejections)
    if plan_mode:
        result.update(native_dispatches=native_dispatches, plan_review_calls=plan_review_calls)
    if getattr(args, "reuse_observed_pages", False):
        result.update(native_dispatches=native_dispatches, reused_observed_pages=reused_observed_pages)
    if getattr(args, "reuse_observed_details", False):
        result["reused_observed_details"] = reused_observed_details
    if getattr(args, "reuse_api_docs", False):
        result.update(native_dispatches=native_dispatches, reused_api_docs=reused_api_docs)
    if getattr(args, "reuse_supervisor_reads", False):
        result["reused_supervisor_reads"] = reused_supervisor_reads
    if getattr(args, "reuse_empty_page_tails", False):
        result["reused_empty_page_tails"] = reused_empty_page_tails
    if getattr(args, "reuse_rejected_writes", False):
        result.update(native_dispatches=native_dispatches, reused_write_rejections=reused_write_rejections)
    if source_review:
        result["native_dispatches"] = native_dispatches
    write_json(case_dir / "summary.json", result)
    return result


def run(args):
    data = args.root / "data"
    split_file = data / "datasets" / (args.split + ".txt")
    all_ids = split_file.read_text().splitlines()
    if len(all_ids) != SPLIT_SIZES[args.split] or len(set(all_ids)) != len(all_ids):
        raise ValueError("Wrong official split size or duplicate task IDs")
    requested = args.task_id
    if requested and (len(set(requested)) != len(requested) or set(requested) - set(all_ids)):
        raise ValueError("--task-id requires distinct task IDs from the official Dev split")
    task_ids = requested or (all_ids[:args.smoke] if args.smoke else all_ids)
    template = args.prompt.read_text()
    if args.repair_react_example:
        repair_react_example(template)
    prompt_digest = hashlib.sha256(template.encode()).hexdigest()
    if args.omit_react_example:
        template = omit_react_example(template)
    elif args.compact_react_example:
        template = compact_react_example(template)
    args.out.mkdir(parents=True)
    shared = ("split", "seed", "model", "thinking", "steps", "apis", "step_apis", "output_tokens")
    if args.reference:
        if args.mode == "react":
            raise ValueError("Use a feedback mode when replaying a ReAct reference")
        for directory in args.reference:
            source = json.loads((directory / "run.json").read_text())
            if (source["prompt_sha256"] != prompt_digest
                    or source.get("effective_prompt_sha256", prompt_digest) != prompt_digest
                    or source["split_sha256"] != hashlib.sha256(split_file.read_bytes()).hexdigest()
                    or source.get("mode", "react") != "react"
                    or source.get("guided", False) != args.guided
                    or any(source[key] != getattr(args, key) for key in shared)):
                raise ValueError(f"Reference does not match this run configuration: {directory}")
    if args.model_replay:
        source = json.loads((args.model_replay / "run.json").read_text())
        grades = json.loads((args.model_replay / "results.json").read_text())
        if args.reuse_observed_pages and args.reuse_observed_details is None:
            args.reuse_observed_details = bool(source.get("reuse_observed_details"))
        error_evidence = args.observe_error_shape or args.observe_required_arguments or args.retry_session_binding
        receipt_action_recovery = args.mode == "commit-page-check-receipt" and (
            args.repair_empty_action or args.resume_at_empty_action
        )
        page_review_comparison = (args.resume_at_page_review
                                  and source["mode"] == "commit-page-check-receipt"
                                  and source.get("repair_empty_action") is True)
        preview_mode = getattr(args, "page_action_preview", None)
        preview_comparison = bool(preview_mode and (
            preview_mode == "evidence" and page_review_comparison and not source.get("page_action_preview")
            or preview_mode == "diff" and source.get("page_action_preview") == "evidence"
            and source.get("api_base") == args.api_base
        ))
        plan_mode = getattr(args, "action_plan", None)
        plan_failure_comparison = (
            (args.restore_receipt_on_plan_failure or args.resume_after_plan_failure)
            and source.get("action_plan") == "execute" and not args.resume_at_page_review
            and not any(source.get(key) for key in ("restore_receipt_on_plan_failure", "resume_after_plan_failure"))
        )
        plan_comparison = bool(plan_mode and source["api_base"] == args.api_base and (
            plan_mode == "execute" and page_review_comparison and not source.get("action_plan")
            or plan_mode in ("redraft", "review") and source.get("action_plan") == "execute"
            or plan_failure_comparison
        ))
        source_review_comparison = bool(
            args.source_review and not args.replay_only and not source.get("source_review")
        )
        recovery_comparison = (args.recover_repeated_reads or args.login_recovery
                               or args.identity_check or args.batch_write_feedback
                               or args.recover_repeated_errors or args.session_recovery or error_evidence
                               or args.reuse_read_session or args.reuse_api_docs)
        feedback_comparison = recovery_comparison or args.search_scope_review
        if args.next_read_policy:
            expected = None if args.next_read_policy == "direct" else "direct"
            replay_merged = False
            replay_modes_match = (
                source.get("next_read_policy") == expected
                and source.get("repair_empty_action") is True
                and not source.get("reuse_observed_pages")
                and source["api_base"] == args.api_base
                and source["reference"] == [str(path) for path in args.reference]
            )
        elif (args.reuse_read_session or args.reuse_api_docs or receipt_action_recovery
                or page_review_comparison or source_review_comparison or preview_comparison or plan_comparison):
            replay_merged = args.merge_page_sizes
            execution_only = {"root", "prompt", "out", "api_base", "jobs", "model_replay",
                              "replay_only", "progress", "reuse_read_session", "reuse_api_docs"}
            if args.reuse_supervisor_reads and args.replay_only:
                execution_only.add("reuse_supervisor_reads")
            if args.reuse_api_docs and args.mode == "commit-page-check-receipt":
                execution_only.update(flag for flag in ("reuse_observed_pages", "reuse_observed_details")
                                      if getattr(args, flag))
                if args.replay_only:
                    # The source may have regenerated at the hold. Its completed
                    # continuation is now available for exact-input replay.
                    execution_only.add("resume_at_page_review")
                    if args.reuse_rejected_writes and not source.get("reuse_rejected_writes"):
                        execution_only.add("reuse_rejected_writes")
            if (receipt_action_recovery and args.repair_empty_action
                    and not (page_review_comparison or source_review_comparison)):
                execution_only.add("repair_empty_action")
            if args.resume_at_empty_action:
                execution_only.add("resume_at_empty_action")
            if getattr(args, "policy", None) == SELECTIVE_PAGE_RECEIPTS:
                execution_only.add("policy")
            if page_review_comparison:
                execution_only.update(("mode", "resume_at_page_review", "review_thinking_budget"))
            if args.tool_feedback and not source.get("tool_feedback"):
                execution_only.update(("tool_feedback", "resume_at_page_review"))
            if source_review_comparison:
                execution_only.update(("source_review", "resume_at_page_review"))
            if preview_comparison:
                execution_only.update(("page_action_preview", "page_cursors", "resume_at_page_review"))
            if plan_comparison:
                execution_only.update(("action_plan", "resume_at_page_review", "action_plan_sha256"))
                if plan_failure_comparison:
                    execution_only.update(("restore_receipt_on_plan_failure", "resume_after_plan_failure"))
                if not source.get("action_plan"):
                    execution_only.add("repair_action_plan")
            replay_settings = vars(args) | {"reference": [str(path) for path in args.reference]}
            replay_modes_match = all((source.get(key) or None) == (value or None)
                                     for key, value in replay_settings.items() if key not in execution_only)
        elif args.recover_repeated_reads:
            replay_merged = False
            replay_modes_match = (
                not source.get("check_repeated_read_successor")
                and bool(source.get("recover_repeated_reads")) == args.check_repeated_read_successor
                and not source["reference"] and all(
                    (source.get(key) or None) == (getattr(args, key) or None) for key in (
                        "recover_repeated_errors", "compact_repeated_errors", "session_recovery",
                        "retry_session_binding", "observe_error_shape", "observe_required_arguments",
                        "login_recovery", "identity_check", "batch_write_feedback", "repair_empty_action",
                        "reuse_rejected_writes", "repair_react_example", "review_on_page_gap",
                        "reuse_observed_pages", "reuse_observed_details", "reuse_empty_page_tails",
                        "search_scope_review",
                    )
                )
            )
        elif args.reuse_rejected_writes:
            replay_merged = args.merge_page_sizes
            replay_modes_match = not any(source.get(flag) or getattr(args, flag, None) for flag in (
                "identity_check", "login_recovery", "batch_write_feedback", "page_cursors",
                "reuse_page_review", "write_recovery",
            )) and not source.get("reuse_rejected_writes") and (
                source["reference"] == [str(path) for path in args.reference]
                and all(bool(source.get(key)) == bool(getattr(args, key)) for key in (
                    "review_on_page_gap", "reuse_observed_pages", "reuse_observed_details",
                    "reuse_empty_page_tails", "repair_empty_action",
                ))
            )
        elif feedback_comparison:
            replay_merged = args.merge_page_sizes
            replay_modes_match = (
                not source.get("identity_check")
                and not source.get("batch_write_feedback")
                and not source.get("search_scope_review")
                and (source.get("session_recovery") or None) == (args.session_recovery if error_evidence else None)
                and not source.get("observe_error_shape")
                and not source.get("observe_required_arguments")
                and not source.get("retry_session_binding")
                and (all(bool(source.get(key)) == bool(getattr(args, key)) for key in (
                    "recover_repeated_errors", "compact_repeated_errors",
                )) if args.session_recovery or error_evidence else (
                    not source.get("recover_repeated_errors") or args.compact_repeated_errors
                ))
                and bool(source.get("login_recovery")) == bool(
                    (args.identity_check or args.batch_write_feedback) and args.login_recovery)
                and source["reference"] == [str(path) for path in args.reference]
                and all(bool(source.get(key)) == bool(getattr(args, key)) for key in (
                    "review_on_page_gap", "reuse_observed_pages", "reuse_observed_details",
                    "reuse_empty_page_tails", "repair_empty_action",
                ))
            )
        elif args.reuse_page_review:
            replay_merged = args.merge_page_sizes
            replay_modes_match = all(bool(source.get(key)) == getattr(args, key) for key in (
                "reuse_observed_pages", "reuse_observed_details", "repair_empty_action",
            ))
        else:
            replay_merged = bool(args.write_recovery or args.repair_empty_action
                                 or args.reuse_observed_pages and args.mode == "commit-pagination")
            replay_modes_match = not (source.get("reuse_observed_pages") or source.get("repair_empty_action"))
        if ((args.resume_at_page_review and not page_review_comparison)
                or (source["mode"] != args.mode and not page_review_comparison)
                or (not recovery_comparison and not source["review_on_page_gap"])
                or not replay_modes_match or source.get("reuse_page_review")
                or (source.get("reuse_read_session") and not args.reuse_read_session)
                or (source.get("reuse_api_docs") and not args.reuse_api_docs)
                or (source.get("recover_repeated_reads") and not args.check_repeated_read_successor)
                or (source.get("page_cursors") and not preview_comparison) or source.get("write_recovery")
                or (plan_mode and not plan_comparison)
                or bool(source.get("merge_page_sizes")) != replay_merged
                or source["prompt_sha256"] != prompt_digest
                or source.get("effective_prompt_sha256", prompt_digest) != prompt_digest
                or source["split_sha256"] != hashlib.sha256(split_file.read_bytes()).hexdigest()
                or source["task_ids"] != task_ids or [row["task_id"] for row in grades] != task_ids
                or any("error" in row for row in grades)
                or source["image"] != args.image or source.get("guided", False) != args.guided
                or source["data_version"] != (data / "version.txt").read_text().strip()
                or any(source[key] != getattr(args, key) for key in shared)):
            raise ValueError("--model-replay must match the full control run")
    args.reuse_observed_details = bool(args.reuse_observed_details)
    config = {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()}
    config["reference"] = [str(path) for path in args.reference]
    if not config.get("page_action_preview"):
        config.pop("page_action_preview", None)
    if args.next_read_policy:
        module = Path(__file__).resolve().with_name("appworld_next_read.py")
        config["next_read_sha256"] = hashlib.sha256(module.read_bytes()).hexdigest()
        if args.next_read_policy != "direct" and (
            config["next_read_sha256"] != source.get("next_read_sha256")
            or (not args.next_read_alternative and args.next_read_policy != "bound"
                and hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != source["driver_sha256"])
        ):
            raise ValueError("The next-read comparison requires the same frozen driver and read policy")
    else:
        config.pop("next_read_policy", None)
    if not config.get("action_plan"):
        config.pop("action_plan", None)
    else:
        module = Path(__file__).resolve().with_name("appworld_action_plan.py")
        config["action_plan_sha256"] = hashlib.sha256(module.read_bytes()).hexdigest()
        if args.model_replay and source.get("action_plan") and (
            config["action_plan_sha256"] != source.get("action_plan_sha256")
            or (not plan_failure_comparison
                and hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != source["driver_sha256"])
        ):
            raise ValueError("Action-plan comparison must use the same frozen driver and plan runtime")
    write_json(args.out / "run.json", {
        **config,
        "data_version": (data / "version.txt").read_text().strip(),
        "split_sha256": hashlib.sha256(split_file.read_bytes()).hexdigest(),
        "prompt_sha256": prompt_digest,
        **({"effective_prompt_sha256": hashlib.sha256(template.encode()).hexdigest()}
           if args.omit_react_example or args.compact_react_example else {}),
        "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "task_ids": task_ids,
    })
    args.docs = public_api_docs(data)

    def attempt(task_id):
        try:
            row = solve(args, task_id, template)
        except Exception as exc:
            row = {"task_id": task_id, "error": f"{type(exc).__name__}: {exc}"}
            write_json(args.out / task_id / "error.json", row)
        print(json.dumps(row), flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(attempt, task_ids))
    write_json(args.out / "results.json", results)
    if any("error" in row for row in results):
        raise SystemExit(1)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "_world":
        parser = argparse.ArgumentParser()
        parser.add_argument("task_id")
        parser.add_argument("--reuse-probes", action="store_true")
        parser.add_argument("--reuse-observed-pages", action="store_true")
        parser.add_argument("--reuse-observed-details", action="store_true")
        parser.add_argument("--reuse-empty-page-tails", action="store_true")
        parser.add_argument("--page-cursors", action="store_true")
        parser.add_argument("--page-action-preview", choices=("evidence", "diff"))
        parser.add_argument("--action-plan", action="store_true")
        parser.add_argument("--verifier", action="store_true")
        parser.add_argument("--next-read-binding", action="store_true")
        parser.add_argument("--batch-recovery", action="store_true")
        parser.add_argument("--identity-search", action="store_true")
        parser.add_argument("--batch-write-feedback", choices=("instruction", "receipts", "progress"))
        parser.add_argument("--reuse-rejected-writes", action="store_true")
        parser.add_argument("--search-scope-review", action="store_true")
        parser.add_argument("--session-recovery", action="store_true")
        parser.add_argument("--bind-session", action="store_true")
        parser.add_argument("--observe-error-shape", action="store_true")
        parser.add_argument("--check-repeated-read-successor", action="store_true")
        parser.add_argument("--reuse-read-session", action="store_true")
        parser.add_argument("--reuse-api-docs", action="store_true")
        parser.add_argument("--reuse-supervisor-reads", action="store_true")
        parser.add_argument("--count-native-dispatches", action="store_true")
        for name in ("seed", "steps", "apis", "step-apis"):
            parser.add_argument("--" + name, type=int, required=True)
        world_process(parser.parse_args(sys.argv[2:]))
        return
    if len(sys.argv) > 1 and sys.argv[1] == "_grade":
        score_process(sys.argv[2], Path(sys.argv[3]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "prompt", "out"):
        parser.add_argument("--" + name, required=True, type=lambda raw: Path(raw).resolve())
    parser.add_argument("--image", default="egab-appworld-engine:0.1.3-post1-offline")
    parser.add_argument("--split", choices=SPLIT_SIZES, default="dev")
    parser.add_argument("--mode", choices=("react", "generic", "receipt", "probe", "reuse",
                                          *COMMIT_MODES, *VERIFIER_MODES, SELECTIVE_PAGES,
                                          SELECTIVE_PAGE_RECEIPTS), default="react",
                        help="selective-page-receipts combines pagination receipts, action recovery and read caches")
    parser.add_argument("--review-on-page-gap", action="store_true",
                        help="Hold a write or completion only if a full page has no observed successor")
    parser.add_argument("--reuse-observed-pages", action="store_true",
                        help="Serve matching successful page reads until a request can change state")
    parser.add_argument("--reuse-observed-details", action=argparse.BooleanOptionalAction,
                        help="Reuse matching read-only detail responses (default in both selective modes)")
    parser.add_argument("--reuse-empty-page-tails", action=argparse.BooleanOptionalAction,
                        help="Serve proven empty pages within a cell on verified offset APIs")
    parser.add_argument("--reuse-page-review", action="store_true",
                        help="Skip the same pagination hold before submitting a successful write")
    parser.add_argument("--page-cursors", action="store_true",
                        help="Let the actor continue a reported query with its original arguments")
    parser.add_argument("--page-action-preview", choices=("evidence", "diff"),
                        help="Compare a pure action projection on a bound query before and after one read")
    parser.add_argument("--action-plan", choices=("execute", "redraft", "review"),
                        help="Prepare native call arguments from a read program, then execute or review them")
    parser.add_argument("--repair-action-plan", action="store_true",
                        help="Show documented plan signatures and allow one budgeted preparation repair")
    parser.add_argument("--restore-receipt-on-plan-failure", action="store_true",
                        help="Resume the receipt conversation when all attempts fail to prepare a plan")
    parser.add_argument("--resume-after-plan-failure", action="store_true",
                        help="Regenerate the archived actor continuation after failed preparation")
    parser.add_argument("--merge-page-sizes", action="store_true",
                        help="Recognize successors already covered by a wider read of the same query")
    parser.add_argument("--model-replay", type=lambda raw: Path(raw).resolve(),
                        help="Replay matching prompts from the archived pagination control")
    parser.add_argument("--replay-only", action="store_true",
                        help="Fail the episode if replay would require live inference")
    parser.add_argument("--write-recovery", choices=("advice", "receipts", "batch"),
                        help="Give recovery feedback after a native application write interrupts a cell")
    parser.add_argument("--login-recovery", action="store_true",
                        help="Show the documented username field after the first rejected login per app")
    parser.add_argument("--session-recovery", choices=("code", "tool"),
                        help="Offer the current user's documented app login after a witnessed authentication failure")
    parser.add_argument("--native-login-helper", action="store_true",
                        help="Give the actor the documented native login helper at the start of the episode")
    parser.add_argument("--reuse-read-session", action="store_true",
                        help="Supply an omitted token for a documented read after the actor logs in to that app")
    parser.add_argument("--reuse-api-docs", action="store_true",
                        help="Serve identical public documentation queries from a successful native response")
    parser.add_argument("--reuse-supervisor-reads", action=argparse.BooleanOptionalAction,
                        help="Cache fixed supervisor reads (default for selective-page-receipts)")
    parser.add_argument("--observe-error-shape", action="store_true",
                        help="Show the observed type and keys of a builtin object after a failed access")
    parser.add_argument("--observe-required-arguments", action="store_true",
                        help="Match native missing-argument errors to the public API parameters")
    parser.add_argument("--retry-session-binding", nargs="?", const="hint", choices=("hint", "native"),
                        help="Offer the login helper or bind the exact missing token through native login after a repeat")
    parser.add_argument("--recover-repeated-errors", action="store_true",
                        help="Give a targeted repair hint after the same cell fails twice in a row")
    parser.add_argument("--recover-repeated-reads", action="store_true",
                        help="Show observed query progress when the same successful read repeats")
    parser.add_argument("--check-repeated-read-successor", action="store_true",
                        help="Read one successor at the first eligible repeated full page")
    parser.add_argument("--compact-repeated-errors", action="store_true",
                        help="Keep only the latest copy of identical failures without successful API calls")
    examples = parser.add_mutually_exclusive_group()
    examples.add_argument("--repair-react-example", action="store_true",
                          help="Correct password filtering and token binding in the official ReAct example")
    examples.add_argument("--omit-react-example", action="store_true",
                          help="Use the original AppWorld rules and task without the worked conversation")
    examples.add_argument("--compact-react-example", action="store_true",
                          help="Use a shorter example of the same Spotify task with correct token binding")
    parser.add_argument("--identity-check", choices=("instruction", "receipts"),
                        help="Flag email search candidates without an exact match in the observed rows")
    parser.add_argument("--batch-write-feedback", choices=("instruction", "receipts", "progress"),
                        help="Show mixed native outcomes after a batch of application writes")
    parser.add_argument("--tool-feedback", choices=("instruction", "receipts"),
                        help="Compare a shared recovery instruction with native tool outcome evidence")
    parser.add_argument("--reuse-rejected-writes", action=argparse.BooleanOptionalAction,
                        help="Reuse confirmed duplicate rejections (default with selective-page-receipts and no write feedback)")
    parser.add_argument("--search-scope-review", choices=("instruction", "receipts"),
                        help="Check the relevance of an observed text query before following its page gap")
    parser.add_argument("--source-review", choices=("control", "receipts"),
                        help="Check explicitly named collections after a competing read or before a commit")
    parser.add_argument("--next-read-policy", choices=("direct", "effect", "information", "bound"),
                        help="Test which single documented read best informs the pending action")
    parser.add_argument("--next-read-alternative", type=int, choices=(1, 2, 3),
                        help="Replay a ranked alternative from the exact archived direct-choice slate")
    parser.add_argument("--repair-empty-action", action=argparse.BooleanOptionalAction,
                        help="Request a complete Python cell after an empty action (default in both selective modes)")
    parser.add_argument("--resume-at-empty-action", action="store_true",
                        help="Regenerate the archived receipt continuation after an empty action without repair")
    parser.add_argument("--resume-at-page-review", action="store_true",
                        help="Regenerate the archived continuation after the first pagination review")
    parser.add_argument("--review-thinking-budget", type=int,
                        help="Enable budgeted Qwen thinking on the next action after each page review")
    parser.add_argument("--reference", action="append", default=[],
                        type=lambda raw: Path(raw).resolve())
    parser.add_argument("--api-base", default="http://127.0.0.1:18783/v1")
    parser.add_argument("--model", default="qwen3.5-27b")
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--guided", action="store_true", help="Add public API discovery and delivery guidance")
    parser.add_argument("--jobs", type=int, default=24)
    parser.add_argument("--smoke", type=int, default=0)
    parser.add_argument("--task-id", action="append", default=[],
                        help="Run a named official Dev task (repeatable)")
    parser.add_argument("--progress", action="store_true",
                        help="Show progress and tool names as each turn runs")
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--apis", type=int, default=800)
    parser.add_argument("--step-apis", type=int, default=200)
    parser.add_argument("--output-tokens", type=int, default=1536)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.mode == SELECTIVE_PAGES:
        if args.page_cursors or args.write_recovery:
            parser.error("selective-pages does not include experimental cursors or write recovery")
        args.policy = args.mode
        args.mode = "commit-pagination"
        args.guided = args.review_on_page_gap = args.merge_page_sizes = args.reuse_observed_pages = True
        if args.reuse_observed_details is None and not args.model_replay:
            args.reuse_observed_details = True
    elif args.mode == SELECTIVE_PAGE_RECEIPTS:
        args.policy = args.mode
        args.mode = "commit-page-check-receipt"
        args.guided = args.review_on_page_gap = args.reuse_observed_pages = args.reuse_api_docs = True
        if args.reuse_observed_details is None:
            args.reuse_observed_details = True
        if args.reuse_supervisor_reads is None:
            args.reuse_supervisor_reads = True
        if args.reuse_rejected_writes is None:
            args.reuse_rejected_writes = not (
                args.batch_write_feedback or args.write_recovery or args.search_scope_review
            )
    args.reuse_supervisor_reads = bool(args.reuse_supervisor_reads)
    args.reuse_rejected_writes = bool(args.reuse_rejected_writes)
    if getattr(args, "policy", None) and args.repair_empty_action is None:
        args.repair_empty_action = True
    args.repair_empty_action = bool(args.repair_empty_action)
    if args.native_login_helper and (
        not args.guided or args.reference or args.model_replay or args.session_recovery or args.step_apis < 3
    ):
        parser.error("--native-login-helper requires a fresh guided rollout and at least three API calls per cell")
    if args.resume_at_empty_action and (
        args.mode != "commit-page-check-receipt" or not args.review_on_page_gap
        or not args.model_replay or args.replay_only or args.repair_empty_action
    ):
        parser.error("--resume-at-empty-action requires a receipt replay with live continuation and repair disabled")
    if args.resume_at_page_review and (
        args.mode not in ("commit-page-check-history", "commit-page-check-receipt", "verify-pages")
        or not args.guided or not args.review_on_page_gap or not args.repair_empty_action
        or not args.model_replay or args.replay_only or args.reuse_observed_pages or args.reuse_api_docs
    ):
        parser.error("--resume-at-page-review requires guided pagination review with action repair and live continuation")
    if args.review_thinking_budget is not None and (
        not 0 < args.review_thinking_budget < args.output_tokens
        or args.thinking or not args.model.lower().startswith("qwen3.5-")
        or args.mode != "commit-page-check-receipt" or not args.review_on_page_gap
        or (args.model_replay and not (args.resume_at_page_review or args.replay_only))
    ):
        parser.error("--review-thinking-budget requires Qwen3.5 pagination receipts and a budget below --output-tokens")
    if args.compact_repeated_errors and not args.recover_repeated_errors:
        parser.error("--compact-repeated-errors requires --recover-repeated-errors")
    if args.recover_repeated_reads and (args.mode != "react" or not args.guided or args.reference):
        parser.error("--recover-repeated-reads requires Guided ReAct")
    if args.reuse_read_session and (args.mode != "react" or not args.guided):
        parser.error("--reuse-read-session requires Guided ReAct")
    if args.reuse_api_docs and (
        not args.guided or not (args.mode == "react" or (
            args.mode == "commit-page-check-receipt" and args.review_on_page_gap
        ))
    ):
        parser.error("--reuse-api-docs requires Guided ReAct or guided selective pagination receipts")
    if args.reuse_supervisor_reads and not args.reuse_api_docs:
        parser.error("--reuse-supervisor-reads extends --reuse-api-docs")
    if args.check_repeated_read_successor and (not args.recover_repeated_reads or args.step_apis < 2):
        parser.error("--check-repeated-read-successor requires repeated read recovery and two API calls per cell")
    if args.session_recovery and args.step_apis < 3:
        parser.error("--session-recovery requires a budget of at least three API calls per cell")
    if args.retry_session_binding and (not args.session_recovery or not args.recover_repeated_errors):
        parser.error("--retry-session-binding requires --session-recovery and --recover-repeated-errors")
    if args.repair_react_example and (args.reference or args.model_replay):
        parser.error("--repair-react-example requires a fresh rollout")
    if (args.omit_react_example or args.compact_react_example) and (args.reference or args.model_replay):
        parser.error("Changing the worked example requires a fresh rollout")
    if args.review_on_page_gap and args.mode not in (*COMMIT_MODES, *VERIFIER_MODES):
        parser.error("--review-on-page-gap requires a commit or independent review mode")
    if args.reuse_observed_pages and (args.mode not in ("commit-pagination", "commit-page-check-receipt")
                                      or not args.review_on_page_gap):
        parser.error("--reuse-observed-pages requires selective pagination review")
    if args.reuse_observed_details and not args.reuse_observed_pages:
        parser.error("--reuse-observed-details requires --reuse-observed-pages")
    if args.reuse_empty_page_tails and not args.reuse_observed_pages:
        parser.error("--reuse-empty-page-tails requires --reuse-observed-pages")
    if args.reuse_page_review and (args.mode != "commit-pagination" or not args.review_on_page_gap):
        parser.error("--reuse-page-review requires selective pagination review")
    if args.page_action_preview:
        if args.mode != "commit-page-check-receipt" or not args.review_on_page_gap:
            parser.error("--page-action-preview requires selective pagination receipts")
        args.page_cursors = True
    if args.action_plan and (
        args.mode != "commit-page-check-receipt" or not args.guided or not args.review_on_page_gap
        or args.page_cursors or args.reuse_observed_pages or args.reuse_api_docs or args.source_review
        or args.search_scope_review or args.review_thinking_budget or args.replay_only
        or args.action_plan != "execute" and (not args.model_replay or args.resume_at_page_review)
    ):
        parser.error("Action plans require guided pagination receipts without other review or cache policies")
    if args.repair_action_plan and not args.action_plan:
        parser.error("--repair-action-plan requires --action-plan")
    if args.restore_receipt_on_plan_failure and (
        args.action_plan != "execute" or not args.repair_action_plan or args.resume_at_page_review
    ):
        parser.error("--restore-receipt-on-plan-failure requires direct execution with preparation repair")
    if args.resume_after_plan_failure and (
        args.action_plan != "execute" or not args.repair_action_plan or not args.model_replay
        or args.restore_receipt_on_plan_failure or args.resume_at_page_review
    ):
        parser.error("--resume-after-plan-failure requires an execution replay with preparation repair")
    if args.page_cursors and not args.page_action_preview and (
        args.mode != "commit-pagination" or not args.review_on_page_gap
    ):
        parser.error("--page-cursors requires selective pagination review")
    if args.merge_page_sizes and (args.mode != "commit-pagination" or not args.review_on_page_gap):
        parser.error("--merge-page-sizes requires selective pagination review")
    if args.reuse_rejected_writes and (args.batch_write_feedback or args.write_recovery
                                       or args.mode in (*VERIFIER_MODES, "probe", "reuse")):
        parser.error("--reuse-rejected-writes requires ordinary actor writes without experimental write feedback")
    if args.search_scope_review and (args.mode != "commit-page-check-receipt" or not args.review_on_page_gap
                                     or args.reuse_rejected_writes):
        parser.error("--search-scope-review requires selective pagination receipts")
    if args.source_review and (
        args.mode != "commit-page-check-receipt" or not args.review_on_page_gap
        or args.resume_at_page_review or args.search_scope_review
    ):
        parser.error("--source-review requires selective pagination receipts")
    if args.next_read_policy and (
        args.mode != "commit-page-check-receipt" or not args.guided or not args.review_on_page_gap
        or not args.repair_empty_action or not args.model_replay or not args.reference or args.replay_only
        or args.resume_at_page_review or args.action_plan or args.source_review or args.search_scope_review
        or args.reuse_observed_pages or args.reuse_api_docs or args.page_cursors
    ):
        parser.error("--next-read-policy requires the matched pagination receipt rollout")
    if args.next_read_alternative and (args.next_read_policy != "effect" or args.split != "dev"):
        parser.error("Alternative read continuations require an effect arm on the complete Dev split")
    if args.next_read_policy == "bound" and args.split != "dev":
        parser.error("Bound candidate diagnostics require the complete Dev split")
    if args.tool_feedback and (args.mode != "commit-page-check-receipt" or not args.model_replay
                               or not args.repair_empty_action or args.replay_only):
        parser.error("Tool feedback compares live continuations from a complete receipt run")
    if args.model_replay:
        receipt_action_recovery = args.mode == "commit-page-check-receipt" and (
            args.repair_empty_action or args.resume_at_empty_action
        )
        if args.reuse_api_docs and not args.replay_only:
            parser.error("Documentation reuse replay requires --replay-only")
        if args.reuse_rejected_writes:
            if not args.replay_only or args.smoke:
                parser.error("Write rejection reuse requires strict replay of the whole split")
        elif (args.login_recovery or args.identity_check or args.batch_write_feedback
              or args.search_scope_review or args.recover_repeated_errors or args.session_recovery
              or args.observe_error_shape or args.observe_required_arguments or args.recover_repeated_reads
              or args.reuse_read_session or args.reuse_api_docs or receipt_action_recovery
              or args.resume_at_page_review or args.source_review):
            if (args.smoke or (args.mode in VERIFIER_MODES and not args.resume_at_page_review) or args.write_recovery
                    or (args.page_cursors and not args.page_action_preview) or args.reuse_page_review):
                parser.error("Recovery replay requires a full split without other experimental feedback")
        elif args.reuse_observed_pages and args.mode == "commit-page-check-receipt":
            if not args.replay_only or not args.reference or args.smoke:
                parser.error("Receipt read reuse requires strict replay of the full split")
        elif not args.merge_page_sizes or not args.reference or args.smoke:
            parser.error("--model-replay requires the full comparison with --merge-page-sizes and --reference")
    if args.replay_only and not args.model_replay:
        parser.error("--replay-only requires --model-replay")
    if args.write_recovery and not args.merge_page_sizes:
        parser.error("--write-recovery requires --merge-page-sizes")
    if args.smoke and (args.split != "dev" or not 1 <= args.smoke < SPLIT_SIZES["dev"]):
        parser.error("Smoke tests use a prefix of the official dev split")
    if args.task_id and (args.split != "dev" or args.smoke or args.model_replay):
        parser.error("--task-id selects Dev tasks and cannot be combined with --smoke or --model-replay")
    run(args)


if __name__ == "__main__":
    main()
