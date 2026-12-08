"""What Claude Code is doing right now, from HTTP hooks.

Claude Code POSTs each hook event's JSON to http://127.0.0.1:<port>/hook (no
process is spawned per event). We keep a tiny state machine per session and
expose the most urgent one as the pet's mood.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
import unicodedata
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

from .i18n import t

log = logging.getLogger(__name__)

PRIORITY = {"waiting": 5, "working": 4, "thinking": 3, "done": 2, "idle": 1}
DONE_HOLD_S = 8          # "done" celebration before falling back to idle
SLEEP_AFTER_S = 600      # no activity for this long -> pet sleeps
STALE_AFTER_S = 3 * 3600


def ascii_text(s: str, n: int) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 2] + ".."


def tool_summary(name: str, inp: dict) -> str:
    inp = inp or {}
    path = inp.get("file_path") or inp.get("notebook_path") or inp.get("path")
    if name in ("Bash", "PowerShell"):
        return f"$ {inp.get('command', '')}"
    if name in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
        return t("editing", os.path.basename(path or ""))
    if name == "Read":
        return t("reading", os.path.basename(path or ""))
    if name in ("Grep", "Glob"):
        return t("searching", inp.get("pattern", ""))
    if name in ("Agent", "Task"):
        return t("agent", inp.get("description", ""))
    if name in ("WebFetch", "WebSearch"):
        url = inp.get("url")
        return f"Web: {urlparse(url).netloc if url else inp.get('query', '')}"
    if name == "TodoWrite":
        return t("planning")
    if name.startswith("mcp__"):
        parts = name.split("__")
        return f"{parts[1]}: {parts[-1]}" if len(parts) > 2 else name
    return name


class Session:
    __slots__ = ("id", "mood", "text", "project", "updated", "transcript", "model")

    def __init__(self, sid: str):
        self.id, self.mood, self.text = sid, "idle", t("ready")
        self.project, self.transcript, self.model = "", "", ""
        self.updated = time.time()


class Activity:
    def __init__(self):
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()
        self.last_event = 0.0

    def handle(self, ev: dict) -> None:
        name = ev.get("hook_event_name", "")
        sid = ev.get("session_id") or "?"
        with self.lock:
            self.last_event = time.time()
            if name == "SessionEnd":
                self.sessions.pop(sid, None)
                return
            s = self.sessions.get(sid) or self.sessions.setdefault(sid, Session(sid))
            s.updated = time.time()
            if ev.get("cwd"):
                s.project = os.path.basename(ev["cwd"].rstrip("\\/"))
            if ev.get("transcript_path"):
                s.transcript = ev["transcript_path"]
            if ev.get("model"):
                s.model = ev["model"] if isinstance(ev["model"], str) else ev["model"].get("id", "")
            tool = ev.get("tool_name", "")

            if name == "SessionStart":
                s.mood, s.text = "idle", t("session_started")
            elif name == "UserPromptSubmit":
                s.mood, s.text = "thinking", t("thinking")
            elif name == "PreToolUse":
                if tool == "AskUserQuestion":
                    s.mood, s.text = "waiting", t("question")
                else:
                    s.mood, s.text = "working", tool_summary(tool, ev.get("tool_input"))
            elif name in ("PostToolUse", "PostToolUseFailure", "PostToolBatch"):
                s.mood, s.text = "thinking", t("thinking")
            elif name == "PermissionRequest":
                s.mood, s.text = "waiting", t("permission", tool_summary(tool, ev.get("tool_input")))
            elif name == "Notification":
                nt = ev.get("notification_type", "")
                if nt == "permission_prompt":
                    s.mood, s.text = "waiting", t("needs_permission")
                elif nt in ("elicitation_dialog", "agent_needs_input"):
                    s.mood, s.text = "waiting", t("needs_you")
                elif nt == "idle_prompt" and s.mood != "waiting":
                    s.mood, s.text = "idle", t("waiting_message")
            elif name == "Stop":
                s.mood, s.text = "done", t("done")
            elif name == "StopFailure":
                s.mood, s.text = "idle", t("api_error")

    def snapshot(self) -> dict:
        now = time.time()
        with self.lock:
            for sid in [k for k, s in self.sessions.items() if now - s.updated > STALE_AFTER_S]:
                del self.sessions[sid]
            for s in self.sessions.values():
                if s.mood == "done" and now - s.updated > DONE_HOLD_S:
                    s.mood, s.text = "idle", t("waiting_message")
            live = list(self.sessions.values())
            if not live or (all(s.mood == "idle" for s in live) and now - self.last_event > SLEEP_AFTER_S):
                return {"t": "act", "mood": "sleep", "txt": "Zzz...", "proj": "", "n": len(live)}
            top = max(live, key=lambda s: (PRIORITY[s.mood], s.updated))
            busy = sum(1 for s in live if s.mood != "idle")
            return {"t": "act", "mood": top.mood, "txt": ascii_text(top.text, 30),
                    "proj": ascii_text(top.project, 16), "n": max(busy, 1)}

    def current_transcript(self) -> str:
        with self.lock:
            if not self.sessions:
                return ""
            return max(self.sessions.values(), key=lambda s: s.updated).transcript


Route = Callable[[dict[str, str]], tuple[int, str, bytes]]


def serve(activity: Activity, port: int, routes: dict[str, Route] | None = None) -> ThreadingHTTPServer:
    """Hooks on POST /hook; GET / is a health check; `routes` adds GET endpoints (local only)."""
    routes = routes or {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            # Answer first with an empty object: we never make decisions for Claude.
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")
            try:
                activity.handle(json.loads(body or b"{}"))
            except Exception:
                log.exception("bad hook payload")

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            route = routes.get(url.path)
            if route:
                code, ctype, body = route(dict(parse_qsl(url.query)))
            else:   # health check
                code, ctype, body = 200, "application/json", json.dumps(activity.snapshot()).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        # Windows: reuse would let a 2nd bridge bind too. POSIX: it never does, and without it
        # a restart fails for ~30 s while the last hook connections sit in TIME_WAIT.
        allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
        daemon_threads = True

        def server_bind(self):
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    server = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True, name="hooks").start()
    return server
