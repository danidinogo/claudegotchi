# Supporting another board

How much work a new board takes depends on how different it is from the ESP32-2432S028R. The bridge doesn't care about the board: anything that speaks the [serial protocol](protocol.md) works.

| The new board has… | Effort | What to change |
|---|---|---|
| Same ESP32, same 320×240 resolution, XPT2046 resistive touch, different panel driver or pins | **Small** (one `[env]` block) | Build flags in `platformio.ini` |
| A different touch controller (capacitive CST816/CST820/GT911, FT6x36) | **Medium** | The touch reading in `main.cpp` |
| A different resolution (480×320, 240×240…) | **Medium to large** | Layout constants and the screen coordinates in `ui.cpp` |
| A different chip (ESP32-S3, C3) | **Small to medium** | `board =`, pins, and checking DMA and PSRAM |

## 1. Same family: new `[env]`

The display is configured entirely through TFT_eSPI build flags, with no `User_Setup.h`. Copy one of the environments and change what differs:

```ini
[env:myboard]
build_flags =
    ${env.build_flags}
    -DST7789_DRIVER=1          ; or ILI9341_2_DRIVER, ILI9341_DRIVER, ST7796_DRIVER...
    -DTFT_RGB_ORDER=TFT_BGR    ; if red and blue are swapped
    -DTFT_INVERSION_OFF=1      ; or flip it at runtime: hold the top bar 3 s
```

Pins live in the shared `[env]` block (`TFT_*`, `TOUCH_*`) and in `firmware/src/config.h` (LED, speaker, backlight). If your board wires them differently, override the flags in your env. The touch calibration defaults are the `TOUCH_X_MIN`… flags; users can recalibrate on the device.

Also add the env to the CI matrix in `.github/workflows/ci.yml` and a row to the table in [getting-started.md](getting-started.md).

## 2. Another touch controller

All touch input goes through two functions in `main.cpp`. Everything above them (taps, swipes, long presses, calibration) works in screen coordinates.

- `rawPoint(rx, ry)` returns an averaged raw reading while the finger is down.
- `toPoint(rx, ry, x, y)` maps it to screen coordinates using the calibration.

A capacitive controller already reports screen coordinates. Read it over I²C in `rawPoint` and make `toPoint` an identity mapping (or a rotation), and skip calibration.

## 3. Another resolution

The scene, the pet and the sprites are sized from constants, but the UI screens are laid out for 320×240:

- `config.h`: `SCR_W`, `SCR_H`, `TOPBAR_H`, `TABBAR_Y`, `STATUS_Y`. The pet area and the tab widths follow from these.
- `scene.cpp`: sky, ground and stars follow `SCR_W` and the stage constants. The sun and moon arc uses a fixed height.
- `ui.cpp`: the gauges, the Today rows, the code rows and the gacha layout use hand-placed coordinates.

On a larger panel the simplest route is to keep the 320×240 layout and centre it. A proper layout per size is welcome as a pull request.

The pet sprite is 176×128 px at 8 px per cell (`PET_UNIT`). On 480×320, `PET_UNIT = 12` gives a bigger pet. The sprite needs `PET_SPR_W × PET_SPR_H × 2` bytes twice, which is still fine.

## 4. Another chip

- **ESP32-S3.** Change `board =`, check that the pins are free, and keep `-DUSE_HSPI_PORT` only if it applies.
- **Boards with native USB** (S3, C3) enumerate with VID `0x303A`, which the bridge already auto-detects.
- **DMA.** If DMA misbehaves, build with `-DPET_DMA=0` to fall back to plain sprite pushes.

## Testing a port

1. Run `pio run -e myboard` to check that it builds.
2. On the board:
   - Colours: the pet must be orange.
   - Touch: tap each tab, and hold the tab bar 3 s to calibrate.
   - Sound: a beep when Claude needs permission.
   - LED: red while it waits, green when it finishes.
3. With the bridge running in demo mode (`claudegotchi --demo`), save a screenshot of every tab with `claudegotchi screenshot --tab N` and attach them to the pull request.
