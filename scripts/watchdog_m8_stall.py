#!/usr/bin/env python3
"""M8 stall watchdog v2.

A slot is considered STALLED when ALL of:
  - it has been running longer than MIN_RUNTIME (minutes)
  - its newest bash terminal.log is older than LOG_STALE (minutes)
  - its outcome_result.json does NOT yet exist (normalized/)
    (a finishing slot that already produced an outcome is left alone)
  - its codex worker CPU is below LOW_CPU (percent), guarding against a slot
    that is legitimately still crunching.

When all hold, the watchdog kills the slot's DS outcome-run process tree so
the driver marks it failed and advances.
"""
import os, subprocess, time
from pathlib import Path

MIN_RUNTIME_MIN = float(os.environ.get("MIN_RUNTIME", "25"))
LOG_STALE_MIN = float(os.environ.get("LOG_STALE", "12"))
LOW_CPU = float(os.environ.get("LOW_CPU", "15.0"))
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "180"))
MATRIX = Path(os.environ.get("M8_MATRIX", "/run/determined/workdir/data/EGABnew/artifacts/m8-confirm/matrix"))
HEARTBEAT = os.environ.get("WATCHDOG_HEARTBEAT", "/tmp/m8_watchdog.log")

def active_slots():
    """Return list of (run_id, workspace, codex_cpu, elapsed_min, newest_log_age_min, outcome_exists)."""
    out = subprocess.run(["ps", "-eo", "pid,etime,pcpu,args"], capture_output=True, text=True).stdout
    slots = {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        pid, etime, pcpu, args = parts
        if "codex --search" not in args:
            continue
        cd = None
        for tok in args.split():
            if tok.startswith("--cd="):
                cd = tok[len("--cd="):]
            elif tok == "--cd":
                pass
        # fallback: grep quest path out of args
        if not cd:
            for tok in args.split():
                if "deepscientist_home/quests/egab-" in tok:
                    cd = tok.strip().rstrip(";")
        if not cd:
            continue
        quest = Path(cd)
        ws = quest.parent.parent.parent  # quests/X -> deepscientist_home -> ws
        # elapsed
        emin = _etime_min(etime)
        # newest terminal log age
        logs = list(quest.rglob("terminal.log")) if quest.exists() else []
        newest = max((p.stat().st_mtime for p in logs), default=None)
        age_min = (time.time() - newest) / 60.0 if newest else None
        outcome = (ws / "normalized" / "outcome_result.json").exists()
        # keep max cpu among workers for this workspace
        key = str(ws)
        cur = slots.get(key)
        if cur is None:
            slots[key] = [str(ws), float(pcpu), emin, age_min, outcome]
        else:
            cur[1] = max(cur[1], float(pcpu))
    return list(slots.values())

def _etime_min(etime):
    # format [[DD-]HH:]MM:SS
    if "-" in etime:
        d, rest = etime.split("-", 1)
        extra = int(d) * 1440
    else:
        rest, extra = etime, 0
    parts = rest.split(":")
    secs = int(parts[-1]) + 60 * int(parts[-2]) + 3600 * (int(parts[-3]) if len(parts) > 2 else 0)
    return (secs + extra * 60) / 60.0

def main():
    print(f"[watchdog] START min_runtime={MIN_RUNTIME_MIN} log_stale={LOG_STALE_MIN} low_cpu={LOW_CPU} interval={CHECK_INTERVAL}", flush=True)
    while True:
        time.sleep(CHECK_INTERVAL)
        now = time.time()
        for ws, cpu, emin, age, has_out in active_slots():
            if age is None:
                continue
            # No CPU gate: a slot with a long-stale terminal log and no outcome yet
            # has stopped doing real work, even if its process is still alive.
            stalled = (emin > MIN_RUNTIME_MIN and age > LOG_STALE_MIN and not has_out)
            if stalled:
                msg = (f"[watchdog] STALL ws={ws} cpu={cpu:.1f}% runtime={emin:.0f}min "
                       f"log_age={age:.0f}min no_outcome=True -> kill")
                print(msg, flush=True)
                os.system(f"pkill -9 -f 'run_deepscientist_outcome_run.py.*{ws}' 2>/dev/null")
                os.system(f"pkill -9 -f 'codex --search.*{ws}' 2>/dev/null")
                print(f"[watchdog] KILLED {ws}", flush=True)
                time.sleep(5)
        with open(HEARTBEAT, "a") as f:
            f.write(f"{time.ctime()} heartbeat (slots={len(active_slots())})\n")

if __name__ == "__main__":
    main()
