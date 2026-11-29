# -*- coding: utf-8 -*-
"""Check the lever patches: does each one still apply, and does it move a number?

For whoever maintains this kit. Run it after you change anything in reference/.

    python scripts/check_levers.py

It never touches your working copy. It copies the kit to a temp folder, and for
each patch in levers/ it applies the patch to a clean copy and runs the frozen
suite OFFLINE, against the canned responses (no key, no network). Then it
prints the teardown table.

What the offline numbers mean: token counts are estimated from text length and
caching is simulated. They show that each lever lands where it should and moves
the column it should. They are not a prediction of what you will measure.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = shutil.ignore_patterns("__pycache__", ".git", ".venv", "venv", "state", ".cache",
                              "results", "traces.jsonl", ".env")
RUNS = [  # label, patches to apply, extra flags
    ("baseline", [], []),
    ("lever1_prefix", ["1-stable-prefix.patch"], []),
    ("lever2_compact", ["2-compact-results.patch"], []),
    ("lever3_budget", ["3-step-budget.patch"], []),
    ("lever3b_plan", [], ["--env", "AMI_PLANNER=plan"]),
    ("lever4_routing", ["4-tier-routing.patch"], []),
    ("all_four", ["1-stable-prefix.patch", "2-compact-results.patch", "3-step-budget.patch",
                  "4-tier-routing.patch"], []),
    ("combined", ["1-stable-prefix.patch", "2-compact-results.patch"], []),
]


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="mai-l4-levers-"))
    out = work / "out"
    env = {**os.environ, "MAI_SELFTEST_DIR": str(out), "PYTHONDONTWRITEBYTECODE": "1"}
    for label, patches, flags in RUNS:
        copy = work / label
        shutil.copytree(ROOT, copy, ignore=SKIP)
        for name in patches:
            done = subprocess.run(["git", "apply", str(ROOT / "levers" / name)], cwd=copy,
                                  capture_output=True, text=True)
            if done.returncode:
                print(f"FAIL  {name} does not apply to reference/ any more:\n{done.stderr}")
                return 1
        done = subprocess.run([sys.executable, "labs/lab_1_teardown.py", "run", label,
                               "--selftest", *flags], cwd=copy, env=env,
                              capture_output=True, text=True)
        if done.returncode:
            print(f"FAIL  the suite did not run with {label}:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")
            return 1
        print(f"ok    {label:<16} {', '.join(patches) or '(no patch)'} {' '.join(flags)}")

    table = subprocess.run([sys.executable, "labs/lab_1_teardown.py", "table", "--selftest"],
                           cwd=ROOT, env=env, capture_output=True, text=True)
    print("\n" + table.stdout)

    sys.path.insert(0, str(ROOT / "labs"))
    os.environ["MAI_RESULTS_DIR"] = str(out / "results")
    import _suite as suite                                     # noqa: PLC0415
    s = {label: suite.summary(json.loads((out / "results" / f"{label}.json").read_text()))
         for label, _, _ in RUNS}
    b = s["baseline"]
    tiers = set()
    for r in json.loads((out / "results" / "lever4_routing.json").read_text()):
        for o in r["outcomes"]:
            tiers |= set(o["tiers"])
    checks = [
        ("lever 1 raises the share of cached input", s["lever1_prefix"]["cached_share"] > b["cached_share"]),
        ("lever 1 leaves calls and score alone",
         s["lever1_prefix"]["calls"] == b["calls"] and s["lever1_prefix"]["score"] == b["score"]),
        ("lever 2 sends fewer input tokens", s["lever2_compact"]["tokens_in"] < b["tokens_in"]),
        ("lever 2 cuts cost with calls unchanged",
         s["lever2_compact"]["cost"] < b["cost"] and s["lever2_compact"]["calls"] == b["calls"]),
        ("lever 3 breaks the case that needs the steps", s["lever3_budget"]["score"] < b["score"]),
        ("lever 3b makes fewer calls per run", s["lever3b_plan"]["calls"] < b["calls"]),
        ("lever 4 sends calls to more than one tier", {"medium", "large"} <= tiers),
        ("all four patches apply together and the suite still runs", s["all_four"]["runs"] == b["runs"]),
        ("levers 1 and 2 together cost less than baseline at the same score",
         s["combined"]["cost"] < b["cost"] and s["combined"]["score"] == b["score"]),
    ]
    for name, ok in checks:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    shutil.rmtree(work, ignore_errors=True)
    bad = [n for n, ok in checks if not ok]
    print(f"\n{'LEVER CHECK FAILED' if bad else 'LEVER CHECK PASSED'} · {len(checks) - len(bad)} of "
          f"{len(checks)} · offline, canned responses, simulated tokens")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
