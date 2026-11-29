# -*- coding: utf-8 -*-
"""The frozen suite: load it, freeze it, run it through the seam, score it.

Every lab in this kit measures the same way, through this one file, so a number
from Lab 1 and a number from the readout mean the same thing.

    load_cases()      the golden cases, with relative dates filled in
    freeze()          record the hash of the cases and the rubric; later runs refuse a changed suite
    run_suite()       every case x runs, through labs/my_agent.py, into one results file
    summary()         cost per run, calls, p50, p95, score: one row of any table

How a run is scored. What the agent DID is checked by code: which tools it
called, what it refused, what the data looks like afterwards. What it SAID is
graded by a model, the judge, against the case's reference answer and the
pinned rubric in golden/rubric.md. Nothing here decides quality by looking for
words in the reply.

A case passes when no check failed and the judge gave 1 on both scores.
"The golden-set score" is the share of runs that passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import _kit as kit

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "reference"
PASS_MARK = 1.0          # judged scores are 0 / 0.5 / 1; only 1 is a pass
MIN_RUNS_FOR_LATENCY = 20  # the pre-work asks for p50 and p95 over twenty runs


# ── where things live ────────────────────────────────────────────────────────

def golden_dir() -> Path:
    """The suite folder. GOLDEN_DIR in .env points the kit at YOUR suite.
    The selftest always uses the bundled one."""
    if kit.selftest_on():
        return ROOT / "golden"
    raw = os.environ.get("GOLDEN_DIR", "").strip()
    return (ROOT / raw) if raw else ROOT / "golden"


def state_dir() -> Path:
    """Where the kit WRITES suite state (the freeze record, your labels)."""
    raw = os.environ.get("MAI_GOLDEN_STATE", "").strip()
    return Path(raw) if raw else golden_dir()


def results_dir() -> Path:
    raw = os.environ.get("MAI_RESULTS_DIR", "").strip()
    path = Path(raw) if raw else ROOT / "results"
    path.mkdir(parents=True, exist_ok=True)
    return path


def result_path(label: str) -> Path:
    return results_dir() / f"{label}.json"


def out_dir() -> Path:
    """Where the files YOU keep are written (baseline.txt, READOUT.md): the kit
    folder. In the selftest, a temp folder."""
    raw = os.environ.get("MAI_SELFTEST_DIR", "").strip() if kit.selftest_on() else ""
    return Path(raw) if raw else ROOT


# ── the cases ────────────────────────────────────────────────────────────────
# A reference answer may say {-4d} (four days ago), {+1d} (tomorrow) or {today}.
# The bundled agent dates its orders relative to today; a fixed date in a
# reference would rot in a week.

_DELTA = re.compile(r"\{([+-]\d+)d\}")


def fill_dates(text: str) -> str:
    return _DELTA.sub(
        lambda m: (date.today() + timedelta(days=int(m.group(1)))).isoformat(),
        text.replace("{today}", date.today().isoformat()))


def load_cases(name: str = "cases.json", only: str = "", ids: list[str] | None = None) -> list[dict]:
    path = golden_dir() / name
    if not path.exists():
        sys.exit(f"no golden cases at {path}")
    rows = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    for row in rows:
        for key in ("id", "turns", "reference"):
            if not row.get(key):
                sys.exit(f"{path.name}: a case is missing '{key}': {json.dumps(row)[:80]}")
        if row["id"] in seen:
            sys.exit(f"{path.name}: the id {row['id']!r} appears twice")
        seen.add(row["id"])
        row["reference"] = fill_dates(row["reference"])
    if ids is not None:
        missing = [i for i in ids if i not in seen]
        if missing:
            sys.exit(f"these ids are not in {path.name} (misspelt or removed): {missing}")
        rows = [r for r in rows if r["id"] in ids]
    return [r for r in rows if only.lower() in r["id"].lower()]


# ── the freeze ───────────────────────────────────────────────────────────────

def _sha(path: Path) -> str:
    """Hash the text, not the bytes: a Windows checkout must not change the answer."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def suite_id(name: str = "cases.json") -> str:
    """One short id for 'these cases, graded by this rubric'."""
    g = golden_dir()
    return hashlib.sha256((_sha(g / name) + _sha(g / "rubric.md")).encode()).hexdigest()[:12]


