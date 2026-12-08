# Getting started

From an unopened board to a pet reacting to Claude Code. It takes about 15 minutes.

## 1. Get a supported board

| Board | Status | Build env |
|---|---|---|
| **ESP32-2432S028R** (2.8" 320×240, ILI9341, resistive touch, a single USB port, USB-C or micro-USB) | ✅ Tested | `cyd` |
| **ESP32-2432S028R "2USB"** (same, ST7789 panel, micro-USB + USB-C) | 🟡 Builds; not tested on hardware yet | `cyd2usb` |
| ESP32-2432S028**C** (capacitive touch) | ❌ Not yet: needs a driver for its capacitive touch controller | n/a |
| Other "CYD" sizes (3.5" ESP32-3248S035, 2.4" ESP32-2432S024…) or ESP32-S3 displays | ❌ Not yet. See [porting.md](porting.md) | n/a |

The ESP32-2432S028R is sold as "Cheap Yellow Display" or "ESP32 2.8 inch TFT touch" on AliExpress and Amazon, for about $12–20. If the listing shows a yellow PCB with a single USB port (USB-C or micro-USB), you have the tested board. If yours has two USB ports, use `cyd2usb`, and please [open an issue](../../issues) to say whether it works.

You also need a **data** USB cable. Some cables only carry power; if the PC doesn't see the board, try another one.

## 2. Install the tools

You need **Python 3.10+** and **Git**. Then:

```bash
pip install platformio
git clone https://github.com/danidinogo/claudegotchi.git
cd claudegotchi
```

On Windows, if the board doesn't show up as a COM port, install the [CH340 driver](https://www.wch-ic.com/downloads/CH341SER_EXE.html).

As an alternative, open the folder in VS Code and accept the recommended extensions (PlatformIO, Python). The PlatformIO toolbar can then build and upload the firmware.

## 3. Flash the firmware

Plug the board in and run:

```bash
cd firmware
pio run -e cyd -t upload
```

If esptool stops at `Connecting...` or reports `Wrong boot mode`, the board's auto-reset didn't work, which is common on these boards. In that case:

```bash
cd ..
bash tools/flash.sh cyd
```

When it says it is waiting, **hold BOOT, tap RST, then release BOOT**. It flashes as soon as the chip answers.

After a reset, the board shows the pet asleep and the message "Waiting for the bridge...".

## 4. Install the bridge

```bash
pip install -e ./bridge
claudegotchi install
```

`install` does two things, and you can undo both with `claudegotchi uninstall`:

1. **It adds HTTP hooks to `~/.claude/settings.json`.** It saves a backup first and keeps your existing hooks. Claude Code then reports every event to the bridge at `127.0.0.1:47615`. Sessions that are already open pick up the hooks after a restart.
2. **It starts the bridge at login and starts it now.** On Windows it adds a script to the Startup folder; on macOS a LaunchAgent (`~/Library/LaunchAgents/com.claudegotchi.bridge.plist`). On Linux, run `claudegotchi` yourself or add a systemd user service.

Within a few seconds the board turns its link dot green and shows your limits.

## 5. Check that it works

- **Pet tab.** Send a prompt in Claude Code: the pet should start thinking, then working. When Claude asks for permission it jumps and beeps.
- **Usage tab.** It shows your 5-hour and weekly limits. If they stay as `--`, open the log at `~/.claudegotchi/bridge.log`:
  - `expired`: use Claude Code once so it refreshes its token, or set `GOTCHI_OAUTH_REFRESH=1` (see below).
  - no credentials file: on Linux and Windows, log in to Claude Code once. On macOS the bridge reads them from the Keychain (`Claude Code-credentials`); if macOS asks whether `security` may read that item, choose **Always Allow**.
- **Health check.** `curl http://127.0.0.1:47615/` returns the current mood.

## 6. Fine-tune on the device

- **Touch is off.** Hold the tab bar for 3 seconds, then tap the two crosses.
- **Colours look wrong.** If the pet isn't orange, hold the top bar for 3 seconds to toggle colour inversion.

Both settings are saved on the board.

## 7. Optional settings

Copy `bridge/.env.example` to `~/.claudegotchi/.env` and edit it:

| Setting | What it does |
|---|---|
| `GOTCHI_LANG` | `en` or `es`. By default the system language, else English. |
| `GOTCHI_PORT` | Pin the serial port, if auto-detection picks the wrong one. |
| `GOTCHI_OAUTH_REFRESH=1` | The bridge refreshes an expired Claude token itself. Off by default: Claude Code refreshes it when you use it. Ignored on macOS: the bridge never writes to the Keychain. |
| `GOTCHI_MAIL_ACCOUNTS` and `GOTCHI_MAIL_<NAME>_*` | IMAP mailboxes to watch for login codes. With Gmail, use an [app password](https://myaccount.google.com/apppasswords) and `imap.gmail.com`. |

Restart the bridge after editing: `claudegotchi restart`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "No connection to the PC" on the board | The bridge isn't running or can't open the port. Close the serial monitor or anything else using the port, and check the log. |
| `port 47615 busy` in the log | A bridge is already running. Only one can run at a time. |
| Upload fails with "port busy" | The bridge keeps the port open. Run `claudegotchi stop`, flash, then `claudegotchi restart`. |
| The pet never reacts to Claude Code | Check that `~/.claude/settings.json` has the `http://127.0.0.1:47615/hook` hooks, and restart Claude Code. |
| Taps land in the wrong place | Recalibrate: hold the tab bar for 3 s. |

### Known issues on macOS

macOS support has been tested on a single Mac so far. If you hit one of these, a report or a PR is welcome (see [CONTRIBUTING.md](../CONTRIBUTING.md)).

| Issue | Workaround |
|---|---|
| macOS asks whether `security` may use the "Claude Code-credentials" Keychain item. The bridge reads your Claude login through `/usr/bin/security`, and the item may only trust Claude Code. | Choose **Always Allow**. If you clicked Deny, open Keychain Access, find "Claude Code-credentials", and add `/usr/bin/security` under **Access Control**. |
| The usage tab stays at `--` and the log says `no Claude Code credentials in the Keychain`, while you use a custom `CLAUDE_CONFIG_DIR`. Claude Code may then store the login under a different Keychain item name, which the bridge doesn't look for yet. | Run `security dump-keychain \| grep "Claude Code-credentials"` to find the item's real name, and open an issue with it. Without `CLAUDE_CONFIG_DIR` the default name is used. |
| `GOTCHI_OAUTH_REFRESH=1` has no effect. The bridge never writes to the Keychain. | Use Claude Code now and then: it refreshes the token itself. |

## Screenshots of your own device

```bash
claudegotchi screenshot -o pet.png               # needs the bridge running
claudegotchi screenshot --tab 1 -o usage.png
```

To avoid showing your real data, run `claudegotchi stop`, then `claudegotchi --demo`. It uses made-up numbers and a throwaway game. Then add `--mood thinking` (or `sleep`, `working`, `waiting`, `done`) to the screenshot command.
