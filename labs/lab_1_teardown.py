# -*- coding: utf-8 -*-
"""Lab 1 · THE COST & LATENCY TEARDOWN

Modern AI Pro · Level 4 · AI Specialist

One lever. One run of the same frozen suite. One row.

You pull the levers on your system one at a time. After each one you run the
exact same golden set and write down what moved. The target is S1: the same
golden-set score at 40% of baseline cost or less, with p50 and p95 before and
after. An honest table that falls short beats a pretty one that changed the suite.

    python labs/lab_1_teardown.py run baseline            the row everything is measured against
    python labs/lab_1_teardown.py run lever1_prefix       after ONE change: run, and name the run
    python labs/lab_1_teardown.py run lever3b_plan --env AMI_PLANNER=plan
    python labs/lab_1_teardown.py table                   every row so far, and the S1 line
    python labs/lab_1_teardown.py curve                   quality per dollar across the tiers
    python labs/lab_1_teardown.py curve --demo            the same, on SIMULATED numbers, to practise on
    python labs/lab_1_teardown.py cache                   what an answer cache could save, at most
    python labs/lab_1_teardown.py --selftest              check the lab offline: no key, no network

Add --selftest to any single command to try just that command offline.

The rules of the lab: never two levers in one run, never edit the suite, three
runs always, and every lever is a commit you can revert.

The levers for the bundled agent are in levers/ as patch files. docs/LEVERS.md
says what each one changes and what it can break.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _kit as kit          # noqa: E402
import _suite as suite      # noqa: E402

S1_TARGET = 0.40            # combined cost per run, as a share of baseline

# The row names the lesson's table uses. Any other label is shown as you typed it.
DISPLAY = {
    "baseline": "baseline",
    "lever1_prefix": "1 stable prefix",
    "lever2_compact": "2 compact results",
    "lever3_budget": "3 step budget",
    "lever3b_plan": "3b plan-and-execute",
    "lever4_routing": "4 tier routing",
    "combined": "all kept, together",
}
HEADER = ("| lever               | cost/run | calls | p50 ms | p95 ms | score | kept? |\n"
          "|---------------------|----------|-------|--------|--------|-------|-------|")


def row(label: str, s: dict, kept: str = "     ") -> str:
    """One row of the teardown table, in the lesson's own columns."""
    name = DISPLAY.get(label, label)
    return (f"| {name:<19} | {suite.cents(s['cost'])}  | {s['calls']:5.1f} "
            f"| {s['p50']:6.0f} | {s['p95']:6.0f} | {s['score']:5.0%} | {kept} |")


def versus(base: dict, s: dict) -> str:
    """What moved against the baseline, in one line."""
    if not base["cost"] or s["cost"] is None:
        return "no cost to compare"
    bits = [f"cost {s['cost'] / base['cost']:.0%} of baseline",
            f"calls {s['calls'] - base['calls']:+.1f}",
            f"p50 {s['p50'] - base['p50']:+.0f} ms", f"p95 {s['p95'] - base['p95']:+.0f} ms",
            f"score {100 * (s['score'] - base['score']):+.0f} points",
            f"cached input {s['cached_share']:.0%} (baseline {base['cached_share']:.0%})"]
    return " · ".join(bits)


def comparable(base: dict, s: dict) -> str | None:
    """Why two rows cannot be compared, or None if they can."""
    if s["suite"] != base["suite"]:
        return "DIFFERENT SUITE: the golden set changed between these runs"
    if s["partial"] or base["partial"]:
        return "PARTIAL: taken with --only, so it is not the whole suite"
    return None


def s1_line(base: dict, final: dict) -> tuple[bool, str]:
    """The S1 sentence: hit or miss, with both numbers."""
    why = comparable(base, final)
    if why:
        return False, f"S1 cannot be judged. {why}."
    if not base["cost"] or final["cost"] is None:
        return False, "S1 cannot be judged: no cost was measured."
    ratio = final["cost"] / base["cost"]
    held = final["score"] >= base["score"]
    hit = held and ratio <= S1_TARGET
    name = DISPLAY.get(final["label"], final["label"])
    return hit, (f"S1 {'HIT' if hit else 'MISS'}: \"{name}\" costs {ratio:.0%} of baseline "
                 f"(target {S1_TARGET:.0%} or less) at a score of {final['score']:.0%} "
                 f"against a baseline of {base['score']:.0%}"
                 + ("." if held else ". The score dropped, so the cut does not count."))