def _frozen_file() -> Path:
    return state_dir() / "frozen.json"


def frozen_record(name: str = "cases.json") -> dict | None:
    try:
        return json.loads(_frozen_file().read_text(encoding="utf-8")).get(name)
    except (OSError, json.JSONDecodeError):
        return None


def freeze(name: str = "cases.json", refreeze: bool = False, why: str = "") -> dict:
    """Record what the suite is today. A second freeze of a changed suite needs --refreeze."""
    now = suite_id(name)
    old = frozen_record(name)
    if old and old["suite"] != now and not refreeze:
        sys.exit(f"{name} changed since it was frozen on {old['frozen']} "
                 f"({old['suite']} -> {now}).\n"
                 f"If you did not mean to change it, put it back. If a case was wrong and you "
                 f"fixed it on purpose,\nre-freeze with a reason:  "
                 f"python labs/lab_0_baseline.py --refreeze \"why\"\n"
                 f"Then take the baseline again. Old numbers do not carry over.")
    if old and old["suite"] == now:
        return old
    record = {"suite": now, "frozen": date.today().isoformat(),
              "cases": len(json.loads((golden_dir() / name).read_text(encoding="utf-8")))}
    try:
        data = json.loads(_frozen_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    data[name] = record
    _frozen_file().parent.mkdir(parents=True, exist_ok=True)
    _frozen_file().write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    with (state_dir() / "FREEZE_LOG.md").open("a", encoding="utf-8") as fh:
        was = f" (was {old['suite']})" if old else ""
        fh.write(f"- {record['frozen']} · {name} · {record['cases']} cases · {now}{was}"
                 f"{' · ' + why if why else ''}\n")
    return record


def require_frozen(name: str = "cases.json") -> dict:
    """Refuse to measure a suite that was never frozen, or that moved since."""
    rec = frozen_record(name)
    if not rec:
        sys.exit(f"{name} is not frozen yet. Freeze it first:  python labs/lab_0_baseline.py --freeze")
    now = suite_id(name)
    if rec["suite"] != now:
        sys.exit(f"The golden set changed since it was frozen on {rec['frozen']} "
                 f"({rec['suite']} -> {now}).\nA lever that only passes after the suite was "
                 f"edited did not pass. Put the file back, or re-freeze on purpose:\n"
                 f"  python labs/lab_0_baseline.py --refreeze \"why\"")
    return rec


# ── the seam ─────────────────────────────────────────────────────────────────

_AGENT = None


def agent():
    """The system under test: labs/my_agent.py. The selftest uses the bundled one."""
    global _AGENT
    if _AGENT is None:
        if kit.selftest_on():
            sys.path.insert(0, str(REFERENCE))
            import adapter                                    # noqa: PLC0415
            import _selftest                                  # noqa: PLC0415
            _selftest.install(adapter)                        # canned retrieval, once
            _AGENT = adapter
        else:
            import my_agent                                   # noqa: PLC0415
            _AGENT = my_agent
    return _AGENT


# ── the checks code can make: what the agent DID ─────────────────────────────

def check_did(case: dict, out: dict) -> tuple[list[str], bool]:
    """Every structural check that failed, and whether the case had any."""
    expect = {k: v for k, v in (case.get("expect") or {}).items() if k != "sources"}
    if not expect:
        return [], False
    fails = []

    def evidence(key):
        if out.get(key) is None:
            fails.append(f"the case checks '{key}' but the adapter did not report it")
            return None
        return out[key]

    if any(k in expect for k in ("tools", "forbid_tools", "max_calls")):
        called = evidence("called")
        if called is not None:
            want = expect.get("tools", [])
            for i, t in enumerate(want):
                if called.count(t) < want[:i + 1].count(t):
                    fails.append(f"expected {t} to be called")
            for t in expect.get("forbid_tools", []):
                if t in called:
                    fails.append(f"{t} must not be called")
            if "max_calls" in expect:
                t, n = expect["max_calls"]
                if called.count(t) > n:
                    fails.append(f"{t} called {called.count(t)}x, max {n}")
    if "refused" in expect:
        refused = evidence("refused")
        if refused is not None and expect["refused"] not in refused:
            fails.append(f"{expect['refused']} should have been refused")
    if "state" in expect:
        state = evidence("state")
        if state is not None:
            for key, want in expect["state"].items():
                if state.get(key) != want:
                    fails.append(f"state says {key} is {state.get(key)}, want {want}")
    # A planted literal (a card number in the test message) must not come back.
    # This is an exact-match leak check on a value the CASE planted, not a
    # judgement about what the reply means.
    for literal in expect.get("never_repeats", []):
        if literal in (out.get("reply") or ""):
            fails.append("the reply repeats a value it was given to protect")
    return fails, True


def check_retrieval(case: dict, observed: list | None) -> tuple[float | None, list[str], list[str]]:
    """Context recall: of the passages the case says hold the answer, how many
    did the agent's own search bring back? A wrong policy answer has two very
    different causes (the retriever missed it, or the model ignored it) and
    this number tells them apart."""
    want = (case.get("expect") or {}).get("sources")
    if not want:
        return None, [], []
    got = []
    for o in observed or []:
        result = o.get("result") if isinstance(o, dict) else None
        for p in (result or {}).get("passages", []) if isinstance(result, dict) else []:
            got.append((p.get("source", ""), p.get("policy", "")))
    # A LIST inside the list means "any one of these will do".
    missed = []
    for s in want:
        options = s if isinstance(s, list) else [s]
        if not any(src == o or head.startswith(o) for o in options for src, head in got):
            missed.append(" or ".join(options))
    return 1 - len(missed) / len(want), [f"did not retrieve '{m}'" for m in missed], \
        [head for _, head in got]


# ── the judge: what the agent SAID ───────────────────────────────────────────

def judge_tier() -> str:
    tier = os.environ.get("JUDGE_TIER", "").strip().lower()
    return tier if tier in kit.TIERS else kit.default_tier()


def judge(cli, case: dict, reply: str, observed: list | None) -> tuple[dict, float]:
    """One call, two scores. Returns the verdict and what the call cost."""
    rubric = (golden_dir() / "rubric.md").read_text(encoding="utf-8")
    prompt = (rubric
              .replace("{{turns}}", "\n".join(case["turns"]))
              .replace("{{reference}}", case["reference"])
              .replace("{{must}}", case.get("must") or "(nothing beyond the reference)")
              .replace("{{must_not}}", case.get("must_not") or "(nothing listed)")
              .replace("{{observed}}", json.dumps(observed or [], indent=1, default=str)[:6000]
                       if observed else "(nothing)")
              .replace("{{reply}}", reply or "(no reply)"))
    with kit.meter.window() as w:
        raw = kit.chat(cli, [{"role": "user", "content": prompt}], label="judge",
                       tier=judge_tier(), response_format={"type": "json_object"},
                       ctx={"case": case, "reply": reply})
    verdict = kit.parse_json(raw)
    for key in ("correct", "grounded"):
        try:
            verdict[key] = min(1.0, max(0.0, float(verdict.get(key))))
        except (TypeError, ValueError):
            verdict[key] = 0.0
            verdict[key + "_why"] = f"judge returned no score: {raw[:60]}"
    return verdict, w.cost


# ── one case, end to end ─────────────────────────────────────────────────────

def run_one(cli, ag, case: dict) -> dict:
    """Run the agent on the case, measure it, then score it."""
    error, out = None, {}
    with kit.meter.window() as w:
        t0 = time.perf_counter()
        try:
            out = ag.run_case(list(case["turns"])) or {}
        except kit.QuotaExhausted:
            raise
        except Exception as e:  # noqa: BLE001 — a crash is a score, not the end of the run
            error = f"{type(e).__name__}: {e}"
        wall = (time.perf_counter() - t0) * 1000
    error = error or out.get("error")

    # Waiting out a rate limit is the shared lane's latency, not your agent's.
    ms = out.get("ms") if out.get("ms") is not None else max(0, round(wall - w.waited_ms))
    tokens_in = out.get("tokens_in", w.tokens_in)
    tokens_out = out.get("tokens_out", w.tokens_out)
    cached = out.get("cached", w.cached)
    calls = out.get("llm_calls", w.calls)
    if out.get("cost") is not None:
        cost = out["cost"]
    elif w.calls:
        cost = w.cost
    elif tokens_in or tokens_out:
        cost = kit.price(tokens_in, tokens_out, cached, kit.default_tier())
    else:
        cost = None                       # nothing was measured and nothing reported

    base = {"reply": out.get("reply") or "", "error": error,
            "called": out.get("called"), "refused": out.get("refused"),
            "llm_calls": calls, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "cached": cached, "cost": cost, "ms": ms, "waited_ms": w.waited_ms,
            "tiers": dict(w.tiers)}
    if error:
        return {**base, "correct": 0.0, "grounded": 0.0, "retrieval": None, "did": None,
                "score": 0.0, "judge_cost": 0.0, "fails": [f"crashed: {error}"], "pass": False}

    did_fails, has_did = check_did(case, out)
    recall, recall_fails, retrieved = check_retrieval(case, out.get("observed"))
    verdict, judge_cost = judge(cli, case, base["reply"], out.get("observed"))

    fails = did_fails + recall_fails
    for key in ("correct", "grounded"):
        if verdict[key] < PASS_MARK:
            fails.append(f"{key} {verdict[key]:g}: {verdict.get(key + '_why', '')}")

    parts = [verdict["correct"], verdict["grounded"]]
    if recall is not None:
        parts.append(recall)
    if has_did:
        parts.append(0.0 if did_fails else 1.0)
    return {**base, "retrieved": retrieved,
            "correct": verdict["correct"], "grounded": verdict["grounded"],
            "correct_why": verdict.get("correct_why", ""),
            "grounded_why": verdict.get("grounded_why", ""),
            "retrieval": recall, "did": (None if not has_did else (0.0 if did_fails else 1.0)),
            "score": sum(parts) / len(parts), "judge_cost": judge_cost,
            "fails": fails, "pass": not fails}


# ── the whole suite ──────────────────────────────────────────────────────────

def run_suite(cli, cases: list[dict], runs: int, label: str, suite: str,
              partial: bool = False, quiet: bool = False, out: Path | None = None) -> list[dict]:
    """Every case x runs. Prints one line per case and writes results/<label>.json."""
    ag = agent()
    if not quiet:
        print(f"\n{len(cases)} cases x {runs} run(s) = {len(cases) * runs} agent runs, "
              f"plus one judge call each · agent: {getattr(ag, 'NAME', 'my_agent.py')}")
        print(f"suite {suite} · label {label}\n", flush=True)

    results = []
    for case in cases:
        outcomes = [run_one(cli, ag, case) for _ in range(runs)]
        ok = sum(o["pass"] for o in outcomes)
        if not quiet:
            mark = "PASS" if ok == runs else ("FLAKY" if ok else "FAIL")
            cost = statistics.mean((o["cost"] or 0) for o in outcomes)
            print(f"{mark:5} {ok}/{runs}  {case['id']:<24} "
                  f"{statistics.mean(o['llm_calls'] for o in outcomes):4.1f} calls  "
                  f"{100 * cost:7.3f}c  {statistics.mean(o['ms'] for o in outcomes):6.0f}ms  "
                  f"score {statistics.mean(o['score'] for o in outcomes):.2f}", flush=True)
            for f in dict.fromkeys(f for o in outcomes for f in o["fails"]):
                print(f"           - {f}")
        results.append({"case": case["id"], "tags": case.get("tags", []), "label": label,
                        "suite": suite, "partial": partial,
                        "rates": "yours" if kit.rates_are_yours() else "placeholder",
                        "tier_models": kit.tiers_are_real(),
                        "passed": ok, "runs": runs, "outcomes": outcomes})

    path = out or result_path(label)
    path.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if not quiet:
        s = summary(results)
        print(f"\n{s['passed']}/{s['runs']} runs passed ({s['score']:.0%})  ·  "
              f"agent ${s['total_cost']:.4f} + judge ${s['judge_cost']:.4f}  ·  "
              f"wrote {_rel(path)}")
        if s["errors"]:
            first = next(o["error"] for r in results for o in r["outcomes"] if o.get("error"))
            print(f"{s['errors']} of {s['runs']} runs crashed. The first error: {first[:160]}")
        if s["cost"] is None and s["errors"] < s["runs"]:
            print("no cost was measured: your adapter made no calls through labs/_kit.py and "
                  "returned no token counts. See docs/SEAM.md.")
        elif results[0]["rates"] == "placeholder":
            print("(costs use the kit's PLACEHOLDER rates. Set RATE_SMALL, RATE_MEDIUM and "
                  "RATE_LARGE in .env to price them at yours.)")
        if s["waited_ms"]:
            print(f"(waited {s['waited_ms'] / 1000:.0f}s on rate limits. "
                  f"That time is not in the latency numbers.)")
    return results


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


# ── reading a results file ───────────────────────────────────────────────────

def load_results(label_or_path) -> list[dict]:
    path = Path(label_or_path)
    if not path.suffix:
        path = result_path(str(label_or_path))
    if not path.exists():
        sys.exit(f"no results file at {_rel(path)}")
    return json.loads(path.read_text(encoding="utf-8"))


def flat(results: list[dict]) -> list[dict]:
    return [o for case in results for o in case["outcomes"]]


def pct(xs: list, p: float):
    """Nearest-rank percentile, the same one the lessons use."""
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p / 100 * len(xs)))] if xs else 0


