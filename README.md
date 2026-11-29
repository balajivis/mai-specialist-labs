# Modern AI Pro — Level 4 · AI Specialist Labs

The lab kit for **AI Specialist**, Level 4 of the Modern AI Pro ladder. The pre-work, both labs and the readout run from this repo. Clone once, `git pull` before each session.

Level 3 ended with an agent that works. Level 4 starts nothing new. You bring that agent and harden it: what every run costs, whether it is still good, and what the user sees when it breaks. Every change is a before and an after **on the same frozen suite**.

So this kit is mostly a measuring instrument. It has one seam where your system plugs in, and a bundled agent so everything runs before you plug anything in.

## Setup (about 10 minutes, before the first session)

Clone this repo (the link is on your lesson page), then:

```bash
cd mai-specialist-labs
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Paste your practice key into `OPENAI_API_KEY` in `.env`. Your practice key is in your welcome email; replace it on the Practice page at study.modernaipro.com/practice.

The key and the base URL travel together. A `mai_` key only works with the `OPENAI_BASE_URL` already in the file.

Check the kit before you spend a single call:

```bash
python labs/lab_0_baseline.py --selftest
```

`--selftest` works on every lab. It needs no key and no network. It runs the real agent loop against canned model replies, so it proves the kit is wired correctly. It proves nothing about a model.

## The labs, in order

| When | Run | What you leave with |
|---|---|---|
| Pre-work | `labs/lab_0_baseline.py` | A frozen golden set. `results/baseline.json` and `baseline.txt` with the four numbers. One screenshot, taken by hand |
| Lab 1 | `labs/lab_1_teardown.py` | `TEARDOWN.md`: one row per lever, the S1 line, and a quality-per-dollar curve |
| Lab 2 | `labs/lab_2_drift.py` | `DRIFT-WATCH.md`: a checked judge, a canary, a monitor with an **N**, ten complaints turned into frozen cases |
| Readout | `labs/lab_3_readout.py` | `READOUT.md`: before and after, same suite, witnessed |

Templates for every page are in [`artefacts/`](./artefacts).

### Pre-work · bring your system and its numbers

```bash
python labs/lab_0_baseline.py --freeze     # freeze the golden set. Once, first
python labs/lab_0_baseline.py              # run it three times, write the four numbers
```

The four numbers: **cost per run**, **p50 latency**, **p95 latency** (over at least twenty runs), and the **golden-set score**.

The fifth thing is a screenshot, and you take it by hand. Start the agent's page (`python reference/web.py` for the bundled agent). Ask it something. Turn your network off while it is answering. Screenshot what the user sees and save it as `screenshots/before-network-drop.png`. Then `python labs/lab_0_baseline.py --show` records it.

Also fill in [`artefacts/EIGHT-LAYERS.md`](./artefacts/EIGHT-LAYERS.md): your agent on the eight layers, one line each.

Commit `golden/frozen.json`, `results/baseline.json` and `baseline.txt` before you change anything. A baseline taken after you start improving things is not a baseline.

### Lab 1 · the cost & latency teardown

One lever. One run of the same suite. One row.

```bash
git checkout -b teardown                              # every lever is a commit you can revert
python labs/lab_1_teardown.py run baseline            # again, under today's conditions
# make ONE change, commit it, then:
python labs/lab_1_teardown.py run lever1_prefix
python labs/lab_1_teardown.py table                   # every row so far, and the S1 line
```

The levers, in the order the lesson pulls them: **stable prefix**, **compact results**, **step budget** (and its alternative, plan-and-execute), **tier routing**. Then apply the ones you kept together and run them as `combined`. That row is the one you report.

For the bundled agent each lever is a small edit, written out in [`docs/LEVERS.md`](./docs/LEVERS.md) and shipped as a patch in [`levers/`](./levers). Type the edit yourself, or `git apply levers/1-stable-prefix.patch`. For your own system the patches are worked examples: the same idea, in your code.

**The target is S1:** the same golden-set score at 40% of baseline cost or less, with p50 and p95 before and after. Some of you will not reach it. An honest table that falls short beats a pretty one that changed the suite.

```bash
python labs/lab_1_teardown.py curve          # quality per dollar across the tiers
python labs/lab_1_teardown.py curve --demo   # the same, on simulated numbers, to practise on
python labs/lab_1_teardown.py cache          # the most an answer cache could save
```

Read **"What the class key cannot show"** below before the tier-routing step.

### Lab 2 · drift watch

Build the monitor. Then try to fool it.

```bash
python labs/lab_2_drift.py baseline          # the whole suite, before any change. Commit it
python labs/lab_2_drift.py audit             # the judge must pass its own audit first
python labs/lab_2_drift.py canary            # ten rows against the baseline, row by row
python labs/lab_2_drift.py labels            # twenty replies for YOU to grade first
python labs/lab_2_drift.py calibrate         # how often the judge agrees with you
python labs/lab_2_drift.py monitor --requests 40                  # clean run: must not alert
python labs/lab_2_drift.py monitor --requests 60 --plant-at 20    # planted run: note the N
python labs/lab_2_drift.py flywheel triage   # a model drafts a case per complaint
python labs/lab_2_drift.py flywheel check    # your ten fb- rows, checked and frozen
python labs/lab_2_drift.py flywheel before   # the fb- rows, before the fix
python labs/lab_2_drift.py flywheel after    # the fb- rows and the whole suite, after ONE fix
python labs/lab_2_drift.py report            # the one-page report, with your numbers in it
```

The lab ends in **N**: the requests between planting a regression and the monitor firing. A monitor with no N is a dashboard. A monitor with an N is a control.

Plant at least two different regressions (`--plant retrieval`, `--plant profile`, `--plant tool` for the bundled agent). Run the clean monitor first. If it alerts with nothing planted, your threshold is inside the noise: widen `--window` or `--drop` and write down what you chose.

The flywheel cases are written by you, not by the model. `flywheel triage` only drafts. You write ten `fb-` rows in `golden/fb_cases.json`, each with a `why` that names the complaint and the date you froze it. [`golden/fb_cases.example.json`](./golden/fb_cases.example.json) shows the shape. They are kept apart from the frozen suite and reported apart.

### Readout · before and after, same suite, witnessed

```bash
python labs/lab_3_readout.py --before baseline --after combined
```

It fills sections 3 and 4 of `READOUT.md`. It refuses to compare two runs that were not taken on the same frozen suite. Sections 1, 2, 5 and 6 are yours. Section 5, what did not work, is not optional.

Take the second screenshot (`screenshots/after-network-drop.png`) before you present. Your pair watches the after-run happen and signs the page.

## Plug in your own system

Every lab reaches the system under test through one file: [`labs/my_agent.py`](./labs/my_agent.py). It has one function to fill in.

```python
def run_case(turns: list[str]) -> dict:
    """One fresh conversation through your agent."""
    return {"reply": "...the final reply..."}