# ── run ──────────────────────────────────────────────────────────────────────

def cmd_run(cli, a, label: str) -> list[dict]:
    frozen = suite.require_frozen()
    cases = suite.load_cases(only=a.only)
    if not cases:
        sys.exit(f"no case id contains {a.only!r}")
    path = suite.result_path(label)
    if path.exists() and not kit.selftest_on():
        print(f"(replacing results/{label}.json. The old one is in git if you committed it.)")
    results = suite.run_suite(cli, cases, a.runs, label, frozen["suite"], partial=bool(a.only))
    s = suite.summary(results)
    print("\n" + HEADER + "\n" + row(label, s))
    if label != "baseline" and suite.result_path("baseline").exists():
        base = suite.summary(suite.load_results("baseline"))
        print(comparable(base, s) or versus(base, s))
    if a.runs < 3:
        print("(fewer than three runs: one run tells you about luck, three about the change)")
    return results


# ── table ────────────────────────────────────────────────────────────────────

def lever_labels() -> list[str]:
    """Every results file that is a teardown row, baseline first, combined last."""
    skip = ("tier_", "golden_", "fb_", "canary", "monitor", "judge_", "calibrate", "curve")
    found = []
    for p in sorted(suite.results_dir().glob("*.json")):
        if p.stem.startswith(skip):
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, list) and data and "outcomes" in data[0]:
            found.append(p.stem)
    order = list(DISPLAY)
    return sorted(found, key=lambda x: (x == "combined", order.index(x) if x in order else 50, x))


def cmd_table(final: str | None = None) -> str:
    labels = lever_labels()
    if "baseline" not in labels:
        sys.exit("no results/baseline.json yet. Start with:  python labs/lab_1_teardown.py run baseline")
    base = suite.summary(suite.load_results("baseline"))
    lines, notes = [HEADER], []
    for label in labels:
        s = suite.summary(suite.load_results(label))
        lines.append(row(label, s, "  -  " if label == "baseline" else "     "))
        why = comparable(base, s)
        if why:
            notes.append(f"{DISPLAY.get(label, label)}: {why}")
        elif label != "baseline":
            notes.append(f"{DISPLAY.get(label, label)}: {versus(base, s)}")
    final = final or ("combined" if "combined" in labels else None)
    lines.append("")
    lines.append(f"S1 target: score = baseline score, cost/run <= {S1_TARGET:.2f} x baseline")
    if final:
        lines.append(s1_line(base, suite.summary(suite.load_results(final)))[1])
    else:
        lines.append("S1 not judged yet: apply the levers you kept together and run them as "
                     "\"combined\".")
    if base["rates"] == "placeholder":
        lines.append("Costs use the kit's PLACEHOLDER rates. The ratio to baseline is what S1 reads.")
    text = "\n".join(lines) + "\n\n" + "\n".join(f"- {n}" for n in notes) + "\n"
    (suite.results_dir() / "teardown_table.md").write_text(text, encoding="utf-8")
    print(text)
    print("Paste the table into TEARDOWN.md (template: artefacts/TEARDOWN.md) and fill in "
          "the kept? column yourself. Report every row, including the levers you reverted.")
    return text


# ── the quality-per-dollar curve ─────────────────────────────────────────────

def demo_tiers() -> dict:
    """SIMULATED results for three tiers and a routed mix. Not measured on any
    model. They have the shape the lesson describes, so you can practise finding
    the knee: the small tier matches the large one on lookups and falls apart
    on judgement. Passes out of three runs, by kind of case."""
    passes = {            # tag of the case   small medium large
        "orders": (3, 3, 3), "memory": (3, 3, 3), "behaviour": (3, 3, 3),
        "guardrail": (2, 3, 3), "policy": (2, 3, 3),
        "regulations": (1, 2, 3), "rules": (1, 2, 3), "tone": (1, 3, 3),
    }
    route = {"orders": "small", "memory": "small", "behaviour": "small",
             "policy": "medium", "regulations": "medium", "tone": "medium",
             "guardrail": "large", "rules": "large"}
    cases = suite.load_cases()
    out = {}
    for label in ("tier_small", "tier_medium", "tier_large", "routed"):
        rows = []
        for c in cases:
            kind = c["tags"][0]
            tier = route[kind] if label == "routed" else label.split("_")[1]
            ok = passes[kind][kit.TIERS.index(tier)]
            cost = kit.price(6000, 250, 0, tier)
            rows.append({"case": c["id"], "tags": c["tags"], "label": label, "suite": "simulated",
                         "partial": False, "rates": "placeholder", "tier_models": True,
                         "passed": ok, "runs": 3,
                         "outcomes": [{"pass": i < ok, "score": 1.0 if i < ok else 0.5,
                                       "cost": cost, "ms": 1000, "llm_calls": 3}
                                      for i in range(3)]})
        out[label] = rows
    return out


