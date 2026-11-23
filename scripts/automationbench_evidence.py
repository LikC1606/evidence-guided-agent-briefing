"""Collect and reuse observable evidence during a workflow episode."""

from __future__ import annotations

from collections import defaultdict
import json
import re
from urllib.parse import unquote, urlsplit


INSTRUCTIONS = """Work one requested outcome at a time. Search for API operations with api_search, such as list messages or query contacts. Give the app as service when known, then use api_fetch with record names and filters. Use the documented method and fill every URL placeholder from the task or observed data. Each result has an evidence number. For lists, check the relevant range and any next page. Use evidence_read to recover details from a stored result or find rows containing a literal name or ID.

Before updating, sending, or creating records, match the exact target and all inclusion and exclusion rules to the observed rows. Write a short check in your own reasoning if the task has several conditions. If a row refers to a policy, exception, or approval that could change the action, read that source before acting. Use the receipt to check the new state or read the record again if the result did not confirm the requested change. An accepted call only confirms what that call did.

A rejected call may provide a documented next lookup. Use it to fill the missing fact or revise the request. For a disconnected app, look for a different source that serves the same purpose. If evidence repeats, use an unseen route, a different filter, or the next page. When the requested effects are supported by receipts, finish with the work actually done."""

READ_WORDS = frozenset("get list search find read lookup query retrieve fetch download describe history".split())
COLLECTION_WORDS = frozenset("list search find query filter".split())
WRITE_WORDS = frozenset("create add update change delete remove send post schedule insert modify patch put set".split())
SEARCH_WORDS = frozenset("api endpoint endpoints tool request resource docs to the a and of for from".split())
PATH_SLOT = re.compile(r"\{([^{}]+)\}")


def terms(value):
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return re.findall(r"[a-z0-9]+", split.casefold())


def key(value):
    return "".join(terms(value))


def search_terms(value):
    for word in terms(value):
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        yield word


def json_value(value):
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return value


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def address(url):
    try:
        parsed = urlsplit(url)
    except ValueError:
        return url
    return unquote(parsed.netloc.casefold() + parsed.path).rstrip("/")


def preview(value, items=8, depth=5):
    """Keep row boundaries and expose any omitted suffix via evidence_read."""
    if isinstance(value, str):
        return value if len(value) <= 850 else value[:850] + " …"
    if depth == 0 and isinstance(value, (list, dict)):
        return f"<{len(value)} entries; inspect this path>"
    if isinstance(value, list):
        head = [preview(part, items, depth - 1) for part in value[:items]]
        if len(value) > items:
            head.append(f"<{len(value) - items} more entries; inspect this path>")
        return head
    if isinstance(value, dict):
        head = {k: preview(v, items, depth - 1) for k, v in list(value.items())[:14]}
        if len(value) > 14:
            head["_remaining_keys"] = len(value) - 14
        return head
    return value


