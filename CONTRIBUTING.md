# Contributing

Thanks for helping. Issues and pull requests are welcome.

## Development setup

```bash
pip install -e "./bridge[dev]"     # bridge + pytest + ruff
pip install platformio             # firmware toolchain
```

Opening the repository in VS Code suggests the PlatformIO, Python and Ruff extensions.

## Checks

These are the same checks CI runs on every pull request:

```bash
ruff check .                                   # lint (config in ruff.toml)
cd bridge && pytest -q                         # bridge tests
cd firmware && pio run -e cyd -e cyd2usb       # both firmware variants build
python pets/build.py && git diff --exit-code   # generated pet files are committed and current
```

The tests never touch your real `~/.claude` or `~/.claudegotchi`: `tests/conftest.py` points every path at a temp directory.

## Adding a pet

1. Add a line to `PETS` in `pets/build.py` with an id, name, tier, base, palette and accessories. If none of the existing `BASES`, `PALETTES` or `ACC` fit, add a new one.
2. Run `python pets/build.py` and open `docs/pets-gallery.html` to see it move.
3. Commit the three generated files with your change.

Pets are 16×16 cells and must fit the grid with their accessories; the build fails if they don't. The bridge and the board refer to pets by their position in the list, so after any catalogue change the board must be reflashed together with the bridge update. Saved games keep pet ids, so nothing is lost.

## Screenshots

If your change affects the screen, attach before and after screenshots. Run `claudegotchi stop`, then `claudegotchi --demo`, then `claudegotchi screenshot --tab N`. The images in `docs/images` were made this way.

## Code style

- **Python.** Python 3.10+ and the standard library only, except for `pyserial`. Ruff decides formatting questions.
- **Firmware.** Keep the frame loop cheap: draw only what changed, and avoid heap allocation in the loop.
- **Text on the device.** Never hard-code it: use `T(S_...)` from `firmware/src/i18n.h`, and `t("...")` from `bridge/claudegotchi/i18n.py` on the PC. The built-in fonts are ASCII-only, so translations go without accents.
- **Commits.** Small and focused, with messages in the imperative.

## Ideas

- macOS: find the Keychain item when `CLAUDE_CONFIG_DIR` is set, and test on more Macs (see the known issues in [getting-started.md](docs/getting-started.md#known-issues-on-macos)).
- Linux: start the bridge at login (a systemd user service from `claudegotchi install`).
- More languages: add a column to `firmware/src/i18n.cpp` and to `bridge/claudegotchi/i18n.py`.
- Other boards: CYD variants with a capacitive touch screen, the ESP32-S3 displays.
- Sound on/off and other settings, stored on the board.
