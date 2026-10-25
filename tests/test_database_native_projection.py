"""Native scoring stays private while public episodes and rewards stay usable."""

from dataclasses import dataclass
import json
from types import SimpleNamespace

import pytest

from scripts import benchmark_database as database


@dataclass
class PublicObservation:
    content: str
    instance_complete: bool
    metadata: dict


class PrivateTerminal:
    instance_complete = True

    @property
    def content(self):
        raise AssertionError("Native terminal content must not be read")

    @property
    def metadata(self):
        raise AssertionError("Native terminal metadata must not be read")


class RewardOnlyOutcome:
    def __init__(self, index, success, reward):
        self.instance_id = f"public-question-{index}"
        self.instance_index = index
        self.success = success
        self.reward = reward

    @property
    def metadata(self):
        raise AssertionError("Native outcome metadata must not be read")

    @property
    def raw_metric_name(self):
        raise AssertionError("Unrequested native metrics must not be read")

    def __deepcopy__(self, memo):
        raise AssertionError("Project named outcome fields instead of copying native objects")


def native_interface():
    return SimpleNamespace(ContinualLearningSystem=object, Observation=PublicObservation)


@pytest.mark.parametrize("arm", database.ARMS)
def test_terminal_boundary_never_reads_private_fields_or_stores_them(tmp_path, arm):
    class NoGeneration:
        def __init__(self):
            self.calls, self.context = [], {}

        def generate(self, *args, **kwargs):
            raise AssertionError("Terminal lifecycle processing must not generate a model request")

    plan = {**database.CALLER_DEFAULTS, "protocol_revision": 11, "assistance_mode": "brief"}
    session = database.DatabaseSession(NoGeneration(), plan, arm, 0, tmp_path)
    session.start_question(SimpleNamespace(prompt="A public question.", instance_id="public-question-0",
                                           instance_index=0))
    action = {"action": "ANSWER", "content": "actor-proposed-value"}
    session.current["actions"].append(action)
    session.executed_action = action
    system = database.native_system(session, native_interface())
    system.observe(PrivateTerminal())

    episode = session.episodes[0]
    assert episode["receipts"][0]["instance_complete"] is True
    assert episode["receipts"][0]["observation"] == "Terminal feedback withheld."
    assert session.current is None and session.messages == []
    assert session.model.calls == []
    assert json.loads(next(tmp_path.glob("*--q-00.json")).read_text()) == episode


def test_nonterminal_observation_passes_through_without_inspecting_metadata():
    class PublicReceipt:
        instance_complete = False
        content = "Public executed SQL observation."

        @property
        def metadata(self):
            raise AssertionError("The boundary does not need observation metadata")

    observed = []
    session = SimpleNamespace(observe=lambda observation, next_query: observed.append((observation, next_query)))
    system = database.native_system(session, native_interface())
    observation, next_query = PublicReceipt(), object()
    system.observe(observation, next_query)
    assert observed == [(observation, next_query)]


def test_native_result_projection_uses_only_reward_identity_and_owned_cost():
    outcomes = [RewardOnlyOutcome(0, True, 0.8), RewardOnlyOutcome(1, False, 0.0)]
    cost = {"model_calls": 4, "tokens": {"total_tokens": 30}}
    memory = {"facts": []}
    record = database.public_result_record(outcomes, arm="egab_experience", run_index=0,
                                          total_queries=3, cost=cost, memory=memory)

    assert record["score"] == 0.4
    assert record["metrics"] == {"correct": 1, "total_questions": 2, "total_queries": 3}
    assert record["outcomes"] == [
        {"instance_id": "public-question-0", "instance_index": 0, "success": True, "reward": 0.8},
        {"instance_id": "public-question-1", "instance_index": 1, "success": False, "reward": 0.0},
    ]
    assert record["cost"] == cost and record["memory"] == memory
    assert record["summary"] == "Native terminal feedback withheld."
    assert "metadata" not in json.dumps(record)


def test_historical_outcome_projection_drops_arbitrary_metadata():
    outcomes = [{"instance_id": "public-question-0", "instance_index": 0, "success": True,
                 "reward": 0.7, "metadata": {"answer": "PRIVATE_OUTCOME_MARKER"},
                 "raw_metric_value": "PRIVATE_METRIC_MARKER"}]
    record = database.public_result_record(outcomes, arm="baseline", run_index=0,
                                          total_queries=1, cost={"model_calls": 2})
    assert record["score"] == 0.7
    assert set(record["outcomes"][0]) == {"instance_id", "instance_index", "success", "reward"}
    assert "PRIVATE_" not in json.dumps(record)
    assert "memory" not in record
