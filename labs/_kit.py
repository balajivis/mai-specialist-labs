# -*- coding: utf-8 -*-
"""Shared plumbing for the Level 4 kit. Small and readable on purpose: open it.

It is the same plumbing as the earlier kits, with the three things Level 4
needs added: tiers, a price on every call, and a meter you can open a window on.

    client()     an OpenAI client pointed at the class proxy (your .env)
    complete()   ONE model call: metered, priced, traced. Returns the full response
    chat()       the same call, returning just the reply text
    meter        running tally. `with meter.window() as w:` measures one agent run
    trace()      one JSON line per call in traces.jsonl

Tiers, never model names. A call asks for `small`, `medium` or `large`. Which
deployment serves a tier is your .env's job (MODEL_SMALL, MODEL_MEDIUM,
MODEL_LARGE). Unset, every tier is the class model: the class proxy serves ONE
model and ignores the model a client asks for. docs/TIERS.md says what that
means for the routing step.

Prices are not in this file either. RATE_SMALL / RATE_MEDIUM / RATE_LARGE in
your .env hold what a million tokens cost YOU. Until you set them the kit uses
round placeholder numbers and says so on every report.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

console = Console()
say = console.print


def rule(title: str) -> None:
    say(Rule(f"[bold]{title}[/bold]", style="yellow"))


def banner(course_line: str, title: str) -> None:
    say(Panel.fit(f"[bold]{course_line}[/bold]\n{title}", border_style="yellow"))


# ── selftest: the offline stand-in ───────────────────────────────────────────
# `--selftest` on any lab sets MAI_SELFTEST=1. No key is read and no network
# call is made: complete() hands the call to labs/_selftest.py, which plays
# back canned responses. It proves the kit's wiring, never a model's quality.

def selftest_on() -> bool:
    return os.environ.get("MAI_SELFTEST") == "1"


# ── env + client ─────────────────────────────────────────────────────────────

PROXY = "https://learn.modernaipro.com/api/llm/v1"


class NoKey(RuntimeError):
    """There is no practice key in .env."""


def client(strict: bool = True):
    """Load .env and return a client on the class proxy. Fails with the fix, not a trace.

    MAI_API_KEY is accepted as an alias, because the Practice page uses that name.
    strict=False raises NoKey instead of exiting, for a long-running page that
    should show the problem rather than stop."""
    if selftest_on():
        return None
    from openai import OpenAI
    key = (os.environ.get("OPENAI_API_KEY", "") or os.environ.get("MAI_API_KEY", "")).strip()
    if not key or key.startswith("paste-your"):
        if not strict:
            raise NoKey("no practice key in .env. Copy .env.example to .env and paste your "
                        "key into OPENAI_API_KEY.")
        say(
            "\n[red]No key found.[/red] Copy .env.example to .env and paste your practice key\n"
            "  into OPENAI_API_KEY. Your practice key is in your welcome email; replace it on\n"
            "  the Practice page at [bold]study.modernaipro.com/practice[/bold].\n"
            "  To check the kit without a key, add [bold]--selftest[/bold] to any lab.\n"
        )
        sys.exit(1)
    os.environ["OPENAI_API_KEY"] = key  # the SDK reads this one
    if not os.environ.get("OPENAI_BASE_URL", "").strip():
        os.environ["OPENAI_BASE_URL"] = PROXY
        say("[dim](no OPENAI_BASE_URL in .env, defaulting to the class proxy)[/dim]")
    # max_retries=0: the client must not retry on its own. A retry it hides is
    # latency and money nobody can see. complete() below does the retrying, and
    # writes down every wait.
    return OpenAI(max_retries=0)


# ── tiers ────────────────────────────────────────────────────────────────────

MODEL = "mai"  # the proxy picks the class model; this value is ignored by design
TIERS = ("small", "medium", "large")


def default_tier() -> str:
    """The tier a call gets when nobody routed it. The class model is a small one."""
    tier = os.environ.get("DEFAULT_TIER", "small").strip().lower()
    return tier if tier in TIERS else "small"


def model_for(tier: str) -> str:
    """Tier -> deployment name, from .env. Unset means the class alias."""
    return os.environ.get(f"MODEL_{tier.upper()}", "").strip() or MODEL


def tiers_are_real() -> bool:
    """True only if .env maps the tiers to at least two different deployments.
    On the class key this is False: every tier is the same model."""
    return len({model_for(t) for t in TIERS}) > 1


# ── prices ───────────────────────────────────────────────────────────────────
# Dollars per MILLION tokens: (input, cached input, output). These are round
# PLACEHOLDERS, not any provider's price list. They exist so the arithmetic has
# something to multiply. Put your own in .env:   RATE_SMALL=0.25,0.025,1.50

PLACEHOLDER_RATES = {
    "small":  (0.25, 0.025, 1.50),
    "medium": (2.50, 0.25, 15.00),
    "large":  (5.00, 0.50, 30.00),
}


def rates(tier: str) -> tuple[float, float, float]:
    raw = os.environ.get(f"RATE_{tier.upper()}", "").strip()
    if raw:
        try:
            parts = [float(x) for x in raw.split(",")]
            if len(parts) == 3:
                return parts[0], parts[1], parts[2]
        except ValueError:
            pass
        say(f"[yellow]RATE_{tier.upper()} should be three numbers: input,cached,output. "
            f"Using the placeholder.[/yellow]")
    return PLACEHOLDER_RATES.get(tier, PLACEHOLDER_RATES["small"])


def rates_are_yours() -> bool:
    return all(os.environ.get(f"RATE_{t.upper()}", "").strip() for t in TIERS)


def price(tokens_in: int = 0, tokens_out: int = 0, cached: int = 0, tier: str = "small") -> float:
    """Dollars for one call. Cached input is billed at the cheaper rate."""
    rate_in, rate_cached, rate_out = rates(tier)
    fresh = max(0, (tokens_in or 0) - (cached or 0))
    return (fresh * rate_in + (cached or 0) * rate_cached + (tokens_out or 0) * rate_out) / 1_000_000


# ── the meter ────────────────────────────────────────────────────────────────

@dataclass
class Tally:
    """What a stretch of work cost. The session has one; every window has one."""
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cached: int = 0
    cost: float = 0.0
    waited_ms: int = 0                 # time spent waiting out rate limits
    by_label: dict = field(default_factory=dict)
    tiers: dict = field(default_factory=dict)

    def add(self, label, tier, tokens_in, tokens_out, cached, cost) -> None:
        self.calls += 1
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cached += cached
        self.cost += cost
        row = self.by_label.setdefault(label, [0, 0])
        row[0] += 1
        row[1] += tokens_in + tokens_out
        self.tiers[tier] = self.tiers.get(tier, 0) + 1

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


class Meter(Tally):
    """Running cost awareness. complete() feeds it; print it any time."""

    def __init__(self):
        super().__init__()
        self.retries = 0               # calls sent twice after a dropped connection or a 5xx
        self._open: list[Tally] = []
        self.last: dict = {}           # the most recent call, for a caller's own log

    @contextmanager
    def window(self):
        """Measure one stretch of work: `with meter.window() as w:` then read w."""
        w = Tally()
        self._open.append(w)
        try:
            yield w
        finally:
            self._open.remove(w)

    def record(self, label, tier, tokens_in, tokens_out, cached, cost) -> None:
        for t in [self, *self._open]:
            t.add(label, tier, tokens_in, tokens_out, cached, cost)

    def waited(self, ms: int) -> None:
        for t in [self, *self._open]:
            t.waited_ms += ms

    def show(self) -> None:
        parts = " · ".join(f"{k} ×{v[0]} ({v[1]:,} tok)" for k, v in self.by_label.items())
        extra = f" · {self.retries} retried" if self.retries else ""
        say(f"[dim]meter: {self.calls} calls · {self.total_tokens:,} tokens · "
            f"${self.cost:.4f}{extra} · {parts}[/dim]")


meter = Meter()


# ── the trace: one JSON line per call ────────────────────────────────────────
# The meter answers "what did this cost?". A trace answers what you get asked
# after something goes wrong: which call was slow, what did we send, what came
# back. One line per call, append-only, so a crash never corrupts it.
#
#   file   traces.jsonl in the kit folder (MAI_TRACE_FILE moves it)
#   off    MAI_TRACE=0

SESSION_ID = uuid.uuid4().hex[:8]   # groups the calls of one process run
_PREVIEW = 300                      # characters of text kept per message


def _clip(text) -> str:
    text = (text if isinstance(text, str) else json.dumps(text, default=str) if text else "")
    text = text.replace("\n", " ").strip()
    return text if len(text) <= _PREVIEW else text[:_PREVIEW] + "…"


def trace(record: dict) -> None:
    """Append one JSON object to the trace file. Never raises."""
    if os.environ.get("MAI_TRACE", "1") == "0":
        return
    try:
        path = Path(os.environ.get("MAI_TRACE_FILE") or ROOT / "traces.jsonl")
        record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "session": SESSION_ID, **record}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except Exception:  # noqa: BLE001 — a full disk must not kill the lab
        pass


# ── the call ─────────────────────────────────────────────────────────────────

class QuotaExhausted(RuntimeError):
    """The key's budget is used up. Waiting will not help, so nothing retries it."""


