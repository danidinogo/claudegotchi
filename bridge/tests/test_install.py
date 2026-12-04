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