def knee(points: list[tuple[str, float, float]]) -> str:
    """Where the curve bends. points are (name, cost, score), cheapest first."""
    if len({round(s, 4) for _, _, s in points}) == 1:
        return "The curve is flat: every tier scored the same."
    slopes = []
    for (n0, c0, s0), (n1, c1, s1) in zip(points, points[1:]):
        gain = 100 * (s1 - s0)
        extra = 100 * (c1 - c0)
        slopes.append((n0, n1, gain, extra, gain / extra if extra > 0 else 0.0))
    lines = [f"  {n0} -> {n1}: {gain:+.0f} score points for {extra:+.3f}c a run "
             f"({per:.1f} points per extra cent)" for n0, n1, gain, extra, per in slopes]
    best = max(range(len(slopes)), key=lambda i: slopes[i][4])
    if slopes[best][2] <= 0:
        lines.append("No step up bought any score. The knee is the cheapest tier.")
    elif best == len(slopes) - 1 and len(slopes) > 1:
        lines.append(f"The last step up still pays the most. There is no knee below {points[-1][0]}.")
    else:
        lines.append(f"The knee is at {slopes[best][1]}: the step up to it buys the most score "
                     f"per cent, and the next step buys less.")
    return "\n".join(lines)


def plot(points: list[tuple[str, float, float]], width: int = 56, height: int = 9) -> str:
    """Score against cost per run, in the terminal."""
    top = max(c for _, c, _ in points) or 1.0
    hi = max(s for _, _, s in points)
    lo = min(s for _, _, s in points)
    if hi == lo:                       # a flat curve still needs an axis
        lo = max(0.0, hi - 0.10)
    span = hi - lo
    grid = [[" "] * (width + 1) for _ in range(height + 1)]
    for name, c, s in points:
        x = round(width * c / top)
        y = height - round(height * (s - lo) / span)
        grid[y][x] = name[0].upper()
    out = [f"score {100 * (lo + span * (height - i) / height):3.0f}% |" + "".join(r)
           for i, r in enumerate(grid)]
    out.append(" " * 11 + "+" + "-" * (width + 1))
    out.append(" " * 12 + f"0c{'cost per run':^{width - 12}}{100 * top:.3f}c")
    out.append(" " * 12 + "  ".join(f"{n[0].upper()} = {n}" for n, _, _ in points))
    return "\n".join(out)


