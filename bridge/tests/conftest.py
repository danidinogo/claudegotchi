import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never touch the real ~/.claudegotchi or ~/.claude while testing."""
    from claudegotchi import game, install, usage

    monkeypatch.setattr(game, "STATE_FILE", tmp_path / "game.json")
    monkeypatch.setattr(install, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(install, "AGENT", tmp_path / "LaunchAgents" / "com.claudegotchi.bridge.plist")
    monkeypatch.setattr(install, "HOME", tmp_path / ".claudegotchi")
    monkeypatch.setattr(usage, "CREDS", tmp_path / ".credentials.json")
    monkeypatch.delenv("GOTCHI_OAUTH_REFRESH", raising=False)
    return tmp_path


@pytest.fixture(autouse=True)
def english(monkeypatch):
    """Tests assert English texts whatever the machine's locale."""
    from claudegotchi import i18n

    monkeypatch.setattr(i18n, "LANG", "en")
