# ClaudeGotchi

**A desk pet for [Claude Code](https://claude.com/claude-code) on a $15 ESP32 touchscreen.**

It thinks while Claude thinks, scurries around while Claude edits your files, and jumps and beeps when Claude needs your permission. It eats the tokens you spend, poops, and collects 51 pets through a gacha. The same screen shows how much of your 5-hour and weekly limits is left, today's token use, and the login codes that land in your inbox.

<p align="center"><img src="docs/images/tour.gif" width="480" alt="Tour of the device screens: the pet working, thinking, asking for permission, celebrating and sleeping, then the usage, today, codes and gacha tabs"></p>

> **Unofficial fan project.** Not affiliated with or endorsed by Anthropic. "Claude" and "Claude Code" are trademarks of Anthropic. Usage limits come from an undocumented endpoint that Claude Code itself uses, and it may change without notice.

## Features

<table>
<tr>
<td width="50%"><img src="docs/images/pet-working.png" alt="The pet walking while Claude edits a file"></td>
<td><b>A pet that mirrors Claude Code.</b> It sleeps when nothing is happening, thinks after you send a prompt, and works while tools run, showing the current one ("Editing pet.cpp"). When Claude needs you it jumps, beeps, and turns the LED red. When the turn ends it celebrates. The sky follows your clock, with sun, moon, stars and clouds, and the backlight dims at night.</td>
</tr>
<tr>
<td><img src="docs/images/pet-waiting.png" alt="The pet jumping with an exclamation mark because Claude asks for permission"></td>
<td><b>Never miss a permission prompt.</b> Claude Code reports permission requests and questions through hooks, so the board alerts you even when the terminal is buried under other windows.</td>
</tr>
<tr>
<td><img src="docs/images/usage.png" alt="Gauges showing 62% of the 5-hour session and 79% of the weekly limit left"></td>
<td><b>Your limits at a glance.</b> It shows the % left of the 5-hour session and of the weekly limit, the model-specific weekly limit, and when each one resets. The pet sweats when the 5-hour limit is almost gone.</td>
</tr>
<tr>
<td><img src="docs/images/today.png" alt="Today's tokens, API-equivalent value, cache, prompts, context and a 7-day chart"></td>
<td><b>Today in tokens.</b> Input, output and cache tokens, what they would have cost on the pay-as-you-go API, prompts, model, current context size, and the last 7 days. It is all read from Claude Code's local transcripts.</td>
</tr>
<tr>
<td><img src="docs/images/codes.png" alt="Two login codes received by email"></td>
<td><b>Login codes from your email (optional).</b> It watches your IMAP inboxes for verification codes and magic links, beeps when one arrives, and when you tap it copies the code to your PC's clipboard or opens the link in your browser.</td>
</tr>
<tr>
<td><img src="docs/images/gacha.png" alt="The gacha screen with the active pet, the collection counter and the Roll button"></td>
<td><b>A real tamagotchi.</b> Each $1 of API-equivalent value you spend is a bite. It gets hungry over time, poops (tap to clean), and gets sad if neglected, but it never dies. Coins buy rolls for <a href="https://danidinogo.github.io/claudegotchi/pets-gallery.html">51 pets in five rarities</a>, from Common (60 %) to Mythic (1 %).</td>
</tr>
</table>

The interface is in English and Spanish, with more languages welcome. It follows your system language, or `GOTCHI_LANG`.

## How it works

```
 Claude Code ── HTTP hooks ──────►┐
 ~/.claude/projects/*.jsonl ──────►│  bridge (Python, your PC) ── USB serial, JSON lines ──► ESP32 (draws)
 Claude usage endpoint ───────────►│                           ◄── touch events ───────────
 IMAP mailboxes (optional) ───────►┘
```

The board only draws. A small Python **bridge** on the PC where you use Claude Code does the rest:
- receives Claude Code's hooks over HTTP;
- reads the local transcripts;
- polls the usage endpoint with Claude Code's own login;
- runs the game.

The board needs no WiFi and stores no credentials. See [architecture](docs/architecture.md) and the [serial protocol](docs/protocol.md).

## Supported hardware

| Board | Status |
|---|---|
| **ESP32-2432S028R** "Cheap Yellow Display", 2.8" ILI9341, a single USB port (USB-C on the tested unit; older ones use micro-USB) | ✅ Tested |
| ESP32-2432S028R "2USB" (ST7789, micro-USB + USB-C) | 🟡 Builds, not tested on hardware yet |
| Capacitive-touch, 3.5", ESP32-S3 boards | ❌ Not yet: see the [porting guide](docs/porting.md) |

| Host | Status |
|---|---|
| Windows | ✅ Tested, autostart included |
| Linux | 🟡 Should work. Run `claudegotchi` at login yourself |
| macOS | 🟡 Tested on one Mac: the usage limits are read from the Keychain, autostart is a LaunchAgent. See the [known issues](docs/getting-started.md#known-issues-on-macos) |

## Quick start

```bash
git clone https://github.com/danidinogo/claudegotchi.git && cd claudegotchi
pip install platformio
cd firmware && pio run -e cyd -t upload && cd ..   # if it can't connect: bash tools/flash.sh cyd + hold BOOT, tap RST
pip install -e ./bridge
claudegotchi install                                # Claude Code hooks (backed up first) + start at login
```

The [step-by-step guide](docs/getting-started.md) covers drivers, the BOOT button dance, touch calibration, mail setup and troubleshooting.

## Commands

| Command | What it does |
|---|---|
| `claudegotchi install` / `uninstall` | Add or remove the Claude Code hooks and the login item (Windows Startup folder, macOS LaunchAgent). Your other hooks are left untouched. |
| `claudegotchi stop` / `restart` | Stop the background bridge (for example to flash the board), or start it again. |
| `claudegotchi -v` | Run in the foreground with debug logs. |
| `claudegotchi --demo` | Run with made-up data and a throwaway game, for screenshots and videos. |
| `claudegotchi screenshot -o pet.png [--tab N]` | Save what the board is showing. It reads the pixels back from the panel. |

The configuration goes in `~/.claudegotchi/.env` (see [`.env.example`](bridge/.env.example)). There you can set the language, a fixed serial port, mailboxes for login codes, and `GOTCHI_OAUTH_REFRESH=1` to let the bridge refresh an expired Claude token itself.

## On the device

- **Swipe** left or right to change tab.
- **Tap the pet** to pet it, and **tap a poop** to clean it.
- **Hold the top bar 3 s** to toggle colour inversion (if the pet isn't orange).
- **Hold the tab bar 3 s** to calibrate the touch.

## Project layout

```
firmware/   PlatformIO project for the ESP32 (C++, TFT_eSPI): UI, pet renderer, day/night scene, i18n
bridge/     Python package `claudegotchi`: hooks server, usage, transcripts, mail, game, serial link, CLI
pets/       pet catalogue source (build.py) → generates the firmware table, the bridge catalogue and the gallery
docs/       getting started, architecture, protocol, hardware, porting, screenshots
tools/      flashing helper for boards whose auto-reset fails
```

## Contributing

New pets, boards, languages and Linux autostart are all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Security reports go through [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
