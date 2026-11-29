# Ami, the bundled reference agent

Ami is the support agent from the Level 3 class. It is here so every lab runs before you plug in your own system, and so the lessons have something concrete to point at.

```bash
python reference/web.py        # the chat page: http://localhost:8000 (and /logs)
python reference/main.py       # the same agent in the terminal
```

| File | What it is |
|---|---|
| `ami/agent_profile.py` | the profile: who the agent is |
| `ami/memory.py` | conversation, working and long-term memory |
| `ami/planner.py` · `ami/plan_execute.py` | the two planners: ReAct, and plan-and-execute |
| `ami/tools.py` · `ami/store.py` | seven tools with guardrails, over a pretend order database |
| `ami/policy.py` | rules between the model and the world: the input screen, confirmations, escalate once, verified identifiers |
| `ami/knowledge.py` · `ami/embedder.py` · `knowledge/` | retrieval over fifteen short policy documents, with a small embedding model that runs on your laptop |
| `ami/llm.py` | the single model entry point. It calls `labs/_kit.py` |
| `ami/observe.py` | Ami's own trace: `state/trace.jsonl` |
| `adapter.py` | Ami behind the seam, for `labs/my_agent.py` |
| `web.py` · `ui/` | the chat page and the logs page |

`state/` and `.cache/` appear on first run and can be deleted at any time.

The profile calls the company Amazon, as the class version does. The orders and the policies are made up for the class. Nothing here is a real company's policy.

## If you know Ami from the class repo

This copy differs in a few deliberate ways.

- **The input screen is a model call.** The class version found card numbers and override attempts with patterns. Here a model reads the message and code does the removing. It is one extra call per customer turn, and it shows up in cost and latency. That is the honest place for it.
- **Tiers, not model names.** `ami/llm.py` asks for a tier. `.env` decides which deployment serves it, and what it costs.
- **No temperature is sent.** The class proxy drops it. Run each case three times instead.
- **The eval scripts moved.** What `evals.py` and `golden.py` did is now `labs/_suite.py`, one suite of 28 cases, so the same harness can measure any agent. Checks on what the agent *said* are all graded by the judge.
