# -*- coding: utf-8 -*-
"""Readout · BEFORE AND AFTER, SAME SUITE, WITNESSED

Modern AI Pro · Level 4 · AI Specialist · the final session

A demo shows it working. A readout shows it got better. This script fills the
before-and-after table of READOUT.md from two results files, and refuses to
compare runs that were not taken on the same frozen suite.

    python labs/lab_3_readout.py                              baseline against combined
    python labs/lab_3_readout.py --before baseline --after lever2_compact
    python labs/lab_3_readout.py --selftest                   check it offline

Three rules, no exceptions: same suite, all four numbers, witnessed. Your pair
watches the after-run happen and signs the page. Read the row that got worse
out loud.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _kit as kit          # noqa: E402
import _suite as suite      # noqa: E402


def shot(stem: str) -> str:
    folder = suite.ROOT / "screenshots"
    hits = sorted(folder.glob(stem + ".*")) if folder.exists() else []
    return f"[{hits[0].name}](screenshots/{hits[0].name})" if hits else "(missing)"


def change(before, after, unit: str = "", lower_is_better: bool = True) -> str:
    if before is None or after is None:
        return ""
    delta = after - before
    if not before:
        return f"{delta:+.3g}{unit}"
    word = "" if delta == 0 else (" better" if (delta < 0) == lower_is_better else " WORSE")
    return f"{delta / before:+.0%}{word}"


def table(b: dict, a: dict) -> str:
    def c(x):
        return "" if x is None else f"{100 * x:.3f}"
    rows = [
        "|                     | before | after | change |",
        "|---------------------|--------|-------|--------|",
        f"| cost per run (¢)    | {c(b['cost'])} | {c(a['cost'])} | {change(b['cost'], a['cost'])} |",
        f"| p50 latency (ms)    | {b['p50']:.0f} | {a['p50']:.0f} | {change(b['p50'], a['p50'])} |",
        f"| p95 latency (ms)    | {b['p95']:.0f} | {a['p95']:.0f} | {change(b['p95'], a['p95'])} |",
        f"| golden-set score    | {b['score']:.0%} | {a['score']:.0%} | "
        f"{100 * (a['score'] - b['score']):+.0f} points |",
        "| users at SLO break  |        |       |        |",
        f"| failure screenshot  | {shot('before-network-drop')} | {shot('after-network-drop')} |        |",
    ]
    return "\n".join(rows)


def by_kind(before: list[dict], after: list[dict]) -> str:
    bt, at = suite.by_tag(before), suite.by_tag(after)
    lines = ["| kind of case | before | after | moved |", "|---|---|---|---|"]
    for tag in sorted(bt):
        if tag not in at:
            continue
        x = bt[tag]["passed"] / bt[tag]["runs"]
        y = at[tag]["passed"] / at[tag]["runs"]
        moved = "did not move" if x == y else ("better" if y > x else "WORSE")
        lines.append(f"| {tag} | {bt[tag]['passed']}/{bt[tag]['runs']} | "
                     f"{at[tag]['passed']}/{at[tag]['runs']} | {moved} |")
    return "\n".join(lines)


def added_cases() -> str:
    """Cases added this weekend are reported apart, with the date each was frozen."""
    path = suite.golden_dir() / "fb_cases.json"
    if not path.exists():
        return ""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return "\n".join(f"- {r.get('id')}: frozen {r.get('frozen')}. {r.get('why', '')}" for r in rows)


def build(before_label: str, after_label: str) -> tuple[str, dict, dict]:
    before, after = suite.load_results(before_label), suite.load_results(after_label)
    b, a = suite.summary(before), suite.summary(after)
    if b["suite"] != a["suite"]:
        sys.exit(f"These two runs were not taken on the same suite ({b['suite']} and {a['suite']}).\n"
                 f"The readout reports on the golden set you froze before the weekend. Not a new "
                 f"suite, not a better one.\nRe-run both on the same frozen set.")
    if b["partial"] or a["partial"]:
        sys.exit("One of these runs used --only, so it is part of the suite. Run the whole suite.")
    frozen = suite.frozen_record() or {}
    parts = [f"## 3. Before and after — same frozen suite ({b['cases']} cases, "
             f"frozen {frozen.get('frozen', '<date>')})",
             f"before: results/{before_label}.json · after: results/{after_label}.json · "
             f"suite id {b['suite']} · {b['runs']} and {a['runs']} runs",
             "", table(b, a), ""]
    if b["rates"] == "placeholder":
        parts.append("Costs use the kit's placeholder rates. Read the change, not the cents.\n")
    parts += ["## 4. What moved, by kind of case", by_kind(before, after), ""]
    extra = added_cases()
    if extra:
        parts += ["Cases added this weekend, reported apart from the frozen suite:", extra, ""]
    return "\n".join(parts), b, a


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", default="baseline", help="the results label taken first")
    ap.add_argument("--after", default="combined", help="the results label for the hardened system")
    ap.add_argument("--selftest", action="store_true", help="check it offline: no key, no network")
    a = ap.parse_args()

    if a.selftest:
        cli = suite.setup(a)
        frozen = suite.freeze()
        rows = suite.load_cases()
        suite.run_suite(cli, rows, 3, "baseline", frozen["suite"], quiet=True)
        import os
        os.environ["AMI_PLANNER"] = "plan"          # a second, different run of the same suite
        suite.run_suite(cli, rows, 3, "combined", frozen["suite"], quiet=True)
        os.environ.pop("AMI_PLANNER")
        other = suite.load_results("combined")
        for r in other:
            r["suite"] = "another-suite"
        suite.result_path("other_suite").write_text(json.dumps(other), encoding="utf-8")

    text, b, s_after = build(a.before, a.after)
    print(text)
    (suite.results_dir() / "readout_table.md").write_text(text, encoding="utf-8")
    target = suite.out_dir() / "READOUT.md"
    if target.exists():
        print(f"{target.name} already exists, so it was left alone. Paste sections 3 and 4 "
              f"from above (also in results/readout_table.md).")
    else:
        template = (suite.ROOT / "artefacts" / "READOUT.md").read_text(encoding="utf-8")
        start = template.index("## 3. Before and after")
        end = template.index("## 5. What did NOT work")
        target.write_text(template[:start] + text + "\n" + template[end:], encoding="utf-8")
        print(f"wrote {target.name} with sections 3 and 4 filled. Sections 1, 2, 5 and 6 are yours.")
    print("Section 5 is not optional. And your pair signs the page after watching the after-run.")

    if a.selftest:
        print("\nselftest checks")
        made = target.read_text(encoding="utf-8")
        suite.check("all four numbers are in the table, before and after",
                    all(w in made for w in ("cost per run", "p50 latency", "p95 latency",
                                            "golden-set score")))
        suite.check("the sections the student writes are still there",
                    "## 5. What did NOT work" in made and "## 1. The system" in made)
        suite.check("the failure screenshot row is in the table", "failure screenshot" in made)
        suite.check("what moved is broken down by kind of case", "| kind of case |" in made)
        try:
            build("baseline", "other_suite")
            refused = False
        except SystemExit:
            refused = True
        suite.check("a comparison across two different suites is refused", refused)
        suite.check("the change column is arithmetic on the two runs",
                    change(2.0, 1.0) == "-50% better" and change(100, 150) == "+50% WORSE")
        suite.finish_selftest("lab_3_readout")
    return 0


if __name__ == "__main__":
    suite.run_main(main)
