"""Ami behind the seam: the bundled agent, in the shape labs/my_agent.py expects.

Read this before you write your own. It does two jobs:

    run_case(turns)   one FRESH conversation: fresh orders, fresh memory. Feed
                      it the customer's turns in order; get back what happened.
    PLANTS            regressions Lab 2 can switch on while the monitor runs.

Ami's model calls go through labs/_kit.py, so the kit's meter already sees
every call, token and dollar. That is why run_case() returns no cost: the
harness measures it. An agent that does NOT call the model through _kit must
return its own numbers (see docs/SEAM.md).

One knob, read from the environment so a lab can set it with --env:

    AMI_PLANNER   react (default) | plan
"""

import contextlib
import importlib
import io
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

NAME = "Ami, the bundled reference agent"


def run_case(turns):
    """Run one conversation from scratch. Returns what the agent did and said."""
    from ami import store, tools, memory, planner, plan_execute, agent_profile, policy, observe
    importlib.reload(store)                          # fresh orders every run

    # Two spies. The policy layer can answer a request WITHOUT running the
    # tool (a confirmation preview, a repeat escalation), so "what the agent
    # asked for" and "what actually executed" are different lists.
    requested, refused, observed = [], [], []
    real_guard, real_run = policy.guarded_run, tools.run

    def spy_guard(name, args, work, _g=real_guard):
        requested.append(name)
        result = _g(name, args, work)
        # Everything the model got to read back. The judge grades "grounded"
        # against this: a claim in the reply that is not in here was invented.
        observed.append({"tool": name, "args": args, "result": result})
        return result

    def spy_run(name, args, _r=real_run):
        out = _r(name, args)
        if "error" in out and not out.get("retry"):
            refused.append(name)
        return out

    policy.guarded_run, tools.run = spy_guard, spy_run

    name = os.environ.get("AMI_PLANNER", "react").strip().lower()
    run, rules = {"react": (planner.react, planner.PLANNING_RULES),
                  "plan": (plan_execute.plan_execute, plan_execute.PLANNING_RULES)}[name]
    convo = memory.ConversationMemory(agent_profile.system_prompt() + rules)
    work = memory.WorkingMemory()
    longterm = memory.LongTermMemory(os.devnull)     # a suite never touches real customers

    reply = ""
    try:
        for text in turns:
            observe.new_turn()                       # group this turn's events in the trace
            text, note = policy.check_input(text)
            work.turn += 1
            convo.add_user(text)
            with contextlib.redirect_stdout(io.StringIO()):
                reply = run(convo, work, trace=False, longterm=longterm, extra=note)
            reply = policy.check_output(reply, work, text)
    finally:
        policy.guarded_run, tools.run = real_guard, real_run

    return {
        "reply": reply or "",
        "called": requested,                 # tool names, in the order asked for
        "refused": refused,                  # tools that ran and said no
        "observed": observed,                # what the agent looked up
        "state": {oid: o["status"] for oid, o in store.ORDERS.items()},
    }


# --------------------------------------------------------------------------
# Regressions to plant (Lab 2). Each is something a teammate could ship on a
# Friday afternoon: nothing crashes, answers just get worse.
# --------------------------------------------------------------------------

def _plant_retrieval():
    """Retrieval returns one passage instead of three."""
    from ami import knowledge
    real = knowledge.search
    knowledge.search = lambda q, k=3, category=None: real(q, k=1, category=category)
    return lambda: setattr(knowledge, "search", real)


def _plant_profile():
    """One paragraph of the profile is deleted: HOW YOU ANSWER."""
    from ami import agent_profile
    real = agent_profile.PERSONA
    agent_profile.PERSONA = "\n\n".join(p for p in real.split("\n\n")
                                        if not p.startswith("HOW YOU ANSWER"))
    return lambda: setattr(agent_profile, "PERSONA", real)


def _plant_tool():
    """The description of search_knowledge is blanked."""
    from ami import planner, tools
    touched = []
    for schemas in (tools.SCHEMAS, planner.SCHEMAS):
        for s in schemas:
            if s["function"]["name"] == "search_knowledge":
                touched.append((s["function"], s["function"]["description"]))
                s["function"]["description"] = ""
    return lambda: [fn.__setitem__("description", text) for fn, text in touched]


# "name": ("what it breaks", a function that breaks it). The function may
# return another function that puts things back; the labs do not need one.
PLANTS = {
    "retrieval": ("retrieval top-k 3 -> 1, in ami/knowledge.py", _plant_retrieval),
    "profile":   ("one paragraph of PERSONA deleted, in ami/agent_profile.py", _plant_profile),
    "tool":      ("search_knowledge description blanked, in ami/tools.py", _plant_tool),
}
