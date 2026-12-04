"""Token totals per day from Claude Code's local transcripts (~/.claude/projects/**/*.jsonl).

Files are read incrementally (we remember the byte offset of each one), so a
scan every 30 s costs almost nothing once the first pass is done.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .i18n import t

log = logging.getLogger(__name__)

PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
DAYS = 7

# USD per million tokens: input, output, cache read. Cache writes are 1.25x input
# (5-minute TTL) or 2x input (1-hour TTL). Longest prefix wins.
PRICES = [
    ("claude-fable-5-2", 8.0, 40.0, 0.20), ("claude-mythos-5-2", 8.0, 40.0, 0.20),
    ("claude-fable-5", 10.0, 50.0, 1.00), ("claude-mythos-5", 10.0, 50.0, 1.00),
    ("claude-opus-5-5", 4.0, 20.0, 0.20), ("claude-opus-5", 5.0, 25.0, 0.50),
    ("claude-opus-4-8", 5.0, 25.0, 0.50), ("claude-opus-4-7", 5.0, 25.0, 0.50),
    ("claude-opus-4-6", 5.0, 25.0, 0.50), ("claude-opus-4-5", 5.0, 25.0, 0.50),
    ("claude-opus-4", 15.0, 75.0, 1.50),
    ("claude-sonnet-5-5", 2.0, 10.0, 0.10), ("claude-sonnet-5", 2.0, 10.0, 0.20),
    ("claude-sonnet-4", 3.0, 15.0, 0.30),
    ("claude-haiku-5-5", 0.10, 0.50, 0.01), ("claude-haiku-4-5", 1.0, 5.0, 0.10),
]
DEFAULT_PRICE = (4.0, 20.0, 0.20)


def price_for(model: str) -> tuple[float, float, float]:
    best = None
    for prefix, i, o, cr in PRICES:
        if model.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, i, o, cr)
    return best[1:] if best else DEFAULT_PRICE


def pretty_model(model: str) -> str:
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d+))?", model or "")
    if not m:
        return model or ""
    fam, major, minor = m.groups()
    return f"{fam.capitalize()} {major}{'.' + minor if minor and len(minor) < 3 else ''}"


def context_window(model: str) -> int:
    if re.match(r"claude-(fable|mythos|opus-5|sonnet-5|haiku-5|opus-4-[678]|sonnet-4-6)", model or ""):
        return 1_000_000
    return 200_000


class Msg:
    __slots__ = ("day", "model", "inp", "out", "cr", "cw5", "cw1h")


class Transcripts(threading.Thread):
    def __init__(self, interval: int = 30):
        super().__init__(daemon=True, name="transcripts")
        self.interval = interval
        self.offsets: dict[Path, int] = {}
        self.msgs: dict[str, Msg] = {}                  # message id -> usage (deduped)
        self.prompts: dict[date, int] = defaultdict(int)
        self.state: dict | None = None
        self.cost_by_day: dict[str, float] | None = None   # what the pet eats
        self.last_model = ""
        self.current_transcript = lambda: ""           # set by the app (from hooks)
        self._lock = threading.Lock()

    # ---- parsing -----------------------------------------------------------------
    def _ingest(self, line: str) -> None:
        if '"usage"' not in line and '"type":"user"' not in line:
            return
        try:
            e = json.loads(line)
        except ValueError:
            return
        ts = e.get("timestamp")
        if not ts:
            return
        day = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date()
        if e.get("type") == "assistant":
            m = e.get("message") or {}
            u = m.get("usage")
            mid = m.get("id") or e.get("requestId")
            if not u or not mid or m.get("model") == "<synthetic>":
                return
            rec = Msg()
            rec.day, rec.model = day, m.get("model", "")
            rec.inp = u.get("input_tokens", 0) or 0
            rec.out = u.get("output_tokens", 0) or 0
            rec.cr = u.get("cache_read_input_tokens", 0) or 0
            cc = u.get("cache_creation") or {}
            if cc:
                rec.cw5 = cc.get("ephemeral_5m_input_tokens", 0) or 0
                rec.cw1h = cc.get("ephemeral_1h_input_tokens", 0) or 0
            else:
                rec.cw5, rec.cw1h = u.get("cache_creation_input_tokens", 0) or 0, 0
            prev = self.msgs.get(mid)
            if prev is None or rec.out >= prev.out:     # streamed lines repeat the id
                self.msgs[mid] = rec
            if rec.model:
                self.last_model = rec.model
        elif e.get("type") == "user" and not e.get("isMeta") and not e.get("isSidechain"):
            c = (e.get("message") or {}).get("content")
            if isinstance(c, str):
                is_prompt = not c.startswith("<")      # skips <command-...> / <local-command...>
            elif isinstance(c, list):
                types = {b.get("type") for b in c if isinstance(b, dict)}
                is_prompt = "text" in types and "tool_result" not in types
            else:
                is_prompt = False
            if is_prompt:
                self.prompts[day] += 1

    def _scan(self) -> None:
        cutoff = time.time() - (DAYS + 1) * 86400
        for f in PROJECTS.glob("**/*.jsonl"):
            try:
                st = f.stat()
            except OSError:
                continue
            if st.st_mtime < cutoff:
                continue
            off = self.offsets.get(f, 0)
            if st.st_size < off:
                off = 0                                    # file rewritten
            if st.st_size == off:
                continue
            with open(f, "rb") as fh:
                fh.seek(off)
                chunk = fh.read()
            end = chunk.rfind(b"\n") + 1                   # only complete lines
            for raw in chunk[:end].splitlines():
                self._ingest(raw.decode("utf-8", "replace"))
            self.offsets[f] = off + end

    @staticmethod
    def _cost(r: Msg) -> float:
        i, o, cr = price_for(r.model)
        return (r.inp * i + r.out * o + r.cr * cr + r.cw5 * i * 1.25 + r.cw1h * i * 2.0) / 1e6

    def _context(self) -> tuple[int, int]:
        """Tokens in the context of the most recent session's last turn."""
        path = self.current_transcript()
        if not path or not os.path.exists(path):
            return 0, 0
        try:
            with open(path, "rb") as fh:
                fh.seek(max(0, os.path.getsize(path) - 256_000))
                lines = fh.read().splitlines()
        except OSError:
            return 0, 0
        for raw in reversed(lines):
            if b'"usage"' not in raw:
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if e.get("isSidechain"):
                continue
            m = e.get("message") or {}
            u = m.get("usage") or {}
            tok = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                   + u.get("cache_creation_input_tokens", 0))
            if tok:
                return tok, round(100 * tok / context_window(m.get("model", "")))
        return 0, 0

    def _build(self) -> dict:
        today = date.today()
        days = [today - timedelta(days=DAYS - 1 - k) for k in range(DAYS)]
        totals = {d: 0 for d in days}
        costs = {d: 0.0 for d in days}
        t_in = t_out = t_cr = t_cw = 0
        for r in self.msgs.values():
            if r.day in totals:
                totals[r.day] += r.inp + r.out + r.cr + r.cw5 + r.cw1h
                costs[r.day] += self._cost(r)
            if r.day == today:
                t_in += r.inp
                t_out += r.out
                t_cr += r.cr
                t_cw += r.cw5 + r.cw1h
        # forget messages older than the window
        old = today - timedelta(days=DAYS + 1)
        for k in [k for k, r in self.msgs.items() if r.day < old]:
            del self.msgs[k]
        self.cost_by_day = {d.isoformat(): c for d, c in costs.items()}
        ctx_tok, ctx_pct = self._context()
        return {
            "t": "today", "in": t_in, "out": t_out, "cr": t_cr, "cw": t_cw,
            "cost": round(costs[today], 2), "msgs": self.prompts.get(today, 0),
            "model": pretty_model(self.last_model), "ctx": min(ctx_pct, 100), "ctxt": ctx_tok,
            "days": [totals[d] for d in days], "lbl": [t("weekdays")[d.weekday()] for d in days],
        }

    def run(self) -> None:
        while True:
            try:
                self._scan()
                self.state = self._build()
            except Exception:
                log.exception("transcript scan failed")
            time.sleep(self.interval)
