import json

from claudegotchi import install

MINE = {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}


def test_hooks_are_added_once_and_removed_cleanly():
    install.SETTINGS.write_text(json.dumps({"model": "x", "hooks": MINE}))
    install.edit_settings(remove=False)
    install.edit_settings(remove=False)    # idempotent
    doc = json.loads(install.SETTINGS.read_text())
    assert len(doc["hooks"]["Stop"]) == 2
    assert all(len(doc["hooks"][e]) == 1 for e in install.EVENTS if e != "Stop")
    install.edit_settings(remove=True)
    doc = json.loads(install.SETTINGS.read_text())
    assert doc == {"model": "x", "hooks": MINE}


def test_macos_launch_agent_is_written_and_removed(monkeypatch):
    calls = []
    monkeypatch.setattr(install.sys, "platform", "darwin")
    monkeypatch.setattr(install.time, "sleep", lambda s: None)
    monkeypatch.setattr(install, "_launchctl", lambda *a: calls.append(a) or
                        install.subprocess.CompletedProcess(a, 0, "", ""))
    install.edit_autostart(remove=False)
    plist = install.AGENT.read_text()
    assert "<string>com.claudegotchi.bridge</string>" in plist and "<string>-m</string>" in plist
    assert [c[0] for c in calls] == ["bootout", "bootstrap"]
    install.edit_autostart(remove=True)
    assert not install.AGENT.exists()