def cmd_curve(demo: bool, routed: str | None) -> dict:
    if demo:
        data = demo_tiers()
        print("\nSIMULATED NUMBERS. Nothing below was measured on any model. Use it to "
              "practise reading a curve.\n")
    else:
        data = {}
        for t in kit.TIERS:
            if suite.result_path(f"tier_{t}").exists():
                data[f"tier_{t}"] = suite.load_results(f"tier_{t}")
        if len(data) < 2:
            sys.exit("the curve needs one run per tier. For each of small, medium and large:\n"
                     "  python labs/lab_1_teardown.py run tier_small --env FORCE_TIER=small\n"
                     "Or practise on simulated numbers:  python labs/lab_1_teardown.py curve --demo")
        routed = routed or ("lever4_routing" if suite.result_path("lever4_routing").exists() else None)
        if routed:
            data["routed"] = suite.load_results(routed)

    summaries = {k: suite.summary(v) for k, v in data.items()}
    tags = sorted({t for rows in data.values() for r in rows for t in r["tags"]})
    names = {k: k.replace("tier_", "") for k in data}

    print(f"| {'tier':<8} | cost/run | score | " + " | ".join(f"{t:<11}" for t in tags) + " |")
    print(f"|{'-' * 10}|----------|-------|" + "|".join("-" * 13 for _ in tags) + "|")
    for k, s in summaries.items():
        bt = suite.by_tag(data[k])
        cells = " | ".join(f"{bt[t]['passed']:>3}/{bt[t]['runs']:<3}    " if t in bt else " " * 11
                           for t in tags)
        print(f"| {names[k]:<8} | {suite.cents(s['cost'])} | {s['score']:5.0%} | {cells} |")

    tiers = sorted(((names[k], s["cost"] or 0.0, s["score"]) for k, s in summaries.items()
                    if k != "routed"), key=lambda p: p[1])
    points = tiers + ([("routed", summaries["routed"]["cost"] or 0.0, summaries["routed"]["score"])]
                      if "routed" in summaries else [])
    print("\n" + plot(points) + "\n")
    verdict = knee(tiers)
    print(verdict)
    if "routed" in summaries:
        r, top = summaries["routed"], max(tiers, key=lambda p: p[1])
        if top[1]:
            print(f"Your routing rule sits at {r['cost'] / top[1]:.0%} of the cost of "
                  f"everything-on-{top[0]}, at a score of {r['score']:.0%} against {top[2]:.0%}.")
    real = demo or all(s["tier_models"] for s in summaries.values())
    if not real:
        print("\nFLAT BY CONSTRUCTION. Your .env maps every tier to the same model, which is "
              "what the class\nkey serves. The cost column is the kit pricing each call at its "
              "tier's rate. The score\ncolumn cannot differ, because one model answered every "
              "run. To see a real curve, set\nMODEL_SMALL, MODEL_MEDIUM and MODEL_LARGE to "
              "deployments your own key can reach, or pair\nwith someone who has them. "
              "docs/TIERS.md has the detail.")

    out = suite.results_dir() / ("curve_demo.csv" if demo else "curve.csv")
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["point", "cost_per_run_dollars", "score", "simulated", "tiers_are_real"])
        for name, c, s in points:
            w.writerow([name, f"{c:.8f}", f"{s:.4f}", demo, real])
    print(f"\nwrote {out.name} in results/. Plot score against cost per run in any tool you like.")
    return {"points": points, "verdict": verdict, "real": real}


# ── lever 5: the answer cache you cannot test on the suite ───────────────────

def cmd_cache(trace: Path | None = None) -> dict:
    """An answer cache is worth exactly as much as your repeats. Measure the
    ceiling on traffic the BUNDLED agent has already served (its trace file).

    A turn is cacheable only if it was answered from the knowledge base alone:
    anything that read an order can go stale. Two such turns count as the same
    question when they retrieved the same passages. That key does most of the
    work; "same meaning in other words" beyond it is a job for embeddings."""
    state = Path(os.environ.get("AMI_STATE_DIR") or suite.REFERENCE / "state")
    trace = trace or state / "trace.jsonl"
    if not trace.exists():
        sys.exit(f"no trace at {trace}. Talk to the agent first (python reference/web.py), "
                 f"or replay traffic with lab 2's monitor.")
    turns: dict = {}
    for line in trace.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("turn") in (None, "-"):
            continue
        t = turns.setdefault((e.get("session"), e["turn"]), {"tools": [], "keys": []})
        if e.get("kind") == "tool":
            t["tools"].append(e.get("tool"))
        elif e.get("kind") == "retrieval":
            t["keys"].append(tuple(sorted(h["heading"] for h in e.get("hits", []))))
    kb_only = {k: v for k, v in turns.items()
               if v["tools"] and set(v["tools"]) == {"search_knowledge"}}
    seen, repeats = set(), 0
    for v in kb_only.values():
        key = tuple(v["keys"])
        repeats += key in seen
        seen.add(key)
    total = len(turns)
    ceiling = repeats / total if total else 0.0
    print(f"turns in the trace              {total}")
    print(f"answered from knowledge alone   {len(kb_only)}")
    print(f"...that repeat an earlier one   {repeats}")
    print(f"ceiling on what a cache saves   {ceiling:.0%} of turns")
    print("\nThat is the most an answer cache could ever save on this traffic. If it is small,\n"
          "the cache is not your lever. Replayed golden rows repeat by design, so read this\n"
          "number on real conversations, not on a suite run.")
    return {"turns": total, "kb_only": len(kb_only), "repeats": repeats, "ceiling": ceiling}


