#!/usr/bin/env bash
# Waits until the board is in download mode (hold BOOT, tap RESET, release BOOT)
# and then flashes it. Usage: tools/flash.sh [env] [port]   (defaults: cyd, auto)
set -u
ENV=${1:-cyd}
PORT=${2:-$(python -c "import serial.tools.list_ports as l;print(next((p.device for p in l.comports() if p.vid in (0x1A86,0x10C4,0x303A)),''))")}
cd "$(dirname "$0")/../firmware"
python -m platformio run -e "$ENV" >/dev/null || exit 1
echo "Esperando modo descarga en $PORT: mantén BOOT, pulsa RESET, suelta BOOT..."
for i in $(seq 1 240); do
  if python -m esptool --port "$PORT" --before no-reset --after no-reset chip-id >/dev/null 2>&1; then
    B=.pio/build/$ENV
    APP0=$(find ~/.platformio/packages/framework-arduinoespressif32/tools/partitions -name boot_app0.bin | head -1)
    python -m esptool --chip esp32 --port "$PORT" --baud 921600 --before no-reset --after hard-reset       write-flash -z 0x1000 "$B/bootloader.bin" 0x8000 "$B/partitions.bin" 0xe000 "$APP0" 0x10000 "$B/firmware.bin"
    exit $?
  fi
  sleep 0.5
done
echo "No se detectó modo descarga"; exit 1