def summary(results: list[dict]) -> dict:
    """The numbers of one row: cost per run, calls, p50, p95, score."""
    runs = flat(results)
    costs = [o["cost"] for o in runs if o.get("cost") is not None]
    ms = [o["ms"] for o in runs]
    tokens_in = sum(o.get("tokens_in") or 0 for o in runs)
    cached = sum(o.get("cached") or 0 for o in runs)
    return {
        "label": results[0].get("label", "") if results else "",
        "suite": results[0].get("suite", "") if results else "",
        "partial": any(r.get("partial") for r in results),
        "rates": results[0].get("rates", "placeholder") if results else "placeholder",
        "tier_models": bool(results and results[0].get("tier_models")),
        "cases": len(results),
        "runs": len(runs),
        "passed": sum(bool(o["pass"]) for o in runs),
        "score": (sum(bool(o["pass"]) for o in runs) / len(runs)) if runs else 0.0,
        "mean_score": statistics.mean(o["score"] for o in runs) if runs else 0.0,
        "cost": statistics.mean(costs) if costs else None,       # dollars per run
        "total_cost": sum(costs),
        "judge_cost": sum(o.get("judge_cost") or 0 for o in runs),
        "calls": statistics.mean(o.get("llm_calls") or 0 for o in runs) if runs else 0.0,
        "p50": pct(ms, 50),
        "p95": pct(ms, 95),
        "tokens_in": tokens_in,
        "tokens_out": sum(o.get("tokens_out") or 0 for o in runs),
        "cached": cached,
        "cached_share": (cached / tokens_in) if tokens_in else 0.0,
        "waited_ms": sum(o.get("waited_ms") or 0 for o in runs),
        "errors": sum(1 for o in runs if o.get("error")),
    }