RATE_LIMIT_TRIES = 6


def _error_type(e: Exception) -> str:
    """The provider's own error code, read from the error body. Not a guess from prose."""
    body = getattr(e, "body", None)
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        return str(inner.get("type") or inner.get("code") or "")
    return ""


def complete(cli, messages: list[dict], label: str = "call", tier: str | None = None,
             ctx: dict | None = None, **kw):
    """One metered, priced, traced model call. Returns the provider's response.

    label   what the call is for ("agent", "judge", "screen"). It groups the meter.
    tier    small | medium | large. Decides the deployment (from .env) and the rate.
            FORCE_TIER in the environment overrides it for every call but the
            judge's. That is how one run is pinned to one tier for the curve.
    ctx     read only by the offline stand-in; a live call never sees it.
    kw      passes through: tools, response_format, max_tokens ...

    No temperature is sent. The class proxy drops it, and some deployments
    reject it. Run each case three times instead of trusting one.

    A rate limit is a queue to join, not an error to report: the call waits and
    retries, and the wait is recorded so it can be taken OUT of your latency."""
    tier = tier if tier in TIERS else default_tier()
    forced = os.environ.get("FORCE_TIER", "").strip().lower()
    if forced in TIERS and label != "judge":       # the judge stays where it is
        tier = forced
    model = kw.pop("model", None) or model_for(tier)
    started = time.perf_counter()
    waited = 0.0
    resp = None
    for attempt in range(RATE_LIMIT_TRIES):
        try:
            if selftest_on():
                import _selftest                                   # noqa: PLC0415
                resp = _selftest.respond(label, messages, kw, ctx or {})
            else:
                resp = cli.chat.completions.create(model=model, messages=messages, **kw)
            break
        except Exception as e:  # noqa: BLE001
            kind = _error_type(e)
            is_429 = getattr(e, "status_code", None) == 429
            if is_429 and kind == "insufficient_quota":
                trace({"label": label, "tier": tier, "ok": False, "error": "key budget used up"})
                raise QuotaExhausted(
                    "This key's budget is used up. Your practice key is in your welcome "
                    "email; replace it on the Practice page at study.modernaipro.com/practice."
                ) from e
            if is_429 and attempt < RATE_LIMIT_TRIES - 1:
                wait = 2 ** (attempt + 1)          # 2, 4, 8, 16, 32 seconds
                say(f"[dim](rate limit, waiting {wait}s. The class lane is shared.)[/dim]")
                time.sleep(wait)
                waited += wait
                meter.waited(wait * 1000)
                continue
            status = getattr(e, "status_code", None)
            transient = (status is not None and status >= 500) or type(e).__name__ in (
                "APIConnectionError", "APITimeoutError")
            if transient and attempt == 0:
                # One retry for a dropped connection or a 5xx. This wait STAYS in
                # your latency: a retry is a real cost of running the system.
                meter.retries += 1
                time.sleep(1)
                continue
            ms = round((time.perf_counter() - started - waited) * 1000)
            trace({"label": label, "tier": tier, "model": model, "ok": False, "latency_ms": ms,
                   "error": f"{type(e).__name__}: {e}"})
            raise

    ms = round((time.perf_counter() - started - waited) * 1000)
    usage = getattr(resp, "usage", None)
    tokens_in = getattr(usage, "prompt_tokens", 0) or 0
    tokens_out = getattr(usage, "completion_tokens", 0) or 0
    details = getattr(usage, "prompt_tokens_details", None)
    cached = getattr(details, "cached_tokens", 0) or 0
    cost = price(tokens_in, tokens_out, cached, tier)
    meter.record(label, tier, tokens_in, tokens_out, cached, cost)

    message = resp.choices[0].message
    meter.last = {"label": label, "tier": tier, "model": model, "ms": ms,
                  "tokens_in": tokens_in, "tokens_out": tokens_out, "cached": cached,
                  "cost": cost, "served_by": getattr(resp, "model", None)}
    trace({
        "label": label, "tier": tier, "model": model,
        "served_by": getattr(resp, "model", None),
        "latency_ms": ms, "waited_ms": round(waited * 1000), "ok": True, "error": None,
        "prompt_tokens": tokens_in, "completion_tokens": tokens_out, "cached_tokens": cached,
        "cost": round(cost, 8),
        "tool_calls": len(getattr(message, "tool_calls", None) or []),
        "params": {k: (len(v) if k == "tools" else v) for k, v in kw.items()},
        "messages": [{"role": m.get("role"), "content": _clip(m.get("content"))}
                     for m in messages],
        "output": _clip(getattr(message, "content", "") or ""),
    })
    return resp


def chat(cli, messages: list[dict], label: str = "chat", **kw) -> str:
    """One metered, traced chat call. Returns the reply text."""
    resp = complete(cli, messages, label=label, **kw)
    return (resp.choices[0].message.content or "").strip()


def parse_json(text: str) -> dict:
    """The model was asked for JSON. Take what is between the first { and the last }."""
    text = text or ""
    try:
        out = json.loads(text[text.find("{"):text.rfind("}") + 1])
        return out if isinstance(out, dict) else {}
    except (json.JSONDecodeError, ValueError):
        return {}


def apply_env(pairs: list[str] | None) -> None:
    """`--env KEY=VALUE` on a lab sets a knob for that run, on any shell."""
    for pair in pairs or []:
        if "=" not in pair:
            sys.exit(f"--env wants KEY=VALUE, got {pair!r}")
        key, value = pair.split("=", 1)
        os.environ[key.strip()] = value.strip()