class Catalog:
    """Rank the published API definitions using the actor's evidence request."""

    def __init__(self, schemas, compute_url, scorer):
        self.documents = []
        self.aliases = defaultdict(set)
        self.by_id = {}
        self.read_targets = defaultdict(list)
        names, descriptions = [], []
        for service, schema in sorted(schemas.items()):
            service_terms = terms(service)
            self.aliases[key(service)].add(service)
            if len(service_terms) > 1 and service_terms[0] in ("google", "microsoft"):
                self.aliases["".join(service_terms[1:])].add(service)
            for spec in sorted(schema["endpoints"], key=lambda row: row["id"]):
                url = compute_url(service, schema.get("baseUrl", ""), spec["path"])
                doc = {**spec, "url": url, "service": service}
                action = set(terms(spec["id"].split(".")[-1]))
                doc["read"] = spec["method"] == "GET" or bool(action & READ_WORDS and not action & WRITE_WORDS)
                doc["collection"] = bool(set(terms(".".join(spec["id"].split(".")[-2:]))) & COLLECTION_WORDS)
                self.documents.append(doc)
                self.by_id[spec["id"]] = doc
                path = PATH_SLOT.sub("", spec["path"])
                names.append(" ".join(search_terms(f"{service} {spec['id']} {path}")))
                parameter_help = " ".join(p.get("description", "") for p in spec.get("parameters", {}).values()
                                          if isinstance(p, dict))
                descriptions.append(" ".join(search_terms(f"{spec.get('description', '')} {parameter_help}")))
                if spec["method"] == "GET" and PATH_SLOT.search(url):
                    pattern = "[^/]+".join(re.escape(part) for part in PATH_SLOT.split(address(url))[::2])
                    self.read_targets[service].append(re.compile(pattern))
        self.names = scorer(names)
        self.descriptions = scorer(descriptions)

    def service(self, service):
        matches = self.aliases.get(key(service), ())
        return next(iter(matches)) if len(matches) == 1 else None

    def find_service(self, query):
        words = terms(query)
        matches = {self.service("".join(words[i:i + count]))
                   for i in range(len(words)) for count in (1, 2, 3)} - {None}
        return matches.pop() if len(matches) == 1 else None

    def rank(self, query, *, service=None, method=None, unavailable=()):
        exact = self.by_id.get(query.strip())
        if exact and exact["service"] not in unavailable and (not service or exact["service"] == service):
            if not method or exact["method"] == method:
                return [exact]
        words = set(search_terms(query)) - SEARCH_WORDS
        if service:
            words -= set(search_terms(service))
        looking_to_read = bool(words & READ_WORDS and not words & WRITE_WORDS)
        looking_for_collection = looking_to_read and bool(words & COLLECTION_WORDS)
        if looking_for_collection:
            words.update(("list", "search", "query"))
        search = " ".join(sorted(words))
        names = self.names.scores(search)
        descriptions = self.descriptions.scores(search)
        ranked = []
        for i, doc in enumerate(self.documents):
            if doc["service"] in unavailable or (service and service != doc["service"]):
                continue
            if method and doc["method"] != method:
                continue
            if looking_to_read and not doc["read"]:
                continue
            score = names[i] * 2 + descriptions[i]
            if words and score == 0:
                continue
            if looking_for_collection and doc["collection"]:
                score *= 1.75
            ranked.append((score, doc["id"], doc))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        return [doc for _, _, doc in ranked]

    def has_target_read(self, service, url):
        return any(pattern.fullmatch(address(url)) for pattern in self.read_targets.get(service, ()))


def card(doc, *, detail=False):
    result = {k: doc[k] for k in ("id", "service", "method", "url")}
    result["description"] = doc.get("description", "")[:500 if detail else 210]
    if parameters := doc.get("parameters"):
        result["parameters"] = {name: {
            k: (v[:500 if detail else 120] if isinstance(v, str) else v)
            for k, v in spec.items() if k in {"location", "required", "description", "type", "enum", "default"}
        } for name, spec in parameters.items() if isinstance(spec, dict)}
    if request := doc.get("request"):
        result["request"] = request[:1800 if detail else 650] if isinstance(request, str) else preview(request)
    return result


