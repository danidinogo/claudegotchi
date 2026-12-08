"""Wire ClaudeGotchi into Claude Code and the login session.

  claudegotchi install      add HTTP hooks to ~/.claude/settings.json + autostart at login
                            (Windows: Startup folder; macOS: a LaunchAgent)
  claudegotchi uninstall    undo both

The settings file is backed up first, existing hooks are left untouched and
running the installer twice changes nothing.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home() / ".claudegotchi"
SETTINGS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "settings.json"
PORT = int(os.environ.get("GOTCHI_HTTP_PORT", 47615))
URL = f"http://127.0.0.1:{PORT}/hook"
EVENTS = ["SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse",
          "PostToolUseFailure", "PermissionRequest", "Notification", "Stop", "StopFailure"]
STARTUP = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/ClaudeGotchi.vbs"
AGENT_LABEL = "com.claudegotchi.bridge"
AGENT = Path.home() / "Library/LaunchAgents" / f"{AGENT_LABEL}.plist"


def launch_agent_plist() -> str:
    """macOS LaunchAgent: start at login, restart after a crash but not after `stop`."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{AGENT_LABEL}</string>
  <key>ProgramArguments</key><array><string>{sys.executable}</string><string>-m</string><string>claudegotchi</string></array>
  <key>WorkingDirectory</key><string>{HOME}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>StandardErrorPath</key><string>{HOME / "launchd.err"}</string>
</dict></plist>
"""


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def _edit_launch_agent(remove: bool) -> None:
    domain = f"gui/{os.getuid()}"
    _launchctl("bootout", f"{domain}/{AGENT_LABEL}")
    if remove:
        AGENT.unlink(missing_ok=True)
        print("autostart removed")
        return
    HOME.mkdir(exist_ok=True)
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_text(launch_agent_plist(), encoding="utf-8")
    print(f"autostart: {AGENT}")
    time.sleep(1)  # let a bridge we just booted out release its port
    out = _launchctl("bootstrap", domain, str(AGENT))
    print("bridge started (log: ~/.claudegotchi/bridge.log)" if out.returncode == 0
          else f"could not start the bridge: {out.stderr.strip()}")


def is_ours(group: dict) -> bool:
    return any(h.get("type") == "http" and h.get("url") == URL for h in group.get("hooks", []))


def edit_settings(remove: bool) -> None:
    doc = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    if SETTINGS.exists():
        backup = SETTINGS.with_name(f"settings.json.bak-gotchi-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(SETTINGS, backup)
        print(f"backup: {backup}")
    hooks = doc.setdefault("hooks", {})
    for ev in EVENTS:
        groups = [g for g in hooks.get(ev, []) if not is_ours(g)]
        if not remove:
            groups.append({"hooks": [{"type": "http", "url": URL, "timeout": 2}]})
        if groups:
            hooks[ev] = groups
        else:
            hooks.pop(ev, None)
    if not hooks:
        doc.pop("hooks")
    SETTINGS.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(("removed" if remove else "added") + f" ClaudeGotchi hooks in {SETTINGS}")


def edit_autostart(remove: bool) -> None:
    if sys.platform == "darwin":
        _edit_launch_agent(remove)
        return
    if sys.platform != "win32":
        print("autostart: only automated on Windows and macOS; add `claudegotchi` to your login items")
        return
    if remove:
        STARTUP.unlink(missing_ok=True)
        print("autostart removed")
        return
    HOME.mkdir(exist_ok=True)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    STARTUP.write_text(
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.CurrentDirectory = "{HOME}"\r\n'
        f'sh.Run """{pythonw}"" -m claudegotchi", 0, False\r\n',
        encoding="utf-8")
    print(f"autostart: {STARTUP}")
    start_background()


def start_background() -> None:
    """Start the background bridge (Windows, or macOS once installed); elsewhere run `claudegotchi` yourself."""
    if sys.platform == "darwin" and AGENT.exists():
        _launchctl("kickstart", f"gui/{os.getuid()}/{AGENT_LABEL}")
        print("bridge started (log: ~/.claudegotchi/bridge.log)")
        return
    if sys.platform != "win32":
        print("start it with: claudegotchi")
        return
    HOME.mkdir(exist_ok=True)
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw), "-m", "claudegotchi"], cwd=HOME, creationflags=0x08000000)
    print("bridge started (log: ~/.claudegotchi/bridge.log)")

