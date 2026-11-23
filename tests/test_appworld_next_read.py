from scripts.appworld_next_read import effect_signature, rank_reads


def test_read_can_disclose_more_information_without_resolving_the_action():
    # Four plausible situations call for exactly the same transfer.
    # Only the fifth changes its amount. The first query gives stronger
    # general discrimination but cannot distinguish one important pair.
    effects = [
        effect_signature({"operation": " transfer ", "targets": [19], "values": {"amount": amount}})
        for amount in (54, 54, 54, 54, 64)
    ]
    reads = [
        {"index": 0, "outcomes": ["first", "second", "third", "fourth", "fourth"]},
        {"index": 1, "outcomes": ["same", "same", "same", "same", "different"]},
        {"index": 2, "outcomes": ["same", "same", "same", "same", None]},
    ]
    assert rank_reads(reads, 0, effects, "information")[0]["index"] == 0
    assert rank_reads(reads, 0, effects, "effect")[0]["index"] == 1
    assert rank_reads(reads, 0, effects, "effect")[-1]["separated_effect_pairs"] == 0
