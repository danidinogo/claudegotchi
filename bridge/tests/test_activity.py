from claudegotchi.activity import Activity, tool_summary


def ev(name, **kw):
    return {"hook_event_name": name, "session_id": kw.pop("sid", "s1"), "cwd": "/home/me/proj", **kw}


def test_no_sessions_means_sleep():
    assert Activity().snapshot()["mood"] == "sleep"


def test_tool_use_is_working_and_permission_wins():
    a = Activity()
    a.handle(ev("PreToolUse", tool_name="Edit", tool_input={"file_path": "/x/pet.cpp"}))
    s = a.snapshot()
    assert s["mood"] == "working" and s["txt"] == "Editing pet.cpp" and s["proj"] == "proj"
    a.handle(ev("PermissionRequest", sid="s2", tool_name="Bash", tool_input={"command": "rm -rf build"}))
    s = a.snapshot()
    assert s["mood"] == "waiting" and s["n"] == 2


def test_stop_celebrates_then_session_end_removes():
    a = Activity()
    a.handle(ev("UserPromptSubmit"))
    assert a.snapshot()["mood"] == "thinking"
    a.handle(ev("Stop"))
    assert a.snapshot()["mood"] == "done"
    a.handle(ev("SessionEnd"))
    assert a.snapshot()["mood"] == "sleep"


def test_tool_summary_shapes():
    assert tool_summary("Bash", {"command": "ls"}) == "$ ls"
    assert tool_summary("mcp__github__create_issue", {}) == "github: create_issue"
    assert tool_summary("WebFetch", {"url": "https://docs.example.com/a"}) == "Web: docs.example.com"


def test_screenshot_rle_roundtrip():
    import base64

    from claudegotchi import screenshot

    rows = []
    for y in range(screenshot.H):
        color = screenshot.PANEL if y >= 200 else 0xF800
        data = bytes([255, color >> 8, color & 0xFF, 65, color >> 8, color & 0xFF])
        rows.append(f"#{y}:".encode() + base64.b64encode(data))
    px = screenshot.decode(rows)
    assert px[0][0] == 0xF800 and px[239][319] == screenshot.PANEL
    png = screenshot.to_png(px)
    assert png.startswith(b"\x89PNG") and len(png) < 5000


def test_spanish_texts(monkeypatch):
    from claudegotchi import i18n

    monkeypatch.setattr(i18n, "LANG", "es")
    assert tool_summary("Edit", {"file_path": "a/b.py"}) == "Editando b.py"
    monkeypatch.setenv("GOTCHI_LANG", "es-ES")
    assert i18n.detect() == "es"
    monkeypatch.setenv("GOTCHI_LANG", "klingon")
    assert i18n.detect() == "en"


def test_find_port_prefers_usb_serial_chips(monkeypatch):
    from types import SimpleNamespace

    from claudegotchi import device
    ports = [SimpleNamespace(device="COM5", vid=0x303A), SimpleNamespace(device="COM3", vid=None),
             SimpleNamespace(device="COM7", vid=0x1A86)]
    monkeypatch.setattr(device.serial.tools.list_ports, "comports", lambda: ports)
    assert device.find_port() == "COM7"
    assert device.find_port("COM9") == "COM9"
