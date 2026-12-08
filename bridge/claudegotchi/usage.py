"""Subscription limits (5-hour session + weekly) from the Claude OAuth usage endpoint.

Uses the same OAuth credentials Claude Code keeps in ~/.claude/.credentials.json
(on macOS Claude Code keeps them in the Keychain, so this file may not exist).
The endpoint is undocumented and may change.

By default the bridge only reads the access token and waits for Claude Code to
refresh it. With GOTCHI_OAUTH_REFRESH=1 it refreshes an expiring token itself
and writes it back to the same file, as Claude Code does. Refresh tokens rotate,
so this is opt-in.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from .i18n import t

log = logging.getLogger(__name__)

CREDS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / ".credentials.json"
KEYCHAIN_SERVICE = "Claude Code-credentials"
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
USER_AGENT = "claudegotchi/1.0"
REFRESH_MARGIN_S = 300
MIN_MANUAL_GAP_S = 60


def refresh_enabled() -> bool:
    return os.environ.get("GOTCHI_OAUTH_REFRESH", "").strip().lower() in ("1", "true", "yes", "on")


def _epoch(iso: str | None) -> int:
    if not iso:
        return 0
    try:
        return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def _http_json(url: str, *, headers: dict, body: dict | None = None, timeout: int = 15) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, **headers})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _read_keychain() -> dict:
    """macOS: Claude Code keeps its OAuth credentials in the login Keychain."""
    out = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                         capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise RuntimeError(f"no Claude Code credentials in the Keychain ({out.stderr.strip()})")
    return json.loads(out.stdout)


class UsagePoller(threading.Thread):
    def __init__(self, interval: int = 60):
        super().__init__(daemon=True, name="usage")
        self.interval = interval
        self.state: dict | None = None          # message ready for the device
        self.error: str | None = None
        self._kick = threading.Event()
        self._last_fetch = 0.0
        self._blocked_until = 0.0
        self._lock = threading.Lock()

    def refresh_now(self) -> None:
        """Manual refresh from the device; ignored if we fetched recently or are rate-limited."""
        if time.time() - self._last_fetch >= MIN_MANUAL_GAP_S and time.time() >= self._blocked_until:
            self._kick.set()

    # ---- credentials -----------------------------------------------------------
    def _read_creds(self) -> dict:
        if CREDS.exists() or sys.platform != "darwin":
            return json.loads(CREDS.read_text(encoding="utf-8"))
        return _read_keychain()

    @staticmethod
    def _from_keychain() -> bool:
        return sys.platform == "darwin" and not CREDS.exists()

    def _access_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            doc = self._read_creds()
            oauth = doc["claudeAiOauth"]
            expires = oauth.get("expiresAt", 0) / 1000
            if not refresh_enabled() or self._from_keychain():
                # Keychain credentials are read-only here: Claude Code refreshes them
                if expires and expires < time.time():
                    raise RuntimeError("access token expired; open Claude Code to refresh it "
                                       "(or set GOTCHI_OAUTH_REFRESH=1)")
                return oauth["accessToken"]
            if not force_refresh and expires - time.time() > REFRESH_MARGIN_S:
                return oauth["accessToken"]
            log.info("refreshing OAuth access token")
            tok = _http_json(TOKEN_URL, headers={}, body={
                "grant_type": "refresh_token",
                "refresh_token": oauth["refreshToken"],
                "client_id": CLIENT_ID,
                "scope": " ".join(oauth.get("scopes") or []),
            })
            # Claude Code may have refreshed meanwhile: re-read, then write ours.
            doc = self._read_creds()
            oauth = doc["claudeAiOauth"]
            oauth["accessToken"] = tok["access_token"]
            if tok.get("refresh_token"):
                oauth["refreshToken"] = tok["refresh_token"]
            oauth["expiresAt"] = int((time.time() + int(tok.get("expires_in", 3600))) * 1000)
            tmp = CREDS.with_suffix(".json.gotchi-tmp")
            tmp.write_text(json.dumps(doc), encoding="utf-8")
            os.replace(tmp, CREDS)
            return oauth["accessToken"]

    # ---- polling -----------------------------------------------------------------
    def _fetch(self) -> dict:
        def call(token: str) -> dict:
            return _http_json(USAGE_URL, headers={
                "Authorization": f"Bearer {token}",
                "anthropic-beta": "oauth-2025-04-20",
            })
        try:
            return call(self._access_token())
        except urllib.error.HTTPError as e:
            if e.code != 401 or not refresh_enabled() or self._from_keychain():
                raise
            return call(self._access_token(force_refresh=True))

    @staticmethod
    def to_message(raw: dict) -> dict:
        msg: dict = {"t": "usage"}
        limits = raw.get("limits") or []
        for lim in limits:
            kind = lim.get("kind")
            pct = lim.get("percent_precise", lim.get("percent", 0)) or 0
            if kind == "session":
                msg["h5"], msg["h5r"] = round(pct, 1), _epoch(lim.get("resets_at"))
            elif kind == "weekly_all":
                msg["wk"], msg["wkr"] = round(pct, 1), _epoch(lim.get("resets_at"))
            elif kind == "weekly_scoped" and "sc" not in msg:
                model = ((lim.get("scope") or {}).get("model") or {}).get("display_name")
                msg["sc"], msg["scr"] = round(pct, 1), _epoch(lim.get("resets_at"))
                msg["scn"] = (model or t("model"))[:15]
        # Older response shape
        for key, short in (("five_hour", "h5"), ("seven_day", "wk")):
            block = raw.get(key)
            if short not in msg and block:
                msg[short] = round(block.get("utilization_precise", block.get("utilization", 0)) or 0, 1)
                msg[short + "r"] = _epoch(block.get("resets_at"))
        msg["x"] = bool((raw.get("extra_usage") or {}).get("is_enabled"))
        return msg

    def run(self) -> None:
        backoff = self.interval
        while True:
            self._last_fetch = time.time()
            try:
                self.state = self.to_message(self._fetch())
                self.error = None
                backoff = self.interval
            except urllib.error.HTTPError as e:
                self.error = f"HTTP {e.code}"
                if e.code == 429:
                    # Retry-After can be missing or "0": never retry sooner than the normal
                    # interval, and back off further while the 429s keep coming
                    retry = e.headers.get("Retry-After") if e.headers else None
                    hinted = int(retry) if retry and retry.isdigit() else 0
                    backoff = min(max(hinted, self.interval, backoff * 2), 1800)
                    self._blocked_until = time.time() + backoff
                else:
                    backoff = min(backoff * 2, 600)
                log.warning("usage fetch failed: %s", self.error)
            except Exception as e:  # network down, creds missing...
                self.error = str(e)
                backoff = min(backoff * 2, 600)
                log.warning("usage fetch failed: %s", e)
            self._kick.wait(backoff)
            self._kick.clear()
