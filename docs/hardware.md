# Hardware

## Board

**ESP32-2432S028R**, the "Cheap Yellow Display": an ESP32-WROOM-32 (4 MB flash), a 2.8" 320×240 SPI TFT, an XPT2046 resistive touch controller, an RGB LED, a connector for an optional 8 Ω speaker (not included; without one the board is silent) and a light sensor.

| Variant | Panel | PlatformIO env |
|---|---|---|
| A single USB port (USB-C or micro-USB) | ILI9341 | `cyd` (default) |
| USB-C + micro-USB | ST7789 | `cyd2usb` |

Pins (both variants):

| Function | Pins |
|---|---|
| TFT (HSPI) | MISO 12, MOSI 13, SCLK 14, CS 15, DC 2, backlight 21 (PWM) |
| Touch (VSPI) | CLK 25, MOSI 32, MISO 39, CS 33, IRQ 36 |
| RGB LED (active low) | R 4, G 16, B 17 |
| Speaker | 26 |

The display driver is configured entirely through build flags in `platformio.ini`, so TFT_eSPI's `User_Setup.h` stays untouched.

## Flashing

```bash
cd firmware
pio run -e cyd -t upload
```

On many boards the auto-reset circuit fails to enter download mode, and esptool reports `Wrong boot mode` or times out. In that case:

```bash
tools/flash.sh cyd          # builds, then waits up to 2 min for download mode
```

Then do the button dance: hold **BOOT**, tap **RST**, release **BOOT**. The script flashes as soon as the chip answers.

The bridge keeps the serial port open, so run `claudegotchi stop` before flashing and `claudegotchi restart` afterwards.

## Panel colours and touch

- **Colour inversion.** Some panels show inverted colours. Hold the top bar for 3 s to toggle inversion. The pet should be orange (terracotta).
- **Touch calibration.** Hold the tab bar for 3 s and tap the two crosses.

Both settings are stored in NVS (namespace `gotchi`) and survive reflashing. The default calibration is set with `TOUCH_X_MIN` and the related build flags.

## Power and brightness

The board runs from the USB port of the PC, which also carries the data. The backlight follows the time of day:

- full during the day, dimmer at night;
- full brightness for 30 s after a touch, or while Claude is waiting for you;
- almost off after 5 minutes of sleep without a touch.
