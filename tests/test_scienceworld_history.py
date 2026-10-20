from copy import deepcopy

import pytest

from scripts.scienceworld_history import render_public_history


OUTSIDE = (
    'This outside location is called the outside. Here you see: \n'
    '\tthe agent\n\ta fire pit (containing nothing)\nYou also see:\n'
    '\tA door to the foundry (that is open)\n'
    '\tA door to the greenhouse (that is closed)\n'
    '\tA door to the kitchen (that is open)\n'
)
FOUNDRY = (
    'This room is called the foundry. In it, you see: \n'
    '\tthe agent\n\ta blast furnace, which is turned off. The blast furnace door is closed. \n'
    '\ta sink, which is turned off. In the sink is: nothing.\n'
    '\ta table. On the table is: nothing.\nYou also see:\n'
    '\tA door to the outside (that is open)\n'
)
KITCHEN = (
    'This room is called the kitchen. In it, you see: \n'
    '\tthe agent\n\ta cupboard. The cupboard door is closed. \nYou also see:\n'
    '\tA door to the bathroom (that is closed)\n'
    '\tA door to the hallway (that is closed)\n'
    '\tA door to the outside (that is open)\n'
)
GREENHOUSE = (
    'This room is called the greenhouse. In it, you see: \n'
    '\tthe agent\n\ta bee hive. The bee hive door is open. \n'
    '\ta flower pot 1 (containing soil, a unknown D plant in the reproducing stage '
    'with medium leaves. On the unknown D plant you see: a small blue flower. )\n'
    '\ta flower pot 4 (containing soil, a unknown D plant in the reproducing stage '
    'with medium leaves. On the unknown D plant you see: a medium blue flower. )\n'
    '\ta flower pot 5 (containing soil)\n\ta flower pot 6 (containing soil)\n'
    '\ta flower pot 8 (containing soil)\n\ta flower pot 9 (containing soil)\n'
    'You also see:\n\tA door to the hallway (that is closed)\n'
    '\tA door to the outside (that is closed)\n'
)
INVENTORY = 'In your inventory, you see:\n\tan orange\n'


def snapshot(look=OUTSIDE, *, inventory=INVENTORY, score=0, native_moves=0, goal='Boil caesium.'):
    return dict(goal=goal, look=look, inventory=inventory, score=score, native_moves=native_moves)


def episode(views):
    snapshots = [snapshot(view, native_moves=index) for index, view in enumerate(views)]
    observations = ['Initial location.'] + ['You decide to wait for 1 iterations.'] * (len(views) - 1)
    turns = [dict(thought='Observe the experiment.', action='wait1') for _ in views[1:]]
    return observations, snapshots, turns


def test_x01_previous_room_exits_and_empty_search_results_survive_navigation():
    observations, snapshots, turns = episode([OUTSIDE, FOUNDRY, KITCHEN, OUTSIDE, FOUNDRY])
    for index, room in enumerate(('foundry', 'kitchen', 'outside', 'foundry')):
        observations[index + 1] = f'You move to the {room}.'
        turns[index].update(thought=f'Search the {room}.', action=f'go {room}')

    rendered = render_public_history(observations, snapshots, turns)

    assert 'hallway' not in snapshots[-1]['look']
    assert '\tA door to the hallway (that is closed)\n' in rendered
    assert '\ta table. On the table is: nothing.\n' in rendered
    assert rendered.count(OUTSIDE) == 1
    assert rendered.count(FOUNDRY) == 1
    assert rendered.index(KITCHEN) < rendered.index('Decision 3\n')
    assert 'Decision 4\nThought: Search the foundry.\nAction: go foundry\n' in rendered


