"""Render ScienceWorld's public observations without discarding earlier views."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from difflib import unified_diff


_SNAPSHOT_FIELDS = {'goal', 'look', 'inventory', 'score', 'native_moves'}


def _validate(observations, snapshots, turns):
    for name, value in (('observations', observations), ('snapshots', snapshots), ('turns', turns)):
        if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
            raise ValueError(f'{name} must be a sequence')
    if len(observations) != len(turns) + 1 or len(snapshots) != len(observations):
        raise ValueError('observations and snapshots must include the initial state and every turn')
    for index, observation in enumerate(observations):
        if not isinstance(observation, str):
            raise ValueError(f'observations[{index}] must be text')
    for index, snapshot in enumerate(snapshots):
        if not isinstance(snapshot, Mapping) or set(snapshot) != _SNAPSHOT_FIELDS:
            raise ValueError(f'snapshots[{index}] must contain exactly the public snapshot fields')
        if any(not isinstance(snapshot[key], str) for key in ('goal', 'look', 'inventory')):
            raise ValueError(f'snapshots[{index}] goal, look and inventory must be text')
        if not snapshot['look'].splitlines() or not snapshot['look'].splitlines()[0].strip():
            raise ValueError(f'snapshots[{index}] look must have a nonempty first line')
        if (type(snapshot['score']) is not int or type(snapshot['native_moves']) is not int
                or snapshot['native_moves'] < 0):
            raise ValueError(f'snapshots[{index}] score and native_moves must be integer public values')
    for index, turn in enumerate(turns):
        if (not isinstance(turn, Mapping)
                or not isinstance(turn.get('thought'), str)
                or not isinstance(turn.get('action'), str) or not turn['action'].strip()):
            raise ValueError(f'turns[{index}] must contain text thought and a nonempty action')


def _view(label, text, previous, index, *, scope=None):
    if previous is None:
        return label + ' (full):\n' + text
    previous_index, previous_text = previous
    if text == previous_text:
        return ''
    lines = unified_diff(
        previous_text.splitlines(keepends=True), text.splitlines(keepends=True),
        fromfile=f'decision {previous_index}', tofile=f'decision {index}', n=0,
    )
    parts = []
    for line in lines:
        parts.append(line)
        if not line.endswith(('\n', '\r')):
            parts.append('\n\\ No newline at end of file\n')
    delta = ''.join(parts)
    if len(delta) >= len(text):
        return label + ' (full):\n' + text
    heading = label + f' (changes since decision {previous_index}; unified diff):\n'
    return heading + (f'Scope: {scope}\n' if scope is not None else '') + delta


def render_public_history(observations, snapshots, turns) -> str:
    """Keep every action result and every changed public view, in time order.

    A look's literal first line identifies its display scope. Each scope's first
    view is verbatim; later views use zero-context unified diffs against its last
    view, or verbatim text when shorter. Inventory uses its preceding view;
    unchanged views are omitted.
    Diff prefixes and line ranges preserve repeated lines and whitespace; the
    standard no-newline marker identifies original lines lacking a line ending.
    Earlier entries remain present even after a full-view fallback. No task
    facts are inferred, inputs are not changed, and unknown snapshot fields are
    rejected rather than accidentally exposing simulator internals.
    """
    _validate(observations, snapshots, turns)
    history = ['Initial observation:\n' + observations[0]]
    looks, inventory, goal = {}, None, None
    for index, snapshot in enumerate(snapshots):
        if index:
            turn = turns[index - 1]
            history.append(
                f"Decision {index}\nThought: {turn['thought']}\nAction: {turn['action']}\n"
                f"Environment observation: {observations[index]}\n"
                f"Native score: {snapshot['score']}/100; moves: {snapshot['native_moves']}"
            )
        else:
            history.append(f"Native score: {snapshot['score']}/100; moves: {snapshot['native_moves']}")
        if snapshot['goal'] != goal:
            history.append('Task goal:\n' + snapshot['goal'])
            goal = snapshot['goal']
        scope = snapshot['look'].splitlines()[0]
        look = _view('Free look', snapshot['look'], looks.get(scope), index, scope=scope)
        inv = _view('Free inventory', snapshot['inventory'], inventory, index)
        history.extend(view for view in (look, inv) if view)
        looks[scope] = (index, snapshot['look'])
        inventory = (index, snapshot['inventory'])
    return '\n\n'.join(history)
