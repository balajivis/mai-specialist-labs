# Your agent, on the eight layers

One line each. "none" is an answer. It is usually the most useful one.
Do this before you take the baseline. The empty lines are what Level 4 is for.

```
L1 UI            :
L2 Graph         :
L3 Integrations  :
L4 Knowledge     :
L5 Memory        :
L6 HITL          :
L7 Eval          :
L8 Observability :
```

The questions each layer answers:

| Layer | The question you ask when something breaks |
|---|---|
| 1 UI | What does the user see? |
| 2 Graph | What runs, in what order? |
| 3 Integrations | What can it reach? |
| 4 Knowledge | Where do its facts come from? |
| 5 Memory | What does it remember? |
| 6 HITL | Who approves what? |
| 7 Eval | How do you know it is still good? |
| 8 Observability | What did every run cost, and how long did it take? |

The bundled agent, mapped, as an example:

```
L1 UI            : reference/web.py chat page, with a /logs page
L2 Graph         : ReAct loop in reference/ami/planner.py, step budget 6
L3 Integrations  : seven tools over a pretend order database
L4 Knowledge     : reference/knowledge/ — 48 chunks, top-k 3
L5 Memory        : conversation and working memory; long-term memory in a file
L6 HITL          : cancel and return need the customer's yes; escalate opens a ticket
L7 Eval          : golden/cases.json, 28 cases, run by hand
L8 Observability : reference/state/trace.jsonl, and traces.jsonl from the kit
```
