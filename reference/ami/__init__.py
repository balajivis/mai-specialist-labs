"""Ami, the reference agent, as a package. One module per element:

    agent_profile     PROFILE     who the agent is: the system prompt
    memory            MEMORY      conversation, working and long-term memory
    planner           PLANNING    the ReAct loop (agent.py is the no-planning baseline)
    plan_execute      PLANNING    the second planner, plan-and-execute
    tools, store      ACTION      seven tools with guardrails, over a pretend order database
    policy            POLICY      rules between the model and the world
    knowledge         KNOWLEDGE   the written rules in ../knowledge/, retrieved by
    embedder                      a small embedding model that runs on the laptop

    llm               the single model entry point (it calls labs/_kit.py)
    observe           the trace log every model and tool call writes to
    dashboard         the /logs page for web.py

The scripts that run it (main.py, web.py, adapter.py) live one folder up, next
to this package. Generated files go in ../state/ (sessions, trace, customer
records, feedback) and ../.cache/ (the vector index and the embedding model).
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent     # the reference/ folder
# Where generated state goes. AMI_STATE_DIR moves it (the selftest uses that).
STATE = Path(os.environ.get("AMI_STATE_DIR") or ROOT / "state")
