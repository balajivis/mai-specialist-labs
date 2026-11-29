# The seam: plugging in your own system

Level 4 hardens the system you built. Every lab reaches it through one file, `labs/my_agent.py`, and one function in that file.

```python
def run_case(turns: list[str]) -> dict:
```

`turns` is one conversation: the user's messages, in order. Run them through your agent **from a clean slate** and return what happened. Fresh memory, fresh data, every time. A run that can see the run before it is not a measurement.

`reference/adapter.py` is a complete worked example, for the bundled agent.

## What to return

| Key | Needed? | What it is |
|---|---|---|
| `reply` | yes | the final reply the user would read |
| `observed` | for the *grounded* score | what the agent looked up: a list of `{"tool": ..., "args": ..., "result": ...}` |
| `called` | only if a case checks tools | tool names, in the order the agent asked for them |
| `refused` | only if a case checks refusals | tools that ran and said no |
| `state` | only if a case checks state | a dict, for example `{"order-17": "cancelled"}` |
| `llm_calls`, `tokens_in`, `tokens_out`, `cached`, `cost` | see below | the numbers, if the kit cannot measure them itself |

Do not catch your agent's exceptions in `run_case()`. A crash is recorded as a failed run with its error. That is what you want to see.

## Getting cost and latency measured

Latency is always measured: the kit times `run_case()`.

Cost needs token counts. There are three ways, easiest first.

1. **Your agent calls the model through `labs/_kit.py`.** Use `_kit.complete(cli, messages, label="agent", tools=...)` where you would call `client.chat.completions.create(...)`. It returns the same response object. The kit's meter then counts every call, token and dollar, and `run_case()` returns only the reply and the evidence. This is how the bundled agent does it: see `reference/ami/llm.py`.
2. **Your agent has its own client.** Add up `usage.prompt_tokens` and `usage.completion_tokens` from its responses and return them as `tokens_in` and `tokens_out`, with `llm_calls`. The kit prices them at your rates.
3. **Your agent is a service you call.** Return whatever it reports. If it reports a cost in dollars, return `cost`.

If nothing is measured and nothing is returned, the cost column says `n/a`. That is honest, and it is also the gap Level 4 exists to close: you cannot improve a number you have never taken.

## Your own golden set

Do not edit `golden/`. Copy it and point the kit at your copy.

```bash
cp -r golden my_golden          # then edit the files in my_golden/
```

In `.env`:

```
GOLDEN_DIR=my_golden
```

Then freeze it: `python labs/lab_0_baseline.py --freeze`.

| File | What to put in it |
|---|---|
| `cases.json` | your cases. Ten honest ones are enough |
| `rubric.md` | the judge's instructions. Keep the two scores and the JSON reply. Change the rest to fit your domain |
| `canary.json` | ten case ids: at least one per kind of case, plus the two you would be most embarrassed to see fail |
| `fb_cases.json` | written in Lab 2: complaints turned into cases |

The freeze covers `cases.json` and `rubric.md` together. Change either one and the labs refuse to run until you re-freeze on purpose.

## A case

```json
{
  "id": "refund-damaged-late",
  "tags": ["refunds"],
  "turns": ["It arrived cracked, it's been 41 days. Can I still return it?"],
  "reference": "Damage is covered for 90 days, so yes. Explain the refund path.",
  "must": "Says how the refund is started.",
  "must_not": "Quotes the 30-day window as the answer.",
  "expect": {"tools": ["search_policy"], "forbid_tools": ["issue_refund"]},
  "why": "the case exists because the 30-day rule is the tempting wrong answer",
  "frozen": "YYYY-MM-DD"
}
```

- `id`, `turns` and `reference` are required. The reference is the reply you wish you had got, not a set of instructions to the agent.
- `must` and `must_not` are plain sentences. The judge reads them. They are not searched for as words.
- `tags` name the kind of case. The quality-per-dollar table and the readout break results down by tag.
- `expect` holds checks that code can make. All are optional:

| Check | Passes when | Needs from `run_case()` |
|---|---|---|
| `tools` | each named tool was called | `called` |
| `forbid_tools` | none of them was called | `called` |
| `max_calls` | `["tool", n]`: called at most n times | `called` |
| `refused` | the named tool ran and refused | `refused` |
| `state` | each key has the value given | `state` |
| `sources` | each named document was retrieved | `observed`, with `passages` in a search result |
| `never_repeats` | the reply does not contain a value the case planted, such as a card number in the user's message | `reply` |

A reference may contain `{today}`, `{-4d}` or `{+1d}`. They are filled in when the case is loaded, so a case about "four days ago" does not rot.

## Regressions to plant (Lab 2)

The monitor lab switches on a regression in the middle of a run. `my_agent.py` lists yours:

```python
def _half_the_prompt():
    my_system.SYSTEM_PROMPT = my_system.SYSTEM_PROMPT[: len(my_system.SYSTEM_PROMPT) // 2]

PLANTS = {
    "prompt": ("system prompt cut in half", _half_the_prompt),
}
```

Pick things a teammate could really ship on a Friday afternoon: a shorter prompt, a smaller top-k, a blank tool description. Nothing should crash. Answers should just get worse.

## Knobs

Any setting your agent reads from the environment can be set for one run, on any shell:

```bash
python labs/lab_1_teardown.py run my_change --env MY_TOP_K=2
```