# ── selftest ─────────────────────────────────────────────────────────────────

def selftest(cli, a) -> None:
    suite.freeze()
    a.only = ""
    base = suite.summary(cmd_run(cli, a, "baseline"))

    os.environ["AMI_PLANNER"] = "plan"
    plan = suite.summary(cmd_run(cli, a, "lever3b_plan"))
    os.environ.pop("AMI_PLANNER")

    for tier in kit.TIERS:
        os.environ["FORCE_TIER"] = tier
        cmd_run(cli, a, f"tier_{tier}")
    os.environ.pop("FORCE_TIER")

    text = cmd_table()
    curve = cmd_curve(demo=False, routed=None)
    demo = cmd_curve(demo=True, routed=None)
    cache = cmd_cache()

    def fake(label, cost, passed, suite_id="s", partial=False):
        return {"label": label, "suite": suite_id, "partial": partial, "cost": cost,
                "score": passed / 84, "passed": passed}

    print("\nselftest checks")
    suite.check("baseline: 84 runs, all passed", base["runs"] == 84 and base["passed"] == 84)
    suite.check("plan-and-execute ran the same suite end to end", plan["runs"] == 84)
    suite.check("plan-and-execute makes fewer model calls per run", plan["calls"] < base["calls"])
    suite.check("the table has the baseline and the 3b row",
                "| baseline " in text and "| 3b plan-and-execute" in text)
    suite.check("the table carries the S1 target line", "cost/run <= 0.40 x baseline" in text)
    suite.check("S1 arithmetic: 38% of cost at the same score is a hit",
                s1_line(fake("baseline", 1.0, 80), fake("combined", 0.38, 80))[0])
    suite.check("S1 arithmetic: 38% of cost at a lower score is a miss",
                not s1_line(fake("baseline", 1.0, 80), fake("combined", 0.38, 78))[0])
    suite.check("S1 arithmetic: 45% of cost is a miss",
                not s1_line(fake("baseline", 1.0, 80), fake("combined", 0.45, 80))[0])
    suite.check("S1 refuses to compare runs on different suites",
                "cannot be judged" in s1_line(fake("baseline", 1.0, 80),
                                              fake("combined", 0.3, 80, suite_id="t"))[1])
    costs = [c for _, c, _ in curve["points"]]
    suite.check("forced tiers are priced apart: small < medium < large",
                costs == sorted(costs) and costs[0] < costs[-1])
    suite.check("on one model the curve is reported flat by construction",
                not curve["real"] and "flat" in curve["verdict"])
    suite.check("the simulated curve has its knee at medium", "knee is at medium" in demo["verdict"])
    suite.check("the cache ceiling was computed from the agent's own trace", cache["turns"] > 0)
    suite.finish_selftest("lab_1_teardown")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["run", "row", "table", "curve", "cache"])
    ap.add_argument("labels", nargs="*", help="run: one label. row: one or more.")
    suite.common_flags(ap)
    ap.add_argument("--final", help="table: the row S1 is judged on (default: combined)")
    ap.add_argument("--demo", action="store_true", help="curve: use SIMULATED tier results")
    ap.add_argument("--routed", help="curve: the label of your routed run (default: lever4_routing)")
    a = ap.parse_args()
    cli = suite.setup(a) if (a.selftest or a.command == "run") else None
    if not cli and not a.selftest:
        kit.apply_env(a.env)

    if a.selftest and not a.command:           # the whole lab, offline
        selftest(cli, a)
    elif a.command == "run":
        if len(a.labels) != 1:
            sys.exit("run wants one label, e.g.  python labs/lab_1_teardown.py run lever1_prefix")
        kit.banner("Modern AI Pro · Level 4 · Lab 1", f"The teardown · {a.labels[0]}")
        cmd_run(cli, a, a.labels[0])
        kit.meter.show()
    elif a.command == "row":
        print(HEADER)
        for label in a.labels or ["baseline"]:
            print(row(label, suite.summary(suite.load_results(label))))
    elif a.command == "table":
        cmd_table(a.final)
    elif a.command == "curve":
        cmd_curve(a.demo, a.routed)
    elif a.command == "cache":
        cmd_cache()
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    suite.run_main(main)
