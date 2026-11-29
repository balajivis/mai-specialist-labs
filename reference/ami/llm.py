"""The single place where Ami talks to the model.

Every call goes through labs/_kit.py: the OpenAI client pointed at the class
proxy, metered, priced and traced there. This file adds one thing, Ami's own
trace line in state/trace.jsonl, so the agent has a record of itself.

No model name appears here. A call asks for a TIER and .env decides which
deployment serves it. On the class key every tier is the same model.
"""

import sys

from ami import ROOT
from ami import observe

sys.path.insert(0, str(ROOT.parent / "labs"))
import _kit                                              # noqa: E402

MODEL = _kit.MODEL

_client = None


def _cli():
    global _client
    if _client is None:
        _client = _kit.client(strict=False)     # a missing key is an error to show, not an exit
    return _client


def complete(messages, tools=None, label="agent", **kw):
    """One model call, timed and logged. Everything goes through here."""
    if tools:
        kw["tools"] = tools

    t = observe.timer().__enter__()
    try:
        response = _kit.complete(_cli(), messages, label=label, **kw)
    except Exception as e:
        t.__exit__()
        observe.log("llm", label=label, ms=t.ms, error=f"{type(e).__name__}: {e}")
        raise

    call = _kit.meter.last          # what the kit measured for this call
    message = response.choices[0].message
    # Input and output are billed at different rates, so record them apart.
    observe.log("llm",
                label=label,
                tier=call["tier"],
                model=call["model"],
                ms=call["ms"],
                messages=len(messages),
                tokens=call["tokens_in"] + call["tokens_out"],
                tokens_in=call["tokens_in"],
                tokens_out=call["tokens_out"],
                cached=call["cached"],
                cost=call["cost"],
                served_by=call["served_by"],
                finish=response.choices[0].finish_reason,
                tool_calls=len(message.tool_calls or []))
    return response


def chat(messages, label="agent", **kw):
    """Send a list of {"role", "content"} messages, get back the reply text."""
    return complete(messages, label=label, **kw).choices[0].message.content
