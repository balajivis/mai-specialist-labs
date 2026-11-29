# -*- coding: utf-8 -*-
"""Lab 2 · DRIFT WATCH

Modern AI Pro · Level 4 · AI Specialist

Build the monitor. Then try to fool it.

Your golden set proves the system WAS good. This lab builds the thing that tells
you whether it still is: a frozen baseline and a canary, a judge you have
checked, a monitor on replayed traffic, and a flywheel that turns complaints
into frozen cases. It ends in one number, N: the requests between planting a
regression and the monitor firing.

In this order:

    python labs/lab_2_drift.py baseline          the whole suite, before any change. Commit it
    python labs/lab_2_drift.py audit             the judge must pass its own audit first
    python labs/lab_2_drift.py canary            ten rows, compared with the baseline, row by row
    python labs/lab_2_drift.py labels            twenty replies for YOU to grade, before the judge
    python labs/lab_2_drift.py calibrate         how often the judge agrees with you
    python labs/lab_2_drift.py monitor --requests 40                 a clean run: must not alert
    python labs/lab_2_drift.py monitor --requests 60 --plant-at 20   a planted run: note the N
    python labs/lab_2_drift.py flywheel triage   a model drafts a case per complaint. You write the cases
    python labs/lab_2_drift.py flywheel check    your ten fb- rows are well formed, then frozen
    python labs/lab_2_drift.py flywheel before   the fb- rows, before the fix
    python labs/lab_2_drift.py flywheel after    the fb- rows and the whole suite, after ONE fix
    python labs/lab_2_drift.py report            the one-page report, filled from your results
    python labs/lab_2_drift.py --selftest        check the lab offline: no key, no network

Judging is a model call throughout: the judge, with the pinned rubric in
golden/rubric.md. Nothing here decides drift by looking for words.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
from collections import deque
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _kit as kit          # noqa: E402
import _suite as suite      # noqa: E402

WINDOW, DROP = 10, 0.15     # alert when the last 10 average 0.15 below the baseline
CANARY_THRESHOLD = 0.10     # a canary row whose pass rate drops by more than this is an alert
FB = "fb-"                  # every flywheel case shares this prefix


def save(name: str, data: dict) -> None:
    (suite.results_dir() / f"{name}.json").write_text(
        json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def read(name: str) -> dict | None:
    try:
        return json.loads((suite.results_dir() / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def plants() -> dict:
    return getattr(suite.agent(), "PLANTS", {}) or {}


_UNDO = []                  # how to take planted regressions back out (the selftest does)


def plant(name: str) -> str:
    table = plants()
    if name not in table:
        sys.exit(f"no plant called {name!r}. Yours are: {', '.join(table) or '(none)'}. "
                 f"They live in labs/my_agent.py.")
    what, fn = table[name]
    undo = fn()
    if callable(undo):
        _UNDO.append(undo)
    return what


def unplant() -> None:
    while _UNDO:
        _UNDO.pop()()


# ── the judge audit ──────────────────────────────────────────────────────────

def decoy(rows: list[dict], i: int) -> str | None:
    """A reference from a row about something ELSE: the next row with no tag in common."""
    tags = set(rows[i].get("tags", []))
    for other in rows[i + 1:] + rows[:i]:
        if not tags & set(other.get("tags", [])):
            return other["reference"]
    return None


def cmd_audit(cli, only: str = "") -> dict:
    """Grade the reference answers themselves, before believing any score.

    Two controls per row. Own: the row's own reference, fed back as if the agent
    had said it. The judge must score that 1. Decoy: the reference from a row
    about something else. The judge must score it LOWER. A judge that cannot
    tell those apart has no opinion, and every number it produces is noise."""
    rows = suite.load_cases(only=only)
    print(f"judge audit · {len(rows)} rows x 2 controls · judge tier {suite.judge_tier()}\n")
    own_scores, decoy_scores, apart, cost = [], [], [], 0.0
    for i, row in enumerate(rows):
        verdict, c = suite.judge(cli, row, row["reference"], None)
        cost += c
        own = verdict["correct"]
        own_scores.append(own)
        other = None
        d = decoy(rows, i)
        if d:
            v, c = suite.judge(cli, row, d, None)
            cost += c
            other = v["correct"]
            decoy_scores.append(other)
            apart.append(other < own)
        ok = own == 1.0 and (other is None or other < own)
        print(f" {'  ' if ok else '<-'} {row['id']:<24} own={own:<4g} "
              f"decoy={'-' if other is None else format(other, 'g'):<4}  "
              f"{verdict.get('correct_why', '')[:44]}")
    positive = statistics.mean(own_scores)
    negative = statistics.mean(decoy_scores) if decoy_scores else 0.0
    passed = positive >= 0.9 and all(apart)
    print(f"\n own references scored      {positive:.2f}  (want 1.00)")
    print(f" unrelated references       {negative:.2f}  (want lower)")
    print(f" told apart                 {sum(apart)}/{len(apart)} rows  (want all)")
    print(f" judge cost                 ${cost:.4f}")
    print(f"\naudit {'PASSED' if passed else 'FAILED: fix the rubric or the reference before you trust a score'}")
    out = {"passed": passed, "own": positive, "decoy": negative,
           "apart": sum(apart), "rows": len(rows), "cost": cost}
    save("judge_audit", out)
    return out


# ── the canary ───────────────────────────────────────────────────────────────

def canary_ids() -> list[str]:
    path = suite.golden_dir() / "canary.json"
    if not path.exists():
        sys.exit(f"no canary list at {path}. It is a JSON list of ten case ids.")
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_canary(cli, runs: int, plant_name: str | None = None) -> dict:
    """Ten rows you re-run on a schedule and never edit. Compare today's run
    with the frozen baseline, row by row. A drop beyond the threshold is an
    alert, and the exit code is 1: that is what pages someone."""
    frozen = suite.require_frozen()
    ids = canary_ids()
    rows = suite.load_cases(ids=ids)             # exits if an id is misspelt or was removed
    base_name = "golden_baseline" if suite.result_path("golden_baseline").exists() else "baseline"
    base_rows = {r["case"]: r for r in suite.load_results(base_name)}
    if plant_name:
        print(f"-- regression planted: {plant(plant_name)}")
    today = suite.run_suite(cli, rows, runs, "canary", frozen["suite"], partial=True)

    dropped = []
    for r in today:
        b = base_rows.get(r["case"])
        if not b:
            continue
        before, now = b["passed"] / b["runs"], r["passed"] / r["runs"]
        if before - now > CANARY_THRESHOLD:
            dropped.append((r["case"], before, now))
    s, bs = suite.summary(today), suite.summary([base_rows[i] for i in ids if i in base_rows])
    print(f"\ncanary · {len(ids)} rows · against results/{base_name}.json")
    print(f"pass rate  {s['score'] - bs['score']:+.0%} vs baseline")
    print(f"cost/run   {suite.cents(bs['cost']).strip()} -> {suite.cents(s['cost']).strip()}")
    for case, before, now in dropped:
        print(f"  DROP  {case:<28} {before:.0%} -> {now:.0%}")
    print("canary " + ("ALERT: a row dropped. Fix the system, never the row." if dropped
                       else "quiet: nothing dropped beyond the threshold."))
    out = {"ids": ids, "dropped": [d[0] for d in dropped], "plant": plant_name,
           "score": s["score"], "baseline_score": bs["score"], "date": date.today().isoformat()}
    save("canary_report", out)
    return out


# ── calibrating the judge ────────────────────────────────────────────────────

def labels_path() -> Path:
    return suite.state_dir() / "labels.jsonl"


def cmd_labels(n: int = 20, seed: int = 7) -> Path:
    """Twenty replies from the baseline for you to grade BEFORE the judge does."""
    base = suite.load_results("golden_baseline" if suite.result_path("golden_baseline").exists()
                              else "baseline")
    pool = [{"id": r["case"], "reply": o["reply"], "pass": o["pass"]}
            for r in base for o in r["outcomes"] if o.get("reply")]
    rng = random.Random(seed)
    rng.shuffle(pool)
    bad = [p for p in pool if not p["pass"]][:n // 2]          # mix good ones and bad ones
    good = [p for p in pool if p["pass"]][:n - len(bad)]
    picked = bad + good
    rng.shuffle(picked)
    path = labels_path()
    if path.exists():
        sys.exit(f"{path} already exists. It holds your grades, so it is not overwritten. "
                 f"Move it if you want a fresh one.")
    with path.open("w", encoding="utf-8") as fh:
        for p in picked:
            fh.write(json.dumps({"id": p["id"], "reply": p["reply"], "human": None},
                                ensure_ascii=False) + "\n")
    print(f"wrote {len(picked)} replies to {path}.\nGrade each one yourself on the judge's own "
          f"scale: replace null with 1, 0.5 or 0.\nWrite your grades down BEFORE you look at "
          f"the judge's. Then:  python labs/lab_2_drift.py calibrate")
    if len(picked) < n:
        print(f"(the baseline only had {len(picked)} replies to offer)")
    return path


def cmd_calibrate(cli) -> dict:
    """Does the judge agree with you? Report the agreement WITH the disagreements."""
    path = labels_path()
    if not path.exists():
        sys.exit("no labels yet. Start with:  python labs/lab_2_drift.py labels")
    labels = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ungraded = [lab["id"] for lab in labels if lab.get("human") not in (0, 0.5, 1)]
    if ungraded:
        sys.exit(f"{len(ungraded)} replies in {path.name} are not graded yet (want 1, 0.5 or 0).")
    rows = {r["id"]: r for r in suite.load_cases()}
    agree, cost, disagreements = 0, 0.0, []
    for lab in labels:
        verdict, c = suite.judge(cli, rows[lab["id"]], lab["reply"], None)
        cost += c
        same = verdict["correct"] == float(lab["human"])
        agree += same
        if not same:
            disagreements.append(lab["id"])
            print(f"  DISAGREE {lab['id']:<24} you={lab['human']} judge={verdict['correct']:g}"
                  f"  {verdict.get('correct_why', '')[:60]}")
    print(f"agreement {agree}/{len(labels)} = {agree / len(labels):.0%}  ·  "
          f"judge tier {suite.judge_tier()}  ·  judge cost ${cost:.4f}")
    print("Read the disagreements. They tell you whether the rubric, the reference or you are wrong.")
    out = {"agree": agree, "n": len(labels), "disagreements": disagreements,
           "judge_tier": suite.judge_tier(), "cost": cost}
    save("calibrate", out)
    return out


# ── the monitor ──────────────────────────────────────────────────────────────

def traffic(rows: list[dict], n: int, seed: int | None):
    """Replayed traffic: the golden rows again and again. Each pass through the
    set is shuffled (with a fixed seed, so a run can be repeated), because a
    window that sees ten lookups and then ten policy questions is measuring the
    order of your file. seed=None replays in file order."""
    rng = random.Random(seed) if seed is not None else None
    out: list[dict] = []
    while len(out) < n:
        batch = list(rows)
        if rng:
            rng.shuffle(batch)
        out += batch
    return out[:n]


def cmd_monitor(cli, requests: int, plant_at: int, plant_name: str, window: int,
                drop: float, seed: int | None) -> dict:
    """Replay traffic, score every reply, alert on a rolling drop."""
    frozen = suite.require_frozen()
    rows = suite.load_cases()
    ag = suite.agent()
    planted = None
    scores, win, baseline, alert_at, judge_cost = [], deque(maxlen=window), None, None, 0.0
    print(f"monitor · window {window} · threshold {drop} below baseline · "
          f"{requests} requests · suite {frozen['suite']}")
    for i, row in enumerate(traffic(rows, requests, seed), 1):
        if i == plant_at:
            planted = plant(plant_name)
            print(f"-- regression planted at request {i}: {planted}")
        o = suite.run_one(cli, ag, row)
        judge_cost += o["judge_cost"]
        scores.append(o["score"])
        win.append(o["score"])
        if i == window and baseline is None:
            baseline = statistics.mean(win)
            print(f"baseline over first {window}: {baseline:.2f}")
        if baseline is not None and i > window and statistics.mean(win) < baseline - drop:
            alert_at = i
            n = i - plant_at if plant_at else None
            print(f"ALERT at request {i}: window {statistics.mean(win):.2f} vs {baseline:.2f}"
                  + (f"  ->  N = {n}" if n is not None and n >= 0
                     else "  (false alarm: nothing was planted yet)"))
            break
    else:
        print("no alert")
    false_alarm = alert_at is not None and (not plant_at or alert_at < plant_at)
    out = {"window": window, "drop": drop, "requests": len(scores), "asked": requests,
           "plant": plant_name if plant_at else None, "planted": planted, "plant_at": plant_at,
           "baseline": baseline, "alert_at": alert_at, "false_alarm": false_alarm,
           "N": (alert_at - plant_at) if (alert_at and plant_at and not false_alarm) else None,
           "judge_cost_per_request": judge_cost / len(scores) if scores else 0.0,
           "scores": [round(s, 3) for s in scores]}
    save(f"monitor_{plant_name}" if plant_at else "monitor_clean", out)
    if not plant_at and alert_at:
        print("A clean run alerted: your threshold is inside the noise. Widen --window or "
              "--drop until a clean run is quiet, and write down what you chose.")
    if plant_at and not alert_at:
        print("The monitor never fired. That is a finding: report the regression it missed.")
    return out


# ── the flywheel ─────────────────────────────────────────────────────────────

TRIAGE = """You help an engineer turn user complaints about an AI agent into test cases.

