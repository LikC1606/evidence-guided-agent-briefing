from scripts.effect_feedback import EffectFeedback


def test_effect_feedback_requires_an_explicit_empty_field():
    adviser = EffectFeedback()
    requested = {"item": {"name": "example", "state": "open", "tag": "blue", "count": 0}}
    result = {"item": {"state": "OPEN", "tag": "", "count": None}}
    note = adviser.observe("update", requested, result, ref="2", response_path=("result",))
    assert "receipt.result.item.tag" in note
    assert "receipt.result.item.count" in note
    assert "item.name" not in note and "item.state" not in note
    assert adviser.observe("update", requested, result, ref="3") is None
