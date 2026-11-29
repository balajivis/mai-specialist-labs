# Tiers: what is real and what is simulated

The lessons route by **tier** (`small`, `medium`, `large`), never by model name. A tier is a decision about the task, and that stays true when models change. Which deployment serves a tier is configuration.

## The limit you start with

The class proxy serves **one model** and ignores the model a client asks for. So with the class key:

- every tier is answered by the same model
- routing cannot change quality
- a quality-per-dollar curve is flat by construction

This is not a reason to skip the routing step. It is a reason to be exact about what you measured.

## What the kit does on the class key

| Part | Real or simulated |
|---|---|
| The routing rule runs, and each call is tagged with the tier it asked for | real |
| Tokens, calls and latency | real |
| Cost | each call is priced at **its tier's rate**. The arithmetic is real. Whether a bigger model was actually used is not |
| Score | real, and it cannot differ between tiers, because one model answered |

So on the class key you can show that your routing rule sends the right calls to the right tier, and what that mix would cost at your rates. You cannot show that it holds the score. Say so in your table.

Every results file records whether the tiers were real (`"tier_models": true`). `lab_1_teardown.py curve` prints **FLAT BY CONSTRUCTION** when they were not.

## Practising on simulated numbers

```bash
python labs/lab_1_teardown.py curve --demo
```

This draws a curve from numbers that were **made up for this kit**. They are not measurements of any model. They have the shape the lesson describes: the small tier matches the large one on lookups and falls apart on judgement. Use them to practise finding the knee and placing a routing rule on it. Never report them.

## Measuring a real curve

If your own key reaches more than one deployment, name them in `.env`:

```
MODEL_SMALL=<a deployment name>
MODEL_MEDIUM=<a deployment name>
MODEL_LARGE=<a deployment name>
RATE_SMALL=<input>,<cached input>,<output>     # dollars per million tokens
RATE_MEDIUM=...
RATE_LARGE=...
```

Change `OPENAI_BASE_URL` and `OPENAI_API_KEY` to match that provider. Then run the suite once per tier and draw the curve:

```bash
python labs/lab_1_teardown.py run tier_small  --env FORCE_TIER=small
python labs/lab_1_teardown.py run tier_medium --env FORCE_TIER=medium
python labs/lab_1_teardown.py run tier_large  --env FORCE_TIER=large
python labs/lab_1_teardown.py curve
```

Or pair with someone who has such a key. The instructor also runs this step on the screen.

## The four settings

| Setting | What it does |
|---|---|
| `MODEL_SMALL` / `MEDIUM` / `LARGE` | which deployment serves each tier. Empty means the class model |
| `RATE_SMALL` / `MEDIUM` / `LARGE` | what a million tokens cost you: `input,cached,output`. Empty means the kit's placeholder numbers |
| `DEFAULT_TIER` | the tier of a call nobody routed. Default `small`, because the class model is a small one |
| `FORCE_TIER` | pins every call in a run to one tier, whatever the routing rule says. For the curve. The judge is never forced |

The judge has its own: `--judge-tier` on any lab. A judge on a stronger tier usually agrees with people more, and costs more per request. Record both numbers.

## Why lever 4 can make your table worse

Routing saves money against a habit of sending everything to the large tier. If your baseline already runs everything on `small`, sending policy answers to `medium` and state changes to `large` can only cost more. That is the correct result, and the question becomes whether the score it buys is worth it. On the class key you cannot answer that. With real tiers you can.

If your real starting point is "everything on large", set `DEFAULT_TIER=large` and take the baseline again before you route.
