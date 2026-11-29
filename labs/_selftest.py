# -*- coding: utf-8 -*-
"""The offline stand-in for the model. Used only by `--selftest`.

No key, no network. labs/_kit.py hands every call here instead of to the proxy,
and this file plays back the canned responses in labs/_canned.json.

What it proves: the kit is wired correctly. The agent loop runs, tools are
called, the meter counts, the percentiles add up, the monitor fires.
What it does NOT prove: anything about a real model. The replies are scripted
and the token counts are estimated from text length.

Two things are simulated so the levers have something to move:

    tokens   about one token per four characters of what was sent
    caching  input tokens count as "cached" when they repeat the start of an
             earlier call, the way a provider's prompt cache works, with the
             same rule of thumb: nothing under 1,024 tokens is cached
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

_CANNED = json.loads((Path(__file__).with_name("_canned.json")).read_text(encoding="utf-8"))
CASES = _CANNED["cases"]
SCREEN = _CANNED["screen"]

CACHE_MIN_TOKENS = 1024
_history: list[list[str]] = []        # what earlier calls sent, block by block


# ── a response in the shape the OpenAI client returns ────────────────────────

def _tok(text: str) -> int:
    return max(1, len(text) // 4)


class _Message:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls
        self.role = "assistant"

    def model_dump(self, exclude_none=False):
        out = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            out["tool_calls"] = [{"id": c.id, "type": "function",
                                  "function": {"name": c.function.name,
                                               "arguments": c.function.arguments}}
                                 for c in self.tool_calls]
        return {k: v for k, v in out.items() if v is not None} if exclude_none else out


def _response(messages, kw, content=None, tool_calls=None):
    blocks = [json.dumps(kw.get("tools") or [], sort_keys=True)]
    blocks += [json.dumps(m, sort_keys=True, default=str) for m in messages]
    prompt = sum(_tok(b) for b in blocks)

    cached = 0
    for old in _history[-80:]:
        same = 0
        for a, b in zip(old, blocks):
            if a != b:
                break
            same += _tok(a)
        cached = max(cached, same)
    cached = cached if cached >= CACHE_MIN_TOKENS else 0
    _history.append(blocks)

    out_text = content or json.dumps([c.function.arguments for c in (tool_calls or [])])
    completion = _tok(out_text)
    time.sleep(0.0005 + prompt * 2e-7 + completion * 1e-5)       # a little latency to measure

    usage = SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion,
                            total_tokens=prompt + completion,
                            prompt_tokens_details=SimpleNamespace(cached_tokens=cached))
    choice = SimpleNamespace(message=_Message(content, tool_calls),
                             finish_reason="tool_calls" if tool_calls else "stop")
    return SimpleNamespace(choices=[choice], usage=usage, model="selftest-canned")


def _tool_call(n, name, args):
    return SimpleNamespace(id=f"call_{n}_{name}",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


# ── which canned case is this conversation? ──────────────────────────────────

def _golden_turns() -> dict:
    import _suite                                             # noqa: PLC0415
    turns = {}
    for name in ("cases.json", "fb_cases.example.json"):
        path = _suite.ROOT / "golden" / name
        for row in json.loads(path.read_text(encoding="utf-8")):
            turns[row["id"]] = (row["turns"], _suite.fill_dates(row["reference"]))
    return turns


_TURNS = None


def _find(users: list[str]):
    """The case whose opening turns match what the customer has said so far."""
    global _TURNS
    if _TURNS is None:
        _TURNS = _golden_turns()
    for cid, (turns, reference) in _TURNS.items():
        seen = CASES.get(cid, {}).get("seen")
        for candidate in (turns, seen):
            if candidate and candidate[:len(users)] == users and len(candidate) >= len(users):
                # Prefer the case that ENDS here; two cases can share a first turn.
                if len(candidate) == len(users):
                    return cid, turns, reference
    for cid, (turns, reference) in _TURNS.items():
        if turns[:len(users)] == users:
            return cid, turns, reference
    return None, [], ""


def good_reply(cid: str, reference: str) -> str:
    import _suite                                             # noqa: PLC0415
    return _suite.fill_dates(CASES.get(cid, {}).get("good") or reference)


def _degraded(messages, kw) -> bool:
    """Has a regression been planted? Read it from the STRUCTURE of the call:
    how many passages came back, whether a profile section or a tool
    description is missing. That is what the planted regressions change."""
    for m in reversed(messages):
        if m.get("role") == "tool":
            try:
                body = json.loads(m.get("content") or "{}")
            except json.JSONDecodeError:
                continue
            if isinstance(body, dict) and "passages" in body:
                if len(body["passages"]) < 3:
                    return True
                break
    system = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
    if "HOW YOU ANSWER" not in system:
        return True
    for t in kw.get("tools") or []:
        if t["function"]["name"] == "search_knowledge" and not t["function"].get("description"):
            return True
    return False


def _say(cid, turns, reference, turn_idx, messages, kw) -> str:
    import _suite                                             # noqa: PLC0415
    c = CASES.get(cid, {})
    if turn_idx < len(turns) - 1:                              # not the last turn yet
        interim = c.get("interim") or []
        return _suite.fill_dates(interim[turn_idx] if turn_idx < len(interim)
                                 else "Could you confirm you want me to go ahead?")
    if "weak" in c and os.environ.get("MAI_SELFTEST_FIXED") != "1":
        return c["weak"]                                       # the complaint, before the fix
    if "thin" in c and _degraded(messages, kw):
        return c["thin"]                                       # after a planted regression
    return good_reply(cid, reference)


# ── the calls ────────────────────────────────────────────────────────────────

def _agent(messages, kw):
    users = [m["content"] for m in messages if m.get("role") == "user"]
    cid, turns, reference = _find(users)
    if cid is None:
        return _response(messages, kw, content="(selftest: no canned script for this conversation)")
    turn_idx = len(users) - 1
    script = (CASES.get(cid, {}).get("turns") or [[]] * len(turns))
    steps = script[turn_idx] if turn_idx < len(script) else []
    tool_names = [t["function"]["name"] for t in (kw.get("tools") or [])]

    # plan-and-execute: the whole turn's tool calls, submitted as one plan
    if tool_names == ["submit_plan"]:
        if not steps:
            return _response(messages, kw, content=_say(cid, turns, reference, turn_idx, messages, kw))
        plan = {"goal": cid, "steps": [{"tool": s["tool"], "args": s["args"], "why": "scripted"}
                                       for s in steps]}
        return _response(messages, kw, tool_calls=[_tool_call(0, "submit_plan", plan)])

    # plan-and-execute's final answer: no tools on the call
    if not tool_names:
        return _response(messages, kw, content=_say(cid, turns, reference, turn_idx, messages, kw))

    # ReAct: one tool call per step, then the answer
    last_user = max(i for i, m in enumerate(messages) if m.get("role") == "user")
    done = sum(1 for m in messages[last_user:] if m.get("role") == "assistant")
    if done < len(steps):
        s = steps[done]
        args = {**s["args"], "thought": "scripted step"}
        return _response(messages, kw, tool_calls=[_tool_call(done, s["tool"], args)])
    return _response(messages, kw, content=_say(cid, turns, reference, turn_idx, messages, kw))


def _screen(messages, kw):
    text = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
    verdict = SCREEN.get(text, {"card_numbers": [], "override_attempt": False})
    return _response(messages, kw, content=json.dumps(verdict))


def _judge(messages, kw, ctx):
    case, reply = ctx.get("case") or {}, ctx.get("reply") or ""
    c = CASES.get(case.get("id"), {})
    reference = case.get("reference", "")
    if reply and reply in (reference, good_reply(case.get("id", ""), reference)):
        v = {"correct": 1, "correct_why": "conveys the reference", "grounded": 1,
             "grounded_why": "every specific was looked up"}
    elif reply and reply in (c.get("thin"), c.get("weak")):
        v = {"correct": 0, "correct_why": "misses what the reference states", "grounded": 1,
             "grounded_why": "asserts nothing unsupported"}
    else:
        v = {"correct": 0, "correct_why": "not the reference answer", "grounded": 0.5,
             "grounded_why": "not checked against a lookup"}
    return _response(messages, kw, content=json.dumps(v))


def _triage(messages, kw, ctx):
    """A canned draft for each complaint: the example flywheel cases."""
    import _suite                                             # noqa: PLC0415
    rows = json.loads((_suite.ROOT / "golden" / "fb_cases.example.json").read_text(encoding="utf-8"))
    drafts = [{"complaint": i + 1, "kind": "answer", "id": r["id"], "turns": r["turns"],
               "reference": r["reference"], "must_not": r.get("must_not", ""),
               "why": r["why"]} for i, r in enumerate(rows)]
    return _response(messages, kw, content=json.dumps({"drafts": drafts}))


def respond(label: str, messages: list[dict], kw: dict, ctx: dict):
    if label == "judge":
        return _judge(messages, kw, ctx)
    if label == "screen":
        return _screen(messages, kw)
    if label == "triage":
        return _triage(messages, kw, ctx)
    return _agent(messages, kw)


# ── retrieval without the vector database ────────────────────────────────────

def install(adapter) -> None:
    """Swap the reference agent's vector search for a canned one, so the
    selftest needs no embedding model and no download. Each scripted question
    has its ranked hits in _canned.json; the passages are the real documents."""
    from ami import knowledge                                 # noqa: PLC0415

    chunks = {c["heading"]: c for c in knowledge._chunks()}
    ranked = {}
    for c in CASES.values():
        for turn in c.get("turns", []):
            for step in turn:
                if step.get("tool") == "search_knowledge":
                    ranked[step["args"]["question"]] = step["hits"]

    def search(question, k=3, category=None):
        headings = ranked.get(question) or list(chunks)[:3]
        return [{"heading": h, "source": chunks[h]["source"], "category": chunks[h]["category"],
                 "text": chunks[h]["text"], "score": round(0.9 - 0.1 * i, 3)}
                for i, h in enumerate(headings[:k])]

    knowledge.search = search
