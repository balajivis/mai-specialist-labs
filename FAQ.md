# FAQ — Level 4 labs

**401, and the key looks right.** The key and the base URL travel together. A `mai_` key needs `OPENAI_BASE_URL` set to the class proxy. A personal key from another provider needs that line changed or removed. Both mixed combinations return a 401 that looks exactly like a bad key.

**"This key's budget is used up."** Waiting will not help, so the kit stops instead of retrying. Your practice key is in your welcome email; replace it on the Practice page at study.modernaipro.com/practice. Then spend it carefully: use `--only` while you are wiring things up, and the full suite for rows you report.

**The run sits there saying "rate limit, waiting".** The class lane is shared and rate limited. The kit waits and retries. That waiting time is taken out of your latency numbers, so it does not pollute p50 or p95.

**"The golden set changed since it was frozen."** On purpose. A lever that only passes after the suite was edited did not pass. If you changed a case by accident, put it back. If a case was wrong and you fixed it deliberately, run `python labs/lab_0_baseline.py --refreeze "why"` and take the baseline again. Old numbers do not carry over to a new suite.

**"…is not frozen yet."** Run `python labs/lab_0_baseline.py --freeze` once, and commit `golden/frozen.json`.

**Cost shows "PLACEHOLDER rates".** The kit ships no prices. Put what a million tokens cost you in `RATE_SMALL`, `RATE_MEDIUM` and `RATE_LARGE` in `.env`, as `input,cached,output`. Until then the ratios are right and the cents are not yours.

**Cost shows "n/a".** Your agent did not call the model through `labs/_kit.py`, and `run_case()` returned no token counts, so there was nothing to price. `docs/SEAM.md` shows three ways to fix it.

**The quality-per-dollar curve is flat.** On the class key it has to be. One model answers every tier. Use `curve --demo` to practise on simulated numbers, or set `MODEL_SMALL`, `MODEL_MEDIUM` and `MODEL_LARGE` to deployments your own key can reach. See `docs/TIERS.md`.

**Tier routing made my run more expensive.** If your baseline runs everything on the small tier, routing some calls to medium and large can only cost more. Routing saves money against a habit of putting everything on the large tier. Set `DEFAULT_TIER=large` in `.env` if that is your real starting point, and take the baseline again.

**`git apply levers/…patch` says the patch does not apply.** You have already edited that part of the file, or applied the patch once. Open the patch: it is short and readable. Make the edit by hand. `git apply -R levers/…patch` takes an applied patch back out.

**The clean monitor run alerts.** Your threshold is inside the noise. The agent is not deterministic. Widen `--window` or `--drop` until a clean 40-request run is quiet, and write down what you chose.

**The planted run never alerts.** That is a finding, not a failure. Report the regression your monitor missed, then try a larger window of traffic, a tighter threshold, or a different plant.

**`ModuleNotFoundError: chromadb`, or it will not install.** Re-run `pip install -r requirements.txt` inside the activated venv. If the install itself fails, your Python may be newer than chromadb's published builds: make the venv with an earlier Python 3 release. `--selftest` works without chromadb.

**The first question about a policy is slow.** The bundled agent downloads a small embedding model once and builds its index. Both land in `reference/.cache/`, which you can delete at any time.

**The selftest numbers are tiny.** They are meant to be. The selftest plays back canned replies, estimates tokens from text length and simulates caching. It checks the wiring. It is not a forecast.

**`VAR=value python …` does not work on Windows.** Use the kit's own flag instead: `python labs/lab_1_teardown.py run lever3b_plan --env AMI_PLANNER=plan`. It works on every shell.

**Where do complaints come from?** The bundled agent's chat page has a "Was that answer wrong?" box. It writes `reference/state/feedback.jsonl`, and `flywheel triage` reads that file when it exists. Otherwise it uses the ten sample complaints in `golden/complaints.jsonl`. Those samples were written for this kit. They are not real user feedback.

**Should I commit `results/`?** Yes: the `.json` files are your evidence. Commit the baseline before you change anything. The kit never ships files there, so `git pull` does not touch them.

**I plugged in my own agent and `--selftest` still runs Ami.** Correct. The selftest always uses the bundled agent and the bundled golden set, because the canned replies were written for them.
