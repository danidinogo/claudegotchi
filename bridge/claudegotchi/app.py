"""Glue: collects state from every source and streams changes to the device."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from . import demo, game, i18n, screenshot
from .activity import Activity, serve
from .device import Device
from .game import Game
from .mail import MailWatcher
from .transcripts import Transcripts
from .usage import UsagePoller

log = logging.getLogger(__name__)

KEEPALIVE_S = 30


def copy_to_clipboard(text: str) -> None:
    if sys.platform == "win32":
        subprocess.run(["clip"], input=text.encode("utf-16"), check=True, creationflags=0x08000000)
    elif sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=True)
    else:
        subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True)


class App:
    def __init__(self, port: str | None, http_port: int, usage_interval: int, demo_mode: bool = False):
        self.demo = demo_mode
        self.demo_mood = "working"
        if demo_mode:   # made-up data; the real game file is never touched
            game.STATE_FILE = Path(tempfile.mkdtemp()) / "game.json"
            game.STATE_FILE.write_text(json.dumps({**demo.GAME, "tick": time.time(), "sad_tick": time.time(),
                                                   "fed": {"credit": 0, "days": {}}}))
        self.activity = Activity()
        routes = {"/shot": self._shot_route, "/quit": self._quit_route}
        self.server = serve(self.activity, http_port, routes)      # raises if the port is taken
        self.usage = UsagePoller(usage_interval)
        self.transcripts = Transcripts()
        self.transcripts.current_transcript = self.activity.current_transcript
        self.mail = MailWatcher()
        self.game = Game()
        self.fed_from = None
        self.device = Device(self.on_device, port)
        self.sent: dict[str, str] = {}
        self.last_send = 0.0
        self.mail_version = 0
        self.lock = threading.Lock()

    # ---- device -> PC --------------------------------------------------------------
    def on_device(self, msg: dict) -> None:
        kind = msg.get("t")
        if kind == "hello":
            with self.lock:
                self.sent.clear()                       # resend everything
        elif kind == "copy":
            text = self.mail.clipboard_for(int(msg.get("id", -1)))
            if text and text.startswith(("https://", "http://")):
                # a magic sign-in link: open it in the default browser
                if webbrowser.open(text):
                    self.device.send({"t": "toast", "txt": i18n.t("opened"), "ms": 1500})
                else:
                    log.warning("could not open a browser for the sign-in link")
            elif text:
                try:
                    copy_to_clipboard(text)
                    self.device.send({"t": "toast", "txt": i18n.t("copied"), "ms": 1500})
                except Exception as e:
                    log.warning("clipboard failed: %s", e)
        elif kind == "refresh":
            self.usage.refresh_now()
        elif kind == "pet":
            self.game.pet()
        elif kind == "clean":
            self.game.clean()
        elif kind == "roll":
            res = self.game.roll()
            if res:
                self._push(res, force=True)
            else:
                self.device.send({"t": "toast", "txt": i18n.t("no_coins"), "ms": 1500})
        elif kind == "use":
            pets = self.game.pets
            i = int(msg.get("i", -1))
            if 0 <= i < len(pets):
                self.game.choose(pets[i]["id"])

    def _quit_route(self, q: dict[str, str]) -> tuple[int, str, bytes]:
        """GET /quit: `claudegotchi stop` / `restart` (frees the serial port for flashing)."""
        log.info("stop requested")
        threading.Timer(0.3, lambda: os._exit(0)).start()
        return 200, "text/plain", b"bye"

    # ---- screenshots ----------------------------------------------------------------
    def _shot_route(self, q: dict[str, str]) -> tuple[int, str, bytes]:
        """GET /shot[?tab=N][&mood=working][&hz=8000000] -> PNG of the device screen."""
        if self.demo and q.get("mood") in demo.MOOD_TEXT:
            self.demo_mood = q["mood"]
            self._push(demo.act(self.demo_mood), force=True)
        if "tab" in q:
            self.device.send({"t": "show", "s": int(q["tab"])})
        time.sleep(float(q.get("wait", 1.5)))          # let it redraw and animate
        rows = self.device.screenshot(read_hz=int(q["hz"]) if q.get("hz") else None)
        if not rows:
            return 503, "text/plain", b"no screenshot: is the device connected?"
        return 200, "image/png", screenshot.to_png(screenshot.decode(rows))

    # ---- PC -> device --------------------------------------------------------------
    def _push(self, msg: dict | None, force: bool = False) -> None:
        if not msg:
            return
        key = msg["t"]
        body = json.dumps(msg, sort_keys=True)
        with self.lock:
            if not force and self.sent.get(key) == body:
                return
            self.sent[key] = body
        now = int(time.time())
        tz = int(datetime.now().astimezone().utcoffset().total_seconds())
        if self.device.send({**msg, "now": now, "tz": tz, "lang": i18n.LANG}):
            self.last_send = time.time()
        else:
            with self.lock:
                self.sent.pop(key, None)

    def run(self) -> None:
        if self.demo:
            return self.run_demo()
        for th in (self.usage, self.transcripts, self.device):
            th.start()
        if self.mail.enabled:
            self.mail.start()
            log.info("watching %d mailbox(es) for login codes", len(self.mail.accounts))
        log.info("ClaudeGotchi bridge running")
        while True:
            self._push(self.activity.snapshot())
            self._push(self.usage.state)
            self._push(self.transcripts.state)
            if self.transcripts.cost_by_day is not self.fed_from:
                self.fed_from = self.transcripts.cost_by_day
                if self.fed_from:
                    self.game.feed(self.fed_from)
            self.game.tick()
            self._push(self.game.message())
            new_code = self.mail.version != self.mail_version
            self.mail_version = self.mail.version
            self._push(self.mail.message(new=new_code), force=new_code)
            if time.time() - self.last_send > KEEPALIVE_S:
                self._push(self.activity.snapshot(), force=True)
            time.sleep(0.25)

    def run_demo(self) -> None:
        self.device.start()
        log.info("ClaudeGotchi bridge running in demo mode (made-up data)")
        while True:
            for msg in (demo.act(self.demo_mood), demo.usage(), demo.today(), demo.codes(), self.game.message()):
                self._push(msg)
            if time.time() - self.last_send > KEEPALIVE_S:
                self._push(demo.act(self.demo_mood), force=True)
            time.sleep(0.25)
