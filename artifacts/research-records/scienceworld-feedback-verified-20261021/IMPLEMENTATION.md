# Implementation note: `verified` arm (v3)

Created 2026-10-21. Directory: `scienceworld-feedback-verified-20261021/`
(copy of `scienceworld-headroom-repl-20261020` with one new arm; bank and
examples are byte-identical to the repl/confirm batches).

## What changed

1. `experiment.json`
   - new arm `verified` in `arm_definitions`, `memory_formats` (`"compact"`),
     and in every target's `arms` list;
   - `verification: {"at_step": 2}`;
   - four confirm targets (s003, s004, s008, s009) appended for the pilot;
   - `code_pins` / `input_pins` recomputed for this directory.
2. `host.py`
   - `--arm` accepts `verified`;
   - `verified_runtime_class(Base)` wraps the runtime: once `runtime.revoked`
     is true, `_render_prompt` returns the prompt unchanged (advice disappears
     from every later call);
   - after the step-2 action, one judge call (`verify_experience`) asks whether
     the environment contradicts the delivered experience; the verdict is
     written to `episode.json` as `verification`:
     `{at_step, mismatch, reason, revoked?}`;
   - a `true` verdict sets `runtime.revoked = True` and emits the
     `experience_verified` progress event.

The advice is re-selected by the base runtime on every call (the host's old
`retained_brief` wrapper is dead code: `Runtime` used the adapter class
directly), so revocation works by skipping `_render_prompt`, not by clearing a
cached string.

## Verified in a smoke episode

`h000-weak-verified-r0` (h000 = repl target): judge fired at step 2, returned
`mismatch: false` with a parsed reason, episode finished at the 6-step smoke
limit with `calls = 7` (6 main + 1 judge), `verification` recorded in
`episode.json`. Unit checks: judge JSON true/false paths, and
`_render_prompt` returns the bare prompt once `revoked = True`.

## Pilot launcher

`run_all.py`'s CLI filter compares string args with int repeats, so it silently
filters everything out; `run_pilot.py` launches the eight jobs directly.
Pilot protocol: `PILOT-PROTOCOL.md`.

## Cost

One extra model call per verified episode (the judge). The judge sees only the
brief and the first two action/observation pairs, so its prompt is short
(< ~2k tokens).

## Known limits

- Judge runs once at step 2; later contradictions are not detected.
- Revocation only removes the advice; it does not retract actions already taken.
- `verification.mismatch = null` means the judge call failed or the reply did
  not parse; the pilot protocol treats null as a mechanism failure.