def test_x03_parent_flower_evidence_survives_seeds_and_parent_death():
    initial = GREENHOUSE.replace(
        '. On the unknown D plant you see: a small blue flower. ', '',
    ).replace('. On the unknown D plant you see: a medium blue flower. ', '')
    seeds = GREENHOUSE.replace('a medium blue flower', 'a spherical unknown D seed')
    dead = seeds.replace(
        'a unknown D plant in the reproducing stage with medium leaves. '
        'On the unknown D plant you see: a spherical unknown D seed.',
        'a dead unknown D plant, a spherical unknown D seed',
    )
    observations, snapshots, turns = episode([initial, GREENHOUSE, seeds, dead])
    for state in snapshots:
        state['goal'] = 'Determine whether medium flower size is dominant or recessive.'
    observations[1] = 'You pour the contents of the jug into the flower pot 1.'
    turns[0]['action'] = 'pour jug in flower pot 1'

    rendered = render_public_history(observations, snapshots, turns)

    assert 'medium blue flower' not in snapshots[0]['look']
    assert 'medium blue flower' not in snapshots[-1]['look']
    assert 'a small blue flower' in rendered
    assert 'a medium blue flower' in rendered
    assert 'a dead unknown D plant' in rendered
    assert rendered.index('Decision 1\n') < rendered.index('a medium blue flower')
    assert rendered.index('a medium blue flower') < rendered.index('Decision 2\n')
    assert observations[1] in rendered


def test_unchanged_views_are_omitted_but_every_decision_result_remains():
    data = episode([OUTSIDE] * 8)
    data[1][-1].update(score=41, native_moves=123)
    rendered = render_public_history(*data)

    assert rendered.count(OUTSIDE) == 1
    assert rendered.count(INVENTORY) == 1
    assert rendered.count('Task goal:\nBoil caesium.') == 1
    assert rendered.count('Environment observation: You decide to wait for 1 iterations.') == 7
    assert 'Decision 7\nThought: Observe the experiment.\nAction: wait1\n' in rendered
    assert 'Native score: 41/100; moves: 123' in rendered


def test_diff_uses_previous_view_in_same_scope_after_visiting_another_room():
    open_door = KITCHEN.replace('hallway (that is closed)', 'hallway (that is open)')
    rendered = render_public_history(*episode([KITCHEN, OUTSIDE, open_door]))

    assert 'Free look (changes since decision 0; unified diff):\n' in rendered
    assert 'Scope: This room is called the kitchen. In it, you see: \n' in rendered
    assert '--- decision 0\n+++ decision 2\n' in rendered
    assert '-\tA door to the hallway (that is closed)\n' in rendered
    assert '+\tA door to the hallway (that is open)\n' in rendered
    assert OUTSIDE in rendered


def test_repeated_lines_and_original_whitespace_are_preserved_in_changes():
    stable = '\n'.join(f'\tunchanged object {index} with public description' for index in range(30)) + '\n'
    before = 'Room.\n' + stable + '\ta adult bee\n' * 3 + '\twater \t  \n'
    after = 'Room.\n' + stable + '\ta adult bee\n' * 2 + '\twater \t \n'
    rendered = render_public_history(*episode([before, after]))

    assert before in rendered
    delta = rendered.split('Free look (changes since decision 0; unified diff):\n')[1]
    assert delta.count('-\ta adult bee\n') == 1
    assert '+\ta adult bee\n' not in delta
    assert '-\twater \t  \n' in delta
    assert '+\twater \t \n' in delta
    assert '@@ ' in delta


def test_missing_line_ending_has_explicit_marker_in_diff():
    stable = 'Room.\n' + ('\tunchanged public object\n' * 30)
    rendered = render_public_history(*episode([stable + '\tseed', stable + '\tflower']))

    assert '-\tseed\n\\ No newline at end of file\n' in rendered
    assert '+\tflower\n\\ No newline at end of file\n' in rendered


def test_large_change_uses_full_view_and_keeps_the_old_view():
    before, after = 'Room.\nold contents', 'Room.\nnew contents'
    rendered = render_public_history(*episode([before, after]))

    assert rendered.count('Free look (full):\n') == 2
    assert before in rendered and after in rendered
    assert 'unified diff' not in rendered


