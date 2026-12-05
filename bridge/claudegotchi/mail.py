"""Login / verification codes from your mailboxes (IMAP, read-only).

Every few seconds each configured account is checked for messages that arrived
in the last few minutes. Messages are fetched with BODY.PEEK, so nothing is
marked as read. If a message looks like a verification email, the most likely
code (or a magic sign-in link) is extracted and shown on the device.

Accounts come from the environment (see .env.example):
  GOTCHI_MAIL_ACCOUNTS=work,gmail
  GOTCHI_MAIL_WORK_HOST=...  _USER=...  _PASSWORD=...  [_PORT=993] [_FOLDER=INBOX]
"""
from __future__ import annotations

import email
import email.utils
import html
import imaplib
import itertools
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.header import decode_header, make_header

from .activity import ascii_text
from .i18n import t

log = logging.getLogger(__name__)

KEEP_S = 15 * 60          # codes stay on screen this long
LOOKBACK_S = 10 * 60      # only messages younger than this are considered
POLL_S = 10

KEYWORDS = re.compile(
    r"c[oó]digo|code|verif|one[- ]time|\botp\b|\bpin\b|passcode|log ?in|sign[- ]?in|inicio de sesi|"
    r"iniciar sesi|acceso|2fa|two[- ]factor|autentic|authenticat|security|seguridad|confirm",
    re.I,
)
DIGITS = re.compile(r"(?<![\w/:.,#-])(\d{3}[ -]\d{3}|\d{4,8})(?![\w/:%,.-]\d|\w)")
ALNUM = re.compile(r"(?<![\w-])((?=[A-Z0-9-]*\d)(?=[A-Z0-9-]*[A-Z])[A-Z0-9]{3,5}-?[A-Z0-9]{3,5})(?![\w-])")
MAGIC_LINK = re.compile(
    r"https?://[^\s\"'<>]+(?:login|signin|sign-in|magic|verify|auth|confirm|token)[^\s\"'<>]*", re.I)
YEARS = re.compile(r"^(19|20)\d\d$")
# numbers that follow these are part of a postal address, not a code
ADDRESS = re.compile(
    r"(?:\b(?i:pmb|p\.?o\.? box|box|suite|ste|apt|unit|floor|st|street|ave|avenue|rd|road|blvd|calle|n[ºo°])"
    r"|\b[A-Z]{2}|c/)\.?,?\s*$")


@dataclass
class Code:
    id: int
    service: str
    code: str
    ts: int
    copy: str = ""           # what goes to the clipboard (the code, or the link)


def _decode(h: str | None) -> str:
    try:
        return str(make_header(decode_header(h or "")))
    except Exception:
        return h or ""


def _body_text(msg: email.message.Message) -> str:
    plain, rich = [], []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if part.get_content_disposition() == "attachment" or ctype not in ("text/plain", "text/html"):
            continue
        try:
            text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        except Exception:
            continue
        (plain if ctype == "text/plain" else rich).append(text)
    if plain:
        return "\n".join(plain)
    h = "\n".join(rich)
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<a\s[^>]*href=\"([^\"]+)\"[^>]*>", r" \1 ", h)   # keep link targets
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def find_code(subject: str, body: str) -> tuple[str, str] | None:
    """Return (label, clipboard) for the best code in a verification email, or None."""
    if not KEYWORDS.search(subject) and not KEYWORDS.search(body[:3000]):
        return None
    candidates: list[tuple[int, int, str]] = []          # (score, position, code)

    def collect(text: str, base: int, bonus: int) -> None:
        for m in DIGITS.finditer(text):
            code = m.group(1)
            digits = re.sub(r"\D", "", code)
            if YEARS.match(digits):
                continue
            near = text[max(0, m.start() - 120): m.start()]
            if ADDRESS.search(near[-25:]):
                continue
            score = bonus + (3 if len(digits) == 6 else 2)
            if KEYWORDS.search(near):
                score += 2
            elif not bonus:
                score -= 3            # a bare number in the body: only if nothing better
            candidates.append((score, base + m.start(), digits))
        for m in ALNUM.finditer(text):
            near = text[max(0, m.start() - 120): m.start()]
            if KEYWORDS.search(near):
                candidates.append((bonus + 2, base + m.start(), m.group(1)))

    collect(subject, 0, 2)
    collect(body[:6000], 1000, 0)
    best = max(candidates, key=lambda c: (c[0], -c[1])) if candidates else None
    link = MAGIC_LINK.search(body)
    # a magic link beats a number that has no "code" wording around it (postcodes, PO boxes...)
    if link and (best is None or best[0] < 2):
        return t("link"), link.group(0)
    if best:
        return best[2], best[2]
    return None


