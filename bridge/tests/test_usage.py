import json
import time

import pytest

from claudegotchi import usage


def test_limits_to_message():
    raw = {"limits": [
        {"kind": "session", "percent_precise": 23.24, "resets_at": "2026-12-04T20:00:00Z"},
        {"kind": "weekly_all", "percent": 27, "resets_at": "2026-12-09T08:00:00Z"},
        {"kind": "weekly_scoped", "percent": 5, "scope": {"model": {"display_name": "Opus"}}},
    ], "extra_usage": {"is_enabled": True}}
    m = usage.UsagePoller.to_message(raw)
    assert m["h5"] == 23.2 and m["wk"] == 27 and m["sc"] == 5 and m["scn"] == "Opus" and m["x"] is True
    assert m["h5r"] > 0


def test_old_response_shape():
    m = usage.UsagePoller.to_message({"five_hour": {"utilization": 40}, "seven_day": {"utilization": 10}})
    assert m["h5"] == 40 and m["wk"] == 10


def write_creds(expires_in_s):
    usage.CREDS.write_text(json.dumps({"claudeAiOauth": {
        "accessToken": "tok", "refreshToken": "ref", "expiresAt": int((time.time() + expires_in_s) * 1000)}}))


def test_without_opt_in_the_token_is_only_read():
    write_creds(60)                       # about to expire: still used as is, never refreshed
    assert usage.UsagePoller()._access_token() == "tok"
    write_creds(-60)
    with pytest.raises(RuntimeError, match="expired"):
        usage.UsagePoller()._access_token()


def test_429_with_retry_after_zero_backs_off():
    import email.message
    import urllib.error

    import pytest

    from claudegotchi.usage import UsagePoller

    p = UsagePoller(interval=120)
    headers = email.message.Message()
    headers["Retry-After"] = "0"

    def fetch():
        raise urllib.error.HTTPError("u", 429, "Too Many Requests", headers, None)

    waits = []

    def wait(s):
        waits.append(s)
        if len(waits) == 4:
            raise StopIteration
    p._fetch = fetch
    p._kick.wait = wait
    with pytest.raises(StopIteration):
        p.run()
    assert waits == [240, 480, 960, 1800]


def test_macos_reads_the_keychain_when_there_is_no_file(monkeypatch):
    monkeypatch.setattr(usage.sys, "platform", "darwin")
    monkeypatch.setenv("GOTCHI_OAUTH_REFRESH", "1")      # ignored: the Keychain is never written
    doc = {"claudeAiOauth": {"accessToken": "kc", "refreshToken": "r", "expiresAt": 1}}
    monkeypatch.setattr(usage.subprocess, "run", lambda *a, **k:
                        usage.subprocess.CompletedProcess(a, 0, json.dumps(doc), ""))
    with pytest.raises(RuntimeError, match="expired"):
        usage.UsagePoller()._access_token()
    doc["claudeAiOauth"]["expiresAt"] = int((time.time() + 3600) * 1000)
    assert usage.UsagePoller()._access_token() == "kc"
