"""USB serial link to the display: newline-delimited JSON both ways, auto-reconnect."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable

import serial
import serial.tools.list_ports

log = logging.getLogger(__name__)

# USB-serial chips the supported boards use, most likely first. Espressif native USB
# (ESP32-S3/C3) comes last: it is often some other ESP32 project plugged in.
KNOWN_VIDS = (0x1A86, 0x10C4, 0x303A)   # CH340, CP210x, Espressif native USB


def find_port(preferred: str | None = None) -> str | None:
    if preferred:
        return preferred
    ports = [p for p in serial.tools.list_ports.comports() if p.vid in KNOWN_VIDS]
    ports.sort(key=lambda p: (KNOWN_VIDS.index(p.vid), p.device))
    return ports[0].device if ports else None


class Device(threading.Thread):
    def __init__(self, on_message: Callable[[dict], None], port: str | None = None):
        super().__init__(daemon=True, name="device")
        self.on_message = on_message
        self.preferred = port
        self.ser: serial.Serial | None = None
        self.connected = threading.Event()
        self._wlock = threading.Lock()
        self._shot: list[bytes] | None = None
        self._shot_done = threading.Event()
        self._shot_lock = threading.Lock()

    def screenshot(self, timeout: float = 60, read_hz: int | None = 4_000_000) -> list[bytes] | None:
        """Ask the board for its screen; returns the encoded rows (see screenshot.py).

        The panel is read back at `read_hz`: above ~8 MHz the CYD returns corrupted colours.
        """
        with self._shot_lock:
            self._shot, _ = [], self._shot_done.clear()
            if not self.send({"t": "shot", **({"f": read_hz} if read_hz else {})}):
                self._shot = None
                return None
            ok = self._shot_done.wait(timeout)
            rows, self._shot = self._shot, None
            return rows if ok else None

    def send(self, msg: dict) -> bool:
        if not self.ser:
            return False
        data = (json.dumps(msg, separators=(",", ":"), ensure_ascii=True) + "\n").encode()
        try:
            with self._wlock:
                self.ser.write(data)
            return True
        except (serial.SerialException, OSError) as e:
            log.warning("serial write failed: %s", e)
            self._drop()
            return False

    def _drop(self) -> None:
        self.connected.clear()
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def _open(self) -> bool:
        port = find_port(self.preferred)
        if not port:
            return False
        s = serial.Serial()
        s.port, s.baudrate, s.timeout = port, 115200, 0.5
        s.dtr = False   # on the CYD, DTR/RTS drive BOOT/EN: keep both released
        s.rts = False   # so opening the port does not reset the board
        try:
            s.open()
        except serial.SerialException as e:
            log.debug("cannot open %s: %s", port, e)
            return False
        self.ser = s
        self.connected.set()
        log.info("device connected on %s", port)
        self.on_message({"t": "hello"})     # push full state right away
        return True

    def run(self) -> None:
        while True:
            if not self.ser and not self._open():
                time.sleep(3)
                continue
            try:
                line = self.ser.readline()
            except (serial.SerialException, OSError) as e:
                log.warning("device lost: %s", e)
                self._drop()
                continue
            line = line.strip()
            if line.startswith(b"#") and self._shot is not None:
                if line == b"#end":
                    self._shot_done.set()
                else:
                    self._shot.append(line)
            elif line.startswith(b"{"):
                try:
                    self.on_message(json.loads(line))
                except ValueError:
                    pass