@dataclass
class Account:
    name: str
    host: str
    user: str
    password: str
    port: int = 993
    folder: str = "INBOX"
    conn: imaplib.IMAP4_SSL | None = None
    seen: set = field(default_factory=set)

    @classmethod
    def from_env(cls, name: str) -> Account | None:
        p = f"GOTCHI_MAIL_{name.upper()}_"
        host, user, pw = os.environ.get(p + "HOST"), os.environ.get(p + "USER"), os.environ.get(p + "PASSWORD")
        if not (host and user and pw):
            log.warning("mail account %s is missing HOST/USER/PASSWORD", name)
            return None
        return cls(name, host, user, pw, int(os.environ.get(p + "PORT", 993)), os.environ.get(p + "FOLDER", "INBOX"))

    def connect(self) -> imaplib.IMAP4_SSL:
        if self.conn is not None:
            try:
                self.conn.noop()
                return self.conn
            except Exception:
                self.conn = None
        c = imaplib.IMAP4_SSL(self.host, self.port, timeout=20)
        c.login(self.user, self.password)
        c.select(self.folder, readonly=True)
        self.conn = c
        log.info("mail: connected %s", self.name)
        return c

    def recent(self) -> list[tuple[str, str, int, str]]:
        """(service, subject, received_epoch, body) of new messages from the last minutes."""
        c = self.connect()
        c.noop()
        since = (datetime.now() - timedelta(days=1)).strftime("%d-%b-%Y")
        typ, data = c.uid("SEARCH", None, f"(SINCE {since})")
        if typ != "OK":
            return []
        uids = [u for u in data[0].split() if u not in self.seen][-15:]
        out = []
        now = time.time()
        for uid in uids:
            typ, parts = c.uid("FETCH", uid, "(INTERNALDATE BODY.PEEK[])")
            self.seen.add(uid)
            if typ != "OK" or not parts or not isinstance(parts[0], tuple):
                continue
            received = imaplib.Internaldate2tuple(parts[0][0])
            ts = int(time.mktime(received)) if received else int(now)
            if now - ts > LOOKBACK_S:
                continue
            msg = email.message_from_bytes(parts[0][1])
            name, addr = email.utils.parseaddr(_decode(msg.get("From")))
            service = name or (addr.split("@")[-1] if addr else "?")
            out.append((service, _decode(msg.get("Subject")), ts, _body_text(msg)))
        return out


class MailWatcher(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="mail")
        names = [n.strip() for n in os.environ.get("GOTCHI_MAIL_ACCOUNTS", "").split(",") if n.strip()]
        self.accounts = [a for a in (Account.from_env(n) for n in names) if a]
        self.codes: list[Code] = []
        self.version = 0                       # bumps when a new code arrives
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.accounts)

    def message(self, new: bool = False) -> dict:
        with self._lock:
            now = time.time()
            self.codes = [c for c in self.codes if now - c.ts < KEEP_S]
            return {"t": "codes", "new": new, "list": [
                {"id": c.id, "svc": ascii_text(c.service, 22), "code": c.code[:11], "ts": c.ts}
                for c in self.codes[:4]]}

    def clipboard_for(self, code_id: int) -> str | None:
        with self._lock:
            return next((c.copy for c in self.codes if c.id == code_id), None)

    def run(self) -> None:
        first = True
        while True:
            for acc in self.accounts:
                try:
                    for service, subject, ts, body in acc.recent():
                        hit = find_code(subject, body)
                        if hit:
                            log.info("mail: code from %s", service)
                            with self._lock:
                                self.codes.insert(0, Code(next(self._ids), service, hit[0], ts, hit[1]))
                                self.codes.sort(key=lambda c: -c.ts)
                                if not first:  # codes found at startup are shown, not announced
                                    self.version += 1
                except Exception as e:
                    log.warning("mail %s: %s", acc.name, e)
                    acc.conn = None
            first = False
            time.sleep(POLL_S)