```

As shipped it calls **Ami**, the support agent from the Level 3 class, in [`reference/`](./reference). To harden your own system: make `run_case()` call your agent, put your golden cases in your own folder, and freeze them. [`docs/SEAM.md`](./docs/SEAM.md) walks through it, including how to get cost and latency measured for an agent that does not use this kit's client.

No golden set yet? Ten honest cases are enough. Freeze them before the first session.

## How a run is scored

- **What the agent did** is checked by code: which tools it called, what it refused, what the data looks like afterwards.
- **What the agent said** is graded by a model, the judge, against the case's reference answer and the pinned rubric in [`golden/rubric.md`](./golden/rubric.md). Two scores, each 0, 0.5 or 1: *correct* and *grounded*.

Nothing in this kit decides quality, safety or drift by looking for words in a reply. A run passes when no check failed and the judge gave 1 on both scores. The golden-set score is the share of runs that passed.

The judge is a model call too. A 28-case suite, three runs, one judge call each, is 84 extra calls every time you check a change. The kit reports judge cost separately. It is never part of your cost per run.

## What the class key cannot show

Say these in your report. Finding them is part of the result.

- **Tiers.** The class proxy serves one model and ignores the model a client asks for. So on the class key, tier routing changes nothing about quality, and the quality-per-dollar curve is flat by construction. The kit does everything it honestly can: the routing rule runs, every call is tagged with its tier, and each call is priced at its tier's rate. The score column cannot move. To practise reading a real curve, use `curve --demo`, which is clearly marked as simulated. To measure one, put deployments your own key can reach in `MODEL_SMALL`, `MODEL_MEDIUM` and `MODEL_LARGE`. [`docs/TIERS.md`](./docs/TIERS.md) has the detail.
- **Prices.** The kit ships no prices. Until you put your own rates in `.env` it uses round placeholder numbers and says so on every report. S1 is a ratio, so it still reads correctly.
- **The answer cache.** No two golden cases ask the same question, so the suite cannot measure a cache. `lab_1_teardown.py cache` measures the ceiling on real conversations instead.
- **History trimming.** No golden case runs long enough to trim. Test it on a long replayed conversation, and say the suite could not see it.
- **Prompt caching.** If the cached share stays near zero, the provider is not caching at this prompt size. Write that down. It is a finding.

## Your key has a budget

A full run of the bundled suite is 84 agent runs and 84 judge calls: roughly 350 to 450 model calls. The class lane is rate limited, so a full run takes several minutes. The kit waits out rate limits and takes that waiting time out of your latency numbers.

While you are wiring something up, use `--only` to run a few cases. For a row you report, run the whole suite, three times. The meter line at the end of every run says what it used.

## What is in the box

| | |
|---|---|
| `labs/my_agent.py` | **the seam**: the one file that connects the labs to your system |
| `labs/lab_0_baseline.py` … `lab_3_readout.py` | the pre-work, the two labs and the readout |
| `labs/_kit.py` | the plumbing: the client on the class proxy, `complete()` and `chat()` with the meter and the tracer, tiers and rates |
| `labs/_suite.py` | the frozen suite: load, freeze, run through the seam, score, summarise |
| `labs/_selftest.py` · `_canned.json` | the offline stand-in for the model that `--selftest` uses |
| `reference/` | Ami, the bundled agent: profile, memory, two planners, seven tools, a policy layer, retrieval, a chat page and a logs page |
| `levers/` | the four Lab 1 levers for Ami, as patches |
| `golden/` | Ami's frozen suite (28 cases), the judge's rubric, the canary list, ten sample complaints and ten example flywheel cases |
| `artefacts/` | the pages you fill in: eight layers, teardown, drift watch, readout |
| `docs/` | the seam, the levers, and tiers |
| `scripts/` | for whoever maintains the kit: every selftest in one go, and a check that the lever patches still apply |

Two trace files, on purpose. `traces.jsonl` is the kit's: one line per model call it made, including the judge's. `reference/state/trace.jsonl` is Ami's own: the record an agent keeps of itself.

## Getting updates

```bash
git pull
```

Run it before each session. Your own work lives in files the kit does not ship (`results/`, `baseline.txt`, `TEARDOWN.md`, `READOUT.md`, your golden folder), so a pull does not touch it.

## Stuck?

Read [`FAQ.md`](./FAQ.md) first. It covers the common errors. Then ask in your cohort room at [study.modernaipro.com](https://study.modernaipro.com).
