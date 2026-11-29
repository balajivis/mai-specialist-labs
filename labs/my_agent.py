# -*- coding: utf-8 -*-
"""THE SEAM. Every lab reaches the system under test through this one file.

As shipped it points at Ami, the bundled reference agent in reference/, so the
kit runs before you change anything. Level 4 hardens YOUR system, so the first
thing to do is make run_case() call your agent instead. docs/SEAM.md walks
through it; reference/adapter.py is a worked example.

The contract is one function:

    run_case(turns) -> dict

    turns    the user's messages for ONE conversation, in order. Start from a
             clean slate every time: fresh memory, fresh data. A run that can
             see the run before it is not a measurement.

    returns  "reply"     the final reply the user would read          (required)

             Evidence. Leave these out and the matching checks are skipped
             for cases that do not ask for them:
             "observed"  what the agent looked up: a list of
                         {"tool": ..., "args": ..., "result": ...}. The judge
                         grades "grounded" against it.
             "called"    tool names, in the order the agent asked for them
             "refused"   tools that ran and said no
             "state"     a dict the case can check, e.g. {"order-17": "cancelled"}

             Numbers. Leave these out if your agent calls the model through
             labs/_kit.py (complete() or chat()): the kit's meter already
             counted them. Otherwise report what you can:
             "llm_calls" "tokens_in" "tokens_out" "cached" "cost" (dollars)

Do not catch your agent's exceptions here. A crash is recorded as a failed run,
with the error, which is what you want to see.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reference"))
import adapter as _reference                                   # noqa: E402

# A name for your system. It is printed at the top of every run.
NAME = _reference.NAME


def run_case(turns: list[str]) -> dict:
    """One fresh conversation through your agent. Replace the body with yours."""
    return _reference.run_case(turns)


# Lab 2 plants a regression while the monitor is running. Each entry is
# "name": ("what it breaks, in a few words", a function that breaks it).
# The function takes no arguments and changes your running system in place:
# set a flag your agent reads, swap a prompt, shrink a top-k. It may return a
# function that puts things back.
PLANTS = _reference.PLANTS
