# -*- coding: utf-8 -*-
"""Every offline check in the kit, in one go. No key, no network.

    python scripts/selftest.py

Runs each lab's --selftest, then the lever check. Exit code 0 means all passed.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEPS = [
    ["labs/lab_0_baseline.py", "--selftest"],
    ["labs/lab_1_teardown.py", "--selftest"],
    ["labs/lab_2_drift.py", "--selftest"],
    ["labs/lab_3_readout.py", "--selftest"],
    ["scripts/check_levers.py"],
]

failed = []
for step in STEPS:
    done = subprocess.run([sys.executable, *step], cwd=ROOT, capture_output=True, text=True)
    last = (done.stdout.strip().splitlines() or ["(no output)"])[-1]
    print(f"{'ok  ' if done.returncode == 0 else 'FAIL'}  {' '.join(step):<36} {last}")
    if done.returncode:
        failed.append(step[0])
        print(done.stdout[-2000:], done.stderr[-2000:])
print("\nALL PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
sys.exit(1 if failed else 0)