class Evidence:
    """One episode's public API documents, observations, and attempted checks."""

    def __init__(self, catalog, service_for_url, *, tool_limit):
        self.catalog = catalog
        self.service_for_url = service_for_url
        self.tool_limit = tool_limit
        self.events = []
        self.unavailable = {}
        self.search_presented = defaultdict(set)
        self.scopes = []
        self.data = {}
        self.latest_read = {}
        self.read_results = {}
        self.checked_targets = {}
        self.epoch = 0
        self.recovery_discoveries = set()

    def record(self, event, *, via):
        event["via"] = via
        self.events.append(event)
        return event

    def local(self, name, args, turn, data, *, via="actor", outcome="returned"):
        number = len(self.events) + 1
        return self.record({"index": number, "turn": turn, "name": name, "args": args,
                            "outcome": outcome, "response": wire(data)}, via=via)

    def search(self, args, turn, *, via="actor"):
        query = str(args.get("query", "")).strip()[:500]
        named = str(args.get("service", "")).strip()
        service = self.catalog.service(named) if named else self.catalog.find_service(query)
        method = str(args.get("method", "")).upper().strip() or None
        try:
            count = max(1, min(int(args.get("top_k", 4)), 5))
        except (TypeError, ValueError):
            count = 4
        if method and method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            return self.local("api_search", args, turn, {"issue": "Use an HTTP method or omit it."}, via=via)
        if named and not service:
            return self.local("api_search", args, turn,
                              {"issue": f"Unknown service {named}. Omit service to search the public catalog."}, via=via)
        blocked = service in self.unavailable
        if blocked:
            query = " ".join(word for word in terms(query) if word not in terms(service))
        scope = None if blocked else service
        ranked = self.catalog.rank(query, service=scope, method=method, unavailable=self.unavailable)
        if not ranked and scope:
            ranked = self.catalog.rank("list search query", service=scope, method=method, unavailable=self.unavailable)
        same_choices = (service, method, tuple(doc["id"] for doc in ranked[:5]))
        shown = self.search_presented[same_choices]
        exact_id = query in self.catalog.by_id
        candidates = [doc for doc in ranked if exact_id or doc["id"] not in shown][:count]
        shown.update(doc["id"] for doc in candidates)
        result = {"query": query, "results": [card(doc, detail=exact_id) for doc in candidates]}
        if blocked:
            result["unavailable"] = {service: self.unavailable[service]}
            result["next"] = "Check an alternative only if it can serve the requested purpose."
        if not candidates:
            result["next"] = "No unseen matching endpoints in this search. Use an earlier result or change the fact or app being sought."
        event = self.local("api_search", args, turn, result, via=via)
        shown_services = {doc["service"] for doc in candidates}
        if service and not blocked:
            shown_services.add(service)
        if shown_services:
            self.scopes.append((query, shown_services))
        return event

    def inspect(self, args, turn):
        source = re.fullmatch(r"[Ee]?(\d+)", str(args.get("source", "")))
        number = int(source[1]) if source else 0
        if number not in self.data:
            return self.local("evidence_read", args, turn, {"issue": "Use the evidence number from a successful API result."})
        value, epoch = self.data[number]
        path = str(args.get("path", ""))
        try:
            for fragment in path.strip("/").split("/") if path.strip("/") else ():
                fragment = fragment.replace("~1", "/").replace("~0", "~")
                value = value[int(fragment)] if isinstance(value, list) else value[fragment]
        except (KeyError, TypeError, ValueError, IndexError):
            return self.local("evidence_read", args, turn, {"issue": f"Path {path} was absent in E{number}."})
        needle = str(args.get("contains", "")).strip().casefold()
        try:
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            offset = 0
        if not path and not isinstance(value, list) and isinstance(value, dict) and needle:
            top_lists = [(len(items), name) for name, items in value.items() if isinstance(items, list)]
            if top_lists:
                _, name = max(top_lists)
                path, value = f"/{name}", value[name]
        result = {"source": f"E{number}", "path": path, "observed_before_later_non_get": epoch != self.epoch}
        if isinstance(value, list):
            rows = [{"index": i, "value": item} for i, item in enumerate(value)
                    if not needle or needle in wire(item).casefold()]
            result.update(total=len(value), matched=len(rows), offset=offset,
                          rows=[{"index": row["index"], "value": preview(row["value"], items=18)}
                                for row in rows[offset:offset + 8]])
        elif isinstance(value, str):
            result.update(total_characters=len(value), offset=offset, text=value[offset:offset + 3000])
        else:
            result["value"] = preview(value)
        return self.local("evidence_read", args, turn, result)

    def next_search(self, event, service):
        error = event.get("native_error", {})
        url = event["args"].get("url", "")
        message = error.get("message", "")
        missing_route = message.startswith(("No handler for ", "Unknown API URL"))
        missing_record = error.get("code") == 404 and not missing_route and "not found" in message.casefold()
        disconnected = error.get("code") == 401 and service and message.startswith(f"No {service} account is connected ")
        if disconnected:
            self.unavailable[service] = f"E{event['index']}"
        if not (missing_route or missing_record or disconnected):
            return None
        try:
            path = urlsplit(url).path
        except ValueError:
            path = url
        method = event["args"].get("method", "").upper()
        recent = next((query for query, services in reversed(self.scopes) if service in services), "")
        path_terms = [word for word in terms(path) if not any(ch.isdigit() for ch in word)]
        # The actor's last lookup names the purpose. The failed URL adds the resource.
        actions = ["list", "search", "query"] if missing_record else [method.casefold()]
        query = " ".join(dict.fromkeys([*actions, *terms(recent), *path_terms[-10:]]))
        signature = (service, query if missing_record else address(url), method)
        if signature in self.recovery_discoveries or len(self.events) >= self.tool_limit:
            return None
        self.recovery_discoveries.add(signature)
        args = {"query": query, "top_k": 3}
        if service and self.catalog.service(service):
            args["service"] = service
        return self.search(args, event["turn"], via="repair_discovery")

    def collect(self, event, *, method, url):
        if event["outcome"] != "returned":
            return
        payload = json_value(event["response"])
        if method != "GET":
            self.epoch += 1
        self.data[event["index"]] = (payload, self.epoch)
        if method == "GET":
            self.latest_read[address(url)] = event
            signature = (address(url), event["args"].get("params"), self.epoch)
            earlier = self.read_results.get(signature)
            if earlier is not None and earlier["response"] == event["response"]:
                event["unchanged_from"] = earlier["index"]
            else:
                self.read_results[signature] = event

    def observe(self, event):
        prefix = f"E{event['index']}"
        payload = json_value(event["response"])
        if event["name"] == "api_fetch" and event["outcome"] == "returned" and len(event["response"]) > 5600:
            payload = {"preview": preview(payload), "source": prefix,
                       "next": "Use evidence_read to inspect omitted rows or retrieve full text."}
        result = {"evidence": prefix, "result": payload}
        if event["name"] == "api_fetch" and event["outcome"] == "returned":
            result["request"] = {k: event["args"][k] for k in ("method", "url")}
        if "unchanged_from" in event:
            result["same_result_as"] = f"E{event['unchanged_from']}"
            result["next"] = "The read returned the same data. Inspect the stored result or change the resource, filter, or page."
        return result

    def step(self, call, turn, dispatch):
        name, args = call["name"], call["arguments"]
        if name == "api_search":
            return self.observe(self.search(args, turn))
        if name == "evidence_read":
            return self.observe(self.inspect(args, turn))
        if name != "api_fetch" or not all(isinstance(args.get(k), str) for k in ("method", "url")):
            return self.observe(self.record(dispatch(call, len(self.events) + 1, turn), via="actor"))

        method, url = args["method"].upper(), args["url"]
        service = self.service_for_url(url)
        target = address(url)
        if service in self.unavailable:
            event = self.local(name, args, turn, {"issue": "The workspace denied access to this app.",
                               "observed_at": self.unavailable[service], "next": "Search for another source."},
                               outcome="held")
            return self.observe(event)

        target_read = self.latest_read.get(target)
        checking_this_turn = self.checked_targets.get(target) == turn or (target_read and target_read["turn"] == turn)
        can_check_target = method in {"PUT", "PATCH", "DELETE"} and self.catalog.has_target_read(service, url)
        if can_check_target and checking_this_turn:
            event = self.local(name, args, turn, {"issue": "Check the result of this turn's read before writing."},
                               outcome="held")
            return self.observe(event)
        if (can_check_target and target_read is None and target not in self.checked_targets
                and len(self.events) + 1 < self.tool_limit):
            self.checked_targets[target] = turn
            held = self.local(name, args, turn, {"issue": "Write held while checking the target record."},
                              outcome="held")
            check = {"name": "api_fetch", "arguments": {"method": "GET", "url": url}}
            observed = self.record(dispatch(check, len(self.events) + 1, turn), via="target_read")
            self.collect(observed, method="GET", url=url)
            result = self.observe(held)
            result["target_read"] = self.observe(observed)
            if observed["outcome"] == "returned":
                result["next"] = "Check the returned record against the task and resubmit the write only if supported."
            else:
                result["next"] = "The target read failed. Look up the record or correct the request before writing."
                if recovery := self.next_search(observed, service):
                    result["repair_discovery"] = self.observe(recovery)
            return result

        normalized = {"name": name, "arguments": {**args, "method": method}}
        event = self.record(dispatch(normalized, len(self.events) + 1, turn), via="actor")
        self.collect(event, method=method, url=url)
        result = self.observe(event)
        if event["outcome"] == "rejected" and (recovery := self.next_search(event, service)):
            result["repair_discovery"] = self.observe(recovery)
        return result
