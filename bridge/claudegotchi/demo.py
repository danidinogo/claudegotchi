"""Made-up data for `claudegotchi --demo`: screenshots and videos without your real usage, codes or game."""
from __future__ import annotations

import time

MOOD_TEXT = {
    "sleep": "Zzz...", "idle": "Waiting for your message", "thinking": "Thinking...",
    "working": "Editing pet.cpp", "waiting": "Permission: $ git push", "done": "Done!",
}


def act(mood: str = "working") -> dict:
    return {"t": "act", "mood": mood, "txt": MOOD_TEXT.get(mood, mood), "proj": "claudegotchi", "n": 1}


def usage() -> dict:
    now = int(time.time())
    return {"t": "usage", "h5": 38.0, "h5r": now + 2 * 3600 + 14 * 60, "wk": 21.0, "wkr": now + 4 * 86400 + 5 * 3600,
            "sc": 12.0, "scn": "Opus", "scr": now + 4 * 86400 + 5 * 3600, "x": False}


def today() -> dict:
    return {"t": "today", "in": 18_400, "out": 412_000, "cr": 38_900_000, "cw": 1_250_000, "cost": 24.6,
            "msgs": 37, "model": "Opus 5.5", "ctx": 34, "ctxt": 68_000,
            "days": [21e6, 34e6, 12e6, 0, 45e6, 28e6, 40.6e6], "lbl": ["F", "S", "S", "M", "T", "W", "T"]}


def codes() -> dict:
    now = int(time.time())
    return {"t": "codes", "new": False, "list": [
        {"id": 2, "svc": "GitHub", "code": "482913", "ts": now - 40},
        {"id": 1, "svc": "Example Cloud", "code": "QX7-42K", "ts": now - 9 * 60},
    ]}


GAME = {"hunger": 72, "happy": 86, "coins": 64, "poops": 1,
        "owned": ["clawd", "kitty", "boo", "dino", "wizard-clawd", "phoenix"], "active": "clawd"}
