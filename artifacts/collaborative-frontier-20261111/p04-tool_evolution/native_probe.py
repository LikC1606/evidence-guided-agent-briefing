"""Three development-state qualification; no model and no full-episode treatment estimate."""
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path


def native_form(command):
    # Explicit alias from the benchmark's public action grammar, no fuzzy target change.
    m = re.fullmatch(r'put (.+?) (?:in/on|in|on) (.+)', command.strip())
    return f'move {m[1]} to {m[2]}' if m else command.strip()


def run(builder, pilot_dir, case, action):
    builder.game_files = [str(pilot_dir / 'data' / case['task']['gamefile'])]
    env = builder.init_env(batch_size=1)
    try:
        obs, info = env.reset()
        initial = '\n'.join(obs[0].split('\n\n')[1:])
        prefix_matches = []
        for step in case['prefix']:
            obs, reward, done, info = env.step([step['action']])
            prefix_matches.append(obs[0] == step['observation'])
        admissible = info.get('admissible_commands', [[]])[0]
        row = {'initial_matches_archive': initial == case['initial_observation'],
               'prefix_matches': prefix_matches, 'prefix_all_match': all(prefix_matches),
               'public_admissible_commands': admissible,
               'action': action, 'executed': action is not None,
               'action_admissible': action in admissible if action else None,
               'before_observation': obs[0]}
        if action is not None:
            obs, rewards, dones, info = env.step([action])
            row.update(observation=obs[0], reward=float(rewards[0]), done=bool(dones[0]),
                       won=bool(info.get('won', [False])[0]))
        else:
            row.update(observation=obs[0], reward=None, done=None, won=None,
                       blocked_reason='host action differs from explicit proposal alias; retain state, return error to actor')
        return row
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--pilot', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    fixture = json.loads(args.fixture.read_text())
    spec = importlib.util.spec_from_file_location('egab_p04_pilot', args.pilot / 'run_pilot.py')
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    builder, _ = pilot.environment_builder(json.loads(args.plan.read_text()))
    rows = []
    native_resets = 0
    native_actions = 0
    for case in fixture['cases']:
        e = case['event']
        direct = native_form(e['proposal'])
        host = e['executed']
        actions = {'direct_explicit_alias': direct, 'frozen_host': host,
                   'conservative_identity': host if direct == host else None}
        outcomes = {}
        cache = {}
        for arm, action in actions.items():
            if action not in cache:
                cache[action] = run(builder, args.pilot, case, action)
                native_resets += 1
                native_actions += len(case['prefix']) + int(action is not None)
                reused = False
            else:
                reused = True
            outcomes[arm] = dict(cache[action], reused_identical_action_sequence=reused)
        rows.append({'kind': case['kind'], 'task_id': case['task']['id'],
                     'raw_proposal': e['proposal'], 'host_action': host, 'arms': outcomes})
    output = {'scope': 'Three selected historical development states; prefix and next-observation qualification only. No model, no actor continuation, no full task or ranking estimate.',
              'fixture_sha256': hashlib.sha256(args.fixture.read_bytes()).hexdigest(),
              'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'native_resets': native_resets, 'native_actions': native_actions,
              'model_calls': 0, 'cases': rows}
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'native_resets': native_resets, 'native_actions': native_actions,
                      'prefix_match_all': all(v['prefix_all_match'] for r in rows for v in r['arms'].values())}))

if __name__ == '__main__':
    main()
