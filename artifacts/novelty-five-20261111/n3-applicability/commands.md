# Commands and evidence boundaries

Run from this directory. Standard library Python is sufficient for replay and analysis:

```bash
/usr/bin/python3 -I probe.py
/usr/bin/python3 -I ../shared/run_lane.py n3-applicability /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n3-applicability/native_probe.py
/usr/bin/python3 -I analyze.py
/usr/bin/python3 -I -m py_compile probe.py native_probe.py analyze.py
```

`probe.py` deterministically rebuilds 291 observation cases and the frozen 24 model requests. Selection: one first-reveal positive and one first-reveal negative per family; lowest SHA256(case id) in each cell. Native selection was frozen before container execution in `native-selection.json`.

The root agent ran `requests.json` with the centrally scheduled frozen local 7B worker. Exact request/runner/model hashes, raw responses, prompt tokens and generated tokens are preserved in `raw-model.json`; central log is `model-run.log`, model weight verification in `../shared/model-verification.json`. No paid model calls and no GPU launch by this child.

Follow-up correction: the raw completion batch did not use the Instruct model's native chat template. `requests-chat.json` preserves all 24 original IDs, question strings, cases, labels, token limits and stops, replacing only each `prompt` with `messages:[{role:'user',content:original_prompt}]`. SHA256 `a38ecfda470c97e43f05f66f980c39d169cbeb1b6ffe426d35ed853164a15e85` was sent to root before execution. Root ran this separate frozen batch and preserved `raw-model-chat.json` and `model-chat-run.log`. `analyze.py` verifies exact question/budget identity, both request hashes and the model/revision identity before recomputing both summaries. This fixes one concrete baseline issue; no other prompt or case tuning was performed.

Initial CPU attempt failed before any environment action because a reset string comparison retained the TextWorld welcome banner and paragraph breaks; a second diagnostic reset captured the discrepancy. The final implementation applies exactly the published benchmark projection `"\n".join(initial.split("\n\n")[1:])`, verifies the game identity, then replays the original public prefix. All four final prefixes matched verbatim. Two preliminary reset-only failures are excluded from the four completed diagnostic trials; they used no model calls and no information actions.

The native probe uses the existing pinned Docker image via the shared runner. Environment files and repository are read-only. It reads only the public observation and admissible-command surface; it does not use rewards, won flags, internal game states or task solutions to decide applicability.

Re-running the native probe would be a fresh exploratory trial, not a byte-for-byte re-creation of a model run. Re-running `analyze.py` only recomputes recorded evidence.
