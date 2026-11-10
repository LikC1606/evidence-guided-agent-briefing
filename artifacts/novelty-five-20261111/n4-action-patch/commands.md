# N4 commands and execution order

All investigation files are isolated in this directory; main repository and prior records were read-only. Use `/usr/bin/python3 -I`; the user's default `python3` is an unrelated wrapper.

1. Read applicable deep-research and stop-that-shit skills. Read four direct author papers through `research.py read`; complete extracted text and citation metadata are cached in `literature/.deep-research/`.
2. Freeze real receipt-derived cases:

```sh
/usr/bin/python3 -I probe.py prepare
```

3. Reconstruct twelve real states and execute the archived proposed actions:

```sh
/usr/bin/python3 -I ../shared/run_lane.py n4-action-patch "$PWD/native_probe.py" baseline
```

Actual log: `raw/native-baseline.log`; raw outcomes: `raw/native-baseline.json`.

4. Freeze model inputs using only initial task, already public history, original proposal and native admissible actions:

```sh
/usr/bin/python3 -I probe.py requests
```

Frozen `requests.json` SHA256: `830119a474aab4917614f4691a0170c856961d9bd296e6042b24a3427b5e8694`.

5. Root alone ran the shared offline fixed-model batch (24 calls, native chat template, greedy, max128 output tokens each):

```sh
/usr/bin/python3 -I ../shared/run_lane.py --gpu n4-action-patch "$PWD/../shared/model_batch.py" --requests "$PWD/requests.json" --out "$PWD/raw-model.json"
```

Model log: `model-run.log`; complete prompts and raw responses: `raw-model.json`.

6. Evaluate frozen outputs with native one-step execution and explicit outcome reuse:

```sh
/usr/bin/python3 -I ../shared/run_lane.py n4-action-patch "$PWD/native_probe.py" comparison
/usr/bin/python3 -I probe.py analyze
```

Raw outcomes: `raw/native-comparison.json`. Exact same checkpoint/action reuses the already executed native outcome; 60 comparison rows are not 60 fresh trials. No subsequent model calls, prompt tuning, new cases or full task rollouts were added. The unwrapped evidence-prompt output was exposed as an additional descriptive analysis, to show errors hidden by the gate.
