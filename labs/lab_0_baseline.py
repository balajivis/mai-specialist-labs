# -*- coding: utf-8 -*-
"""Pre-work · BRING YOUR SYSTEM AND ITS NUMBERS

Modern AI Pro · Level 4 · AI Specialist · before the first session

Level 4 hardens the system you already have. Everything you do in the labs is a
delta, and a delta needs a starting point. This script takes it.

Four numbers, on the frozen golden set:

    cost per run        in cents. Within 2x is fine; "don't know" is not
    p50 latency         the median run
    p95 latency         the bad day: what users complain about
    golden-set score    the share of runs that passed

And a fifth thing the script cannot take for you: a screenshot of what the user
sees when the network drops in the middle of a run.

    python labs/lab_0_baseline.py --freeze      freeze the golden set (do this once, first)
    python labs/lab_0_baseline.py               run the suite, write the four numbers
    python labs/lab_0_baseline.py --show        print the numbers again, no model calls
    python labs/lab_0_baseline.py --selftest    check the kit offline: no key, no network

It writes results/baseline.json and baseline.txt. Commit both. A baseline taken
after you start improving things is not a baseline.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _kit as kit          # noqa: E402
import _suite as suite      # noqa: E402

SHOT_STEM = "before-network-drop"


def screenshot() -> Path | None:
    folder = suite.ROOT / "screenshots"
    hits = sorted(folder.glob(SHOT_STEM + ".*")) if folder.exists() else []
    return hits[0] if hits else None


def baseline_text(results: list[dict], frozen: dict, agent_name: str) -> str:
    s = suite.summary(results)
    shot = screenshot()
    rates = "your rates" if s["rates"] == "yours" else "PLACEHOLDER rates, set RATE_* in .env"
    lines = [
        f"L4 BASELINE · {agent_name} · taken {date.today().isoformat()}",
        f"suite            {s['cases']} cases, frozen {frozen['frozen']}, id {frozen['suite']}",
        f"runs             {s['runs']}  ({s['cases']} cases x {s['runs'] // max(1, s['cases'])})",
        "",
        f"cost per run     {suite.cents(s['cost']).strip()}   ({rates})",
        f"p50 latency      {s['p50']:.0f} ms",
        f"p95 latency      {s['p95']:.0f} ms",
        f"golden score     {s['score']:.0%}   ({s['passed']}/{s['runs']} runs passed)",
        "",
        f"model calls per run       {s['calls']:.1f}",
        f"cached input tokens       {s['cached_share']:.0%} of {s['tokens_in']:,}",
        f"judge cost, whole suite   ${s['judge_cost']:.4f}   (not part of cost per run)",
        "",
        "failure screenshot        "
        + (f"screenshots/{shot.name}" if shot else
           f"MISSING. Save it as screenshots/{SHOT_STEM}.png (see README, Pre-work)"),
    ]
    if s["runs"] < suite.MIN_RUNS_FOR_LATENCY:
        lines.append(f"\nNOTE: p50 and p95 want at least {suite.MIN_RUNS_FOR_LATENCY} runs; "
                     f"this file has {s['runs']}. Raise --runs.")
    if s["partial"]:
        lines.append("\nNOTE: taken with --only, so this is PART of the suite. Not a baseline.")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    suite.common_flags(ap)
    ap.add_argument("--freeze", action="store_true", help="freeze the golden set and stop")
    ap.add_argument("--refreeze", metavar="WHY",
                    help="accept a golden set you changed on purpose, with the reason")
    ap.add_argument("--show", action="store_true", help="print the numbers from results/baseline.json")
    a = ap.parse_args()
    offline = (a.freeze or a.refreeze or a.show) and not a.selftest   # no model call needed
    cli = suite.setup(a, need_client=not offline)

    if a.freeze or a.refreeze or a.selftest:
        rec = suite.freeze(refreeze=bool(a.refreeze), why=a.refreeze or "")
        print(f"frozen: {rec['cases']} cases on {rec['frozen']}, suite id {rec['suite']}. "
              f"From here the cases and the rubric do not change.")
        if not a.selftest:
            print(f"Commit {suite.state_dir().name}/frozen.json. Then:  python labs/lab_0_baseline.py")
            return 0

    frozen = suite.require_frozen()
    agent_name = getattr(suite.agent(), "NAME", "my_agent.py")

    if a.show:
        results = suite.load_results("baseline")
    else:
        cases = suite.load_cases(only=a.only)
        if len(cases) * a.runs < suite.MIN_RUNS_FOR_LATENCY and not a.only:
            a.runs = -(-suite.MIN_RUNS_FOR_LATENCY // len(cases))
            print(f"(raised --runs to {a.runs}: the latency numbers want "
                  f"{suite.MIN_RUNS_FOR_LATENCY} runs)")
        kit.banner("Modern AI Pro · Level 4 · Pre-work", "The baseline: four numbers and a screenshot")
        results = suite.run_suite(cli, cases, a.runs, "baseline", frozen["suite"],
                                  partial=bool(a.only))
        kit.meter.show()

    text = baseline_text(results, frozen, agent_name)
    out = suite.out_dir() / "baseline.txt"
    if a.show and out.exists():
        # Keep the file as it was taken. Only the screenshot line may change.
        fresh = next(ln for ln in text.splitlines() if ln.startswith("failure screenshot"))
        kept = [fresh if ln.startswith("failure screenshot") else ln
                for ln in out.read_text(encoding="utf-8").splitlines()]
        text = "\n".join(kept) + "\n"
    out.write_text(text, encoding="utf-8")
    print("\n" + text)
    if a.show:
        print(f"{out.name} is up to date. Only the screenshot line can change after the run.")
    else:
        print(f"wrote {out.name}. Commit it with results/baseline.json before you change anything.")
    if not screenshot():
        print("\nThe fifth thing, by hand: start the agent's own page (for the bundled agent:\n"
              "  python reference/web.py), ask it something, and turn your network off while it\n"
              f"is answering. Screenshot what the user sees. Save it as screenshots/{SHOT_STEM}.png\n"
              "and run this script with --show to record it.")

    if a.selftest:
        s = suite.summary(results)
        print("\nselftest checks")
        suite.check("the suite ran: 28 cases x 3 runs", s["runs"] == 84)
        suite.check("every canned run passed", s["passed"] == s["runs"])
        suite.check("cost per run is a positive number", (s["cost"] or 0) > 0)
        suite.check("p50 <= p95, both measured", 0 < s["p50"] <= s["p95"])
        suite.check("latency was taken over at least twenty runs",
                    s["runs"] >= suite.MIN_RUNS_FOR_LATENCY)
        suite.check("the judge was paid for separately", s["judge_cost"] > 0)
        suite.check("baseline.txt was written with all four numbers",
                    all(w in out.read_text() for w in
                        ("cost per run", "p50 latency", "p95 latency", "golden score")))
        suite.check("the missing screenshot is called out", "MISSING" in out.read_text()
                    or screenshot() is not None)
        suite.finish_selftest("lab_0_baseline")
    return 0


if __name__ == "__main__":
    suite.run_main(main)
