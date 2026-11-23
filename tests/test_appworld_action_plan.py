import pytest

from scripts.appworld_action_plan import ActionPlan


def test_plan_preparation_reads_all_pages_and_keeps_writes_staged_after_an_error():
    search = ("directory", "search_people")
    write = ("phone", "send_text_message")
    docs = {
        search: {"method": "GET", "parameters": [
            {"name": "page_index", "default": 0, "required": False},
            {"name": "page_limit", "default": 2, "required": False},
        ]},
        write: {"method": "POST", "parameters": [
            {"name": "person_id", "required": True}, {"name": "message", "required": True},
        ]},
    }
    pages = [[{"id": 1}, {"id": 2}], [{"id": 3}]]
    requests = []

    def request(endpoint, arguments):
        requests.append((endpoint, arguments))
        if endpoint == search:
            return pages[arguments["page_index"]]
        return {}

    def plan():
        return ActionPlan(docs, request, lambda api: api == search, lambda _: None,
                          lambda: 20 - len(requests), read_limit=10, step_limit=10)

    source = """from datetime import datetime, timedelta

def contact_people():
    cutoff = datetime.fromisoformat("2025-01-01") + timedelta(days=1)
    for person in rows("directory", "search_people"):
        if person["id"] >= cutoff.day:
            emit("phone", "send_text_message", person_id=person["id"], message="hello")

contact_people()"""
    with pytest.raises(KeyError, match="missing"):
        plan().prepare(source + '\n{}["missing"]', "write")
    assert [endpoint for endpoint, _ in requests] == [search, search]

    candidate = plan()
    packet = candidate.prepare(source, "write")
    assert [args["page_index"] for _, args in requests] == [0, 1, 0, 1]
    assert len(packet["calls"]) == 2
    candidate.apply()
    assert requests[-2:] == [
        (write, {"person_id": 2, "message": "hello"}),
        (write, {"person_id": 3, "message": "hello"}),
    ]