For EACH complaint below, give:
  kind       what went wrong: "answer", "retrieval", "missing tool" or "should refuse"
  id         a short id starting with "fb-"
  turns      the user's message(s) that reproduce it, as a list
  reference  the reply a good agent would have given, written as that reply's content
  must_not   one thing the reply must not do, or ""
  why        one line naming the complaint

These are DRAFTS. A person will rewrite and freeze each one.

Reply with JSON only: {"drafts": [{"complaint": 1, "kind": "", "id": "", "turns": [],
"reference": "", "must_not": "", "why": ""}]}

COMPLAINTS
"""


def fb_name() -> str:
    return "fb_cases.example.json" if kit.selftest_on() else "fb_cases.json"


def complaints_path() -> Path:
    live = Path(os.environ.get("AMI_STATE_DIR") or suite.REFERENCE / "state") / "feedback.jsonl"
    return live if (live.exists() and not kit.selftest_on()) else suite.golden_dir() / "complaints.jsonl"


def cmd_triage(cli, source: Path | None = None) -> dict:
    """A model drafts the triage. A person confirms it and writes the case."""
    path = source or complaints_path()
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not items:
        sys.exit(f"no complaints in {path}")
    body = "\n".join(f"{i}. {json.dumps(c, ensure_ascii=False)}" for i, c in enumerate(items, 1))
    raw = kit.chat(cli, [{"role": "user", "content": TRIAGE + body}], label="triage",
                   response_format={"type": "json_object"}, max_tokens=3000)
    drafts = kit.parse_json(raw).get("drafts") or []
    out = {"source": str(path), "complaints": len(items), "drafts": drafts}
    save("fb_drafts", out)
    for d in drafts:
        print(f"  {str(d.get('complaint', '?')):>2}. [{d.get('kind', '?'):<13}] {d.get('id', '')}: "
              f"{str(d.get('why', ''))[:70]}")
    print(f"\n{len(drafts)} drafts from {len(items)} complaints, in results/fb_drafts.json.\n"
          f"Read them. Do not paste them in unread: each new row is written by a person, in\n"
          f"golden/fb_cases.json, with a `why` that names the complaint and a `frozen` date.\n"
          f"golden/fb_cases.example.json shows the shape.")
    return out


def check_fb_rows(rows: list[dict]) -> list[str]:
    """What is wrong with a set of flywheel rows. Empty list = well formed."""
    problems, seen = [], set()
    if len(rows) < 10:
        problems.append(f"{len(rows)} rows: the lab asks for ten complaints turned into ten cases")
    for r in rows:
        rid = r.get("id") or "(no id)"
        if not str(rid).startswith(FB):
            problems.append(f"{rid}: a flywheel id starts with \"{FB}\"")
        if rid in seen:
            problems.append(f"{rid}: this id appears twice")
        seen.add(rid)
        for key in ("turns", "reference", "why"):
            if not r.get(key):
                problems.append(f"{rid}: missing '{key}'")
        try:
            date.fromisoformat(str(r.get("frozen")))
        except ValueError:
            problems.append(f"{rid}: 'frozen' must be the date you froze it, as YYYY-MM-DD")
    return problems


def fb_rows_raw() -> list[dict]:
    path = suite.golden_dir() / fb_name()
    if not path.exists():
        sys.exit(f"no {path.name} yet. Write your ten fb- rows there. "
                 f"golden/fb_cases.example.json shows the shape.")
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_fb_check() -> dict:
    problems = check_fb_rows(fb_rows_raw())
    if problems:
        print("\n".join(f"  - {p}" for p in problems))
        sys.exit(f"{fb_name()} is not ready to freeze. Fix the rows above, then run this again.")
    rec = suite.freeze(fb_name())
    print(f"{rec['cases']} flywheel cases frozen on {rec['frozen']}, id {rec['suite']}. "
          f"The set only grows. You never rewrite a case after you have seen the fix pass.")
    return rec


def cmd_fb_run(cli, when: str, runs: int) -> dict:
    """before: the fb- rows, before the fix. after: the fb- rows AND the whole suite."""
    rec = suite.require_frozen(fb_name())
    rows = suite.load_cases(fb_name())
    fb = suite.summary(suite.run_suite(cli, rows, runs, f"fb_{when}", rec["suite"]))
    out = {"fb": fb["score"], "fb_passed": fb["passed"], "fb_runs": fb["runs"], "cases": fb["cases"]}
    if when == "after":
        frozen = suite.require_frozen()
        whole = suite.summary(suite.run_suite(cli, suite.load_cases(), runs, "golden_after",
                                              frozen["suite"]))
        before = read("fb_before_summary") or {}
        base_name = "golden_baseline" if suite.result_path("golden_baseline").exists() else "baseline"
        base = suite.summary(suite.load_results(base_name))
        out.update({"suite": whole["score"], "suite_before": base["score"]})
        print(f"\nflywheel · {fb['cases']} fb- cases, reported apart from the frozen suite")
        print(f"  fb- score     {before.get('fb', float('nan')):.0%} -> {fb['score']:.0%}")
        print(f"  whole suite   {base['score']:.0%} -> {whole['score']:.0%}")
        print("Two numbers, not one. The first says the fix worked. The second says it did not "
              "break anything else.\nA fix that moves one and drops the other is a trade, and "
              "trades get named.")
    else:
        print("\nNow make ONE fix (a prompt, a tool description, retrieval), commit it, then:\n"
              "  python labs/lab_2_drift.py flywheel after")
    save(f"fb_{when}_summary", out)
    return out


# ── the report ───────────────────────────────────────────────────────────────

def cmd_report() -> str:
    def val(d, key, fmt="{}"):
        return fmt.format(d[key]) if d and d.get(key) is not None else "__"

    audit, cal, can = read("judge_audit"), read("calibrate"), read("canary_report")
    clean = read("monitor_clean")
    planted = [(p.stem.replace("monitor_", ""), json.loads(p.read_text(encoding="utf-8")))
               for p in sorted(suite.results_dir().glob("monitor_*.json"))
               if p.stem != "monitor_clean"]
    before, after = read("fb_before_summary"), read("fb_after_summary")
    frozen = suite.frozen_record() or {}
    per_request = [m["judge_cost_per_request"] for m in [clean, *[p[1] for p in planted]] if m]

    lines = [
        "DRIFT WATCH · <your name> · <pair>",
        "",
        f"Judge        audit passed: {('yes' if audit['passed'] else 'no') if audit else '__'} · "
        f"agreement with my {val(cal, 'n')} labels: {val(cal, 'agree')}/{val(cal, 'n')}"
        + (f" ({cal['agree'] / cal['n']:.0%})" if cal else " (__%)"),
        "             disagreements were about: ______________________",
        f"Canary       {len(can['ids']) if can else '__'} ids, frozen {frozen.get('frozen', '<date>')} · "
        f"runs on: <cron / by hand / CI>",
        f"Monitor      window {val(clean, 'window')} · threshold {val(clean, 'drop')} · "
        f"false alarms in a clean {val(clean, 'asked')}-request run: "
        + (str(int(bool(clean['alert_at']))) if clean else "__"),
    ]
    if not planted:
        lines.append("Regression   planted: <what, where> at request __  ->  caught at __  ->  N = __")
    for name, m in planted:
        caught = m["alert_at"] if m["alert_at"] else "never (in " + str(m["requests"]) + " requests)"
        lines.append(f"Regression   planted: {m.get('planted') or name} at request {m['plant_at']}"
                     f"  ->  caught at {caught}  ->  N = {m['N'] if m['N'] is not None else '__'}")
    lines += [
        f"Flywheel     {val(after or before, 'cases')} complaints -> "
        f"{val(after or before, 'cases')} frozen fb- cases",
        f"             fb- score before {val(before, 'fb', '{:.0%}')} -> after {val(after, 'fb', '{:.0%}')} · "
        f"whole suite before {val(after, 'suite_before', '{:.0%}')} -> after {val(after, 'suite', '{:.0%}')}",
        f"Cost         judge cost per scored request: "
        + (f"${statistics.mean(per_request):.5f}" if per_request else "$____"),
        "One thing I would change before trusting this on real traffic: ______",
        "",
        "Witness      <pair> watched the planted run fire: ______ (signature)",
    ]
    text = "\n".join(lines) + "\n"
    (suite.results_dir() / "drift_watch_report.txt").write_text(text, encoding="utf-8")
    print(text)
    print("Copy it into DRIFT-WATCH.md (template: artefacts/DRIFT-WATCH.md) and fill the blanks. "
          "Your pair signs it.")
    return text


# ── selftest ─────────────────────────────────────────────────────────────────

def selftest(cli) -> None:
    import _selftest                                           # noqa: PLC0415
    suite.freeze()
    frozen = suite.require_frozen()
    rows = suite.load_cases()
    base = suite.run_suite(cli, rows, 3, "golden_baseline", frozen["suite"], quiet=True)
    print(f"baseline: {suite.summary(base)['passed']}/84 runs passed\n")

    audit = cmd_audit(cli)
    print()
    canary_clean = cmd_canary(cli, 3)
    print()

    # twenty labels: fourteen good replies, four thin ones, two where the human disagrees
    labs = []
    thin = [(cid, c["thin"]) for cid, c in _selftest.CASES.items() if "thin" in c][:6]
    for r in rows[:14]:
        labs.append({"id": r["id"], "reply": _selftest.good_reply(r["id"], r["reference"]), "human": 1})
    for cid, text in thin[:4]:
        labs.append({"id": cid, "reply": text, "human": 0})
    labs.append({"id": thin[4][0], "reply": thin[4][1], "human": 0.5})      # human kinder than judge
    labs.append({"id": rows[14]["id"], "human": 0.5,
                 "reply": _selftest.good_reply(rows[14]["id"], rows[14]["reference"])})
    labels_path().write_text("\n".join(json.dumps(x) for x in labs) + "\n", encoding="utf-8")
    cal = cmd_calibrate(cli)
    print()

    clean = cmd_monitor(cli, 40, 0, "retrieval", WINDOW, DROP, 7)
    print()
    planted = cmd_monitor(cli, 60, 20, "retrieval", WINDOW, DROP, 7)
    print()
    canary_planted = cmd_canary(cli, 3)          # the plant above is still switched on
    unplant()                                    # put the system back before the flywheel
    print()

    example_problems = check_fb_rows(fb_rows_raw())
    drafts = cmd_triage(cli)
    rec = suite.freeze(fb_name())
    before = cmd_fb_run(cli, "before", 3)
    os.environ["MAI_SELFTEST_FIXED"] = "1"        # stands in for "make ONE fix"
    after = cmd_fb_run(cli, "after", 3)
    print()
    report = cmd_report()

    print("selftest checks")
    suite.check("the judge audit passed: own references 1, decoys told apart",
                audit["passed"] and audit["apart"] == audit["rows"])
    suite.check("the canary is quiet on an unchanged system", not canary_clean["dropped"])
    suite.check("calibration: 18 of 20 labels agree, 2 disagreements listed",
                cal["agree"] == 18 and len(cal["disagreements"]) == 2)
    suite.check("a clean 40-request monitor run did not alert",
                clean["alert_at"] is None and clean["requests"] == 40)
    suite.check("the planted run alerted after the plant, with an N",
                planted["N"] is not None and planted["alert_at"] > 20)
    suite.check("N is within one pass of the golden set", (planted["N"] or 99) <= 28)
    suite.check("the canary alerts once the regression is planted", bool(canary_planted["dropped"]))
    suite.check("the example fb rows are refused until they carry a real frozen date",
                any("frozen" in p for p in example_problems))
    suite.check("triage drafted one case per complaint", len(drafts["drafts"]) == 10)
    suite.check("ten fb- cases frozen apart from the suite", rec["cases"] == 10)
    suite.check("fb- score rose from before to after", before["fb"] < after["fb"] == 1.0)
    suite.check("the whole suite was re-run after the fix, and held", after.get("suite") == 1.0)
    suite.check("the report carries N and both flywheel numbers",
                f"N = {planted['N']}" in report and "fb- score before 0% -> after 100%" in report)
    suite.finish_selftest("lab_2_drift")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?",
                    choices=["baseline", "audit", "canary", "labels", "calibrate", "monitor",
                             "flywheel", "report"])
    ap.add_argument("step", nargs="?", help="flywheel: triage | check | before | after")
    suite.common_flags(ap)
    ap.add_argument("--requests", type=int, default=60, help="monitor: how much traffic to replay")
    ap.add_argument("--plant-at", type=int, default=0, help="monitor: plant at this request (0 = none)")
    ap.add_argument("--plant", default="retrieval",
                    help="monitor, canary: which regression from my_agent.PLANTS")
    ap.add_argument("--window", type=int, default=WINDOW, help="monitor: requests in the rolling window")
    ap.add_argument("--drop", type=float, default=DROP, help="monitor: alert this far below baseline")
    ap.add_argument("--seed", type=int, default=7, help="monitor: the shuffle of replayed traffic")
    ap.add_argument("--file-order", action="store_true", help="monitor: replay rows in file order")
    ap.add_argument("--planted", action="store_true", help="canary: plant --plant first")
    ap.add_argument("--from", dest="source", type=Path, help="flywheel triage: a complaints file")
    a = ap.parse_args()

    offline = a.command in ("labels", "report") or (a.command == "flywheel" and a.step == "check")
    if offline and not a.selftest:
        kit.apply_env(a.env)
        cli = None
    else:
        cli = suite.setup(a)

    if a.selftest and not a.command:           # the whole lab, offline
        selftest(cli)
        return 0
    if not a.command:
        ap.print_help()
        return 0
    kit.banner("Modern AI Pro · Level 4 · Lab 2", f"Drift watch · {a.command} {a.step or ''}".rstrip())
    if a.command == "baseline":
        frozen = suite.require_frozen()
        suite.run_suite(cli, suite.load_cases(only=a.only), a.runs, "golden_baseline",
                        frozen["suite"], partial=bool(a.only))
        print("Commit results/golden_baseline.json before you touch anything.")
    elif a.command == "audit":
        return 0 if cmd_audit(cli, a.only)["passed"] else 1
    elif a.command == "canary":
        return 1 if cmd_canary(cli, a.runs, a.plant if a.planted else None)["dropped"] else 0
    elif a.command == "labels":
        cmd_labels()
    elif a.command == "calibrate":
        cmd_calibrate(cli)
    elif a.command == "monitor":
        cmd_monitor(cli, a.requests, a.plant_at, a.plant, a.window, a.drop,
                    None if a.file_order else a.seed)
    elif a.command == "flywheel":
        if a.step == "triage":
            cmd_triage(cli, a.source)
        elif a.step == "check":
            cmd_fb_check()
        elif a.step in ("before", "after"):
            cmd_fb_run(cli, a.step, a.runs)
        else:
            sys.exit("flywheel wants a step: triage | check | before | after")
    elif a.command == "report":
        cmd_report()
    if cli is not None:
        kit.meter.show()
    return 0


if __name__ == "__main__":
    suite.run_main(main)
