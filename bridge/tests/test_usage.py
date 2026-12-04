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