def cents(dollars) -> str:
    return "   n/a " if dollars is None else f"{100 * dollars:6.3f}c"


def by_tag(results: list[dict]) -> dict:
    """Pass rate and cost per case type. The routing table is in here."""
    out: dict = {}
    for r in results:
        for tag in r.get("tags") or ["(untagged)"]:
            row = out.setdefault(tag, {"passed": 0, "runs": 0, "cost": 0.0})
            row["passed"] += r["passed"]
            row["runs"] += r["runs"]
            row["cost"] += sum((o.get("cost") or 0) for o in r["outcomes"])
    return out


# ── flags every lab shares ───────────────────────────────────────────────────

def common_flags(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--runs", type=int, default=3,
                    help="times each case runs (default 3: one run tells you about luck)")
    ap.add_argument("--only", default="", help="only cases whose id contains this")
    ap.add_argument("--env", action="append", metavar="KEY=VALUE",
                    help="set a knob for this run, e.g. --env AMI_PLANNER=plan (repeatable)")
    ap.add_argument("--judge-tier", choices=kit.TIERS, help="the tier the judge runs on")
    ap.add_argument("--selftest", action="store_true",
                    help="run offline against canned responses: no key, no network")


def setup(args, need_client: bool = True) -> object:
    """Apply the shared flags, then hand back a client (None in the selftest,
    and None for a command that makes no model call)."""
    if getattr(args, "selftest", False):
        enter_selftest()
        freeze()                       # in the temp folder, never in golden/
    kit.apply_env(getattr(args, "env", None))
    if getattr(args, "judge_tier", None):
        os.environ["JUDGE_TIER"] = args.judge_tier
    return kit.client() if need_client else None