def test_inventory_changes_and_goal_changes_are_preserved_without_mutating_inputs():
    observations, snapshots, turns = episode([OUTSIDE, OUTSIDE, OUTSIDE])
    snapshots[1]['inventory'] = INVENTORY + '\ta seed jar (containing nothing)\n'
    snapshots[2].update(inventory=INVENTORY, goal='Determine flower dominance.', score=19)
    turns[0].update(score=0, reward_delta=0, parser_feedback=None, private_field='DO NOT RENDER')
    data = observations, snapshots, turns
    before = deepcopy(data)

    rendered = render_public_history(*data)

    assert data == before
    assert snapshots[-1]['score'] == 19
    assert 'Native score: 19/100; moves: 2' in rendered
    assert '\ta seed jar (containing nothing)' in rendered
    assert rendered.index('Task goal:\nBoil caesium.') < rendered.index('Determine flower dominance.')
    assert 'DO NOT RENDER' not in rendered
    assert rendered == render_public_history(*data)


def test_inventory_diffs_follow_previous_inventory_even_when_rooms_change():
    data = episode([OUTSIDE, FOUNDRY, KITCHEN])
    original = INVENTORY + ''.join(f'\tpublic item {index}\n' for index in range(30))
    data[1][0]['inventory'] = original
    data[1][1]['inventory'] = original + '\ta seed jar\n'
    data[1][2]['inventory'] = original

    rendered = render_public_history(*data)

    assert original in rendered
    assert 'Free inventory (changes since decision 0; unified diff):\n' in rendered
    assert '+\ta seed jar\n' in rendered
    assert 'Free inventory (changes since decision 1; unified diff):\n' in rendered
    assert '-\ta seed jar\n' in rendered


def test_carriage_returns_in_original_public_text_are_preserved():
    stable = 'Room.\r\n' + ('\tpublic object\r\n' * 30)
    before, after = stable + '\tseed\r\n', stable + '\tflower\r\n'
    rendered = render_public_history(*episode([before, after]))

    assert before in rendered
    assert '-\tseed\r\n' in rendered
    assert '+\tflower\r\n' in rendered


def test_initial_state_only_accepts_sequences_and_preserves_negative_native_score():
    data = (('Initial.',), (snapshot(score=-1),), ())
    rendered = render_public_history(*data)

    assert rendered.startswith('Initial observation:\nInitial.')
    assert 'Native score: -1/100; moves: 0' in rendered


@pytest.mark.parametrize('mutate', [
    lambda obs, states, turns: obs.clear(),
    lambda obs, states, turns: states.pop(),
    lambda obs, states, turns: turns.clear(),
    lambda obs, states, turns: obs.__setitem__(0, None),
    lambda obs, states, turns: states.__setitem__(0, None),
    lambda obs, states, turns: states[0].pop('goal'),
    lambda obs, states, turns: states[0].update(hidden_state='not public'),
    lambda obs, states, turns: states[0].update(goal=3),
    lambda obs, states, turns: states[0].update(inventory=None),
    lambda obs, states, turns: states[0].update(look=''),
    lambda obs, states, turns: states[0].update(look='\nRoom.'),
    lambda obs, states, turns: states[0].update(score=True),
    lambda obs, states, turns: states[0].update(score=0.0),
    lambda obs, states, turns: states[0].update(native_moves=-1),
    lambda obs, states, turns: states[0].update(native_moves=True),
    lambda obs, states, turns: turns.__setitem__(0, None),
    lambda obs, states, turns: turns[0].pop('thought'),
    lambda obs, states, turns: turns[0].update(thought=None),
    lambda obs, states, turns: turns[0].update(action='   '),
])
def test_malformed_histories_fail_before_rendering(mutate):
    data = episode([OUTSIDE, FOUNDRY])
    mutate(*data)
    with pytest.raises(ValueError):
        render_public_history(*data)


@pytest.mark.parametrize('bad', [None, 'text', b'text', {}, iter(())])
@pytest.mark.parametrize('index', [0, 1, 2])
def test_nonsequence_inputs_are_rejected(bad, index):
    data = list(episode([OUTSIDE, FOUNDRY]))
    data[index] = bad
    with pytest.raises(ValueError):
        render_public_history(*data)