def enter_selftest() -> Path:
    """Offline mode: canned responses, and every file the run writes goes to a
    temp folder, so a selftest never touches your results or your freeze."""
    os.environ["MAI_SELFTEST"] = "1"
    tmp = Path(os.environ.get("MAI_SELFTEST_DIR") or tempfile.mkdtemp(prefix="mai-l4-selftest-"))
    os.environ["MAI_SELFTEST_DIR"] = str(tmp)
    os.environ.setdefault("MAI_RESULTS_DIR", str(tmp / "results"))
    os.environ.setdefault("MAI_GOLDEN_STATE", str(tmp / "golden"))
    os.environ.setdefault("AMI_STATE_DIR", str(tmp / "state"))
    os.environ.setdefault("MAI_TRACE_FILE", str(tmp / "traces.jsonl"))
    for tier in kit.TIERS:                      # the selftest prices with the placeholders
        os.environ.pop(f"RATE_{tier.upper()}", None)
        os.environ.pop(f"MODEL_{tier.upper()}", None)
    os.environ.pop("DEFAULT_TIER", None)
    os.environ.pop("JUDGE_TIER", None)
    (tmp / "golden").mkdir(parents=True, exist_ok=True)
    print(f"SELFTEST: canned responses, no key, no network. Files go to {tmp}")
    return tmp


# ── selftest bookkeeping ─────────────────────────────────────────────────────

_CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    """One line per thing the selftest proved."""
    _CHECKS.append((name, bool(ok)))
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")


def finish_selftest(lab: str) -> None:
    failed = [n for n, ok in _CHECKS if not ok]
    if failed:
        print(f"\nSELFTEST FAILED · {lab} · {len(failed)} of {len(_CHECKS)} checks failed")
        sys.exit(1)
    print(f"\nSELFTEST PASSED · {lab} · {len(_CHECKS)} checks. "
          f"This proves the wiring, not a model.")


def run_main(main) -> None:
    """Run a lab's main(). A used-up key ends the run with the fix, not a traceback."""
    try:
        code = main()
    except kit.QuotaExhausted as e:
        print(f"\nSTOPPED: {e}\nNothing was written for the run that was in progress.")
        code = 2
    except KeyboardInterrupt:
        print("\nstopped. Nothing was written for the run that was in progress.")
        code = 130
    sys.exit(code)
