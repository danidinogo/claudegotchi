"""Screenshots read back from the panel.

The firmware sends every row as "#<y>:<base64>" where the payload is a list of
(run length, colour high byte, colour low byte) triplets in RGB565, then "#end".
"""
from __future__ import annotations

import base64
import struct
import zlib

W, H = 320, 240
PANEL = 0x2944          # tab bar background (config.h C_PANEL), used to detect byte order


def decode(lines: list[bytes], w: int = W, h: int = H) -> list[list[int]]:
    rows = [[0] * w for _ in range(h)]
    for line in lines:
        head, _, payload = line.partition(b":")
        y = int(head.lstrip(b"#"))
        if not 0 <= y < h:
            continue
        data = base64.b64decode(payload)
        x = 0
        for i in range(0, len(data) - 2, 3):
            run, c = data[i], (data[i + 1] << 8) | data[i + 2]
            rows[y][x:x + run] = [c] * run
            x += run
    # TFT_eSPI may hand back byte-swapped pixels: a known pixel tells which.
    if rows[h - 2][1] == ((PANEL & 0xFF) << 8 | PANEL >> 8):
        rows = [[((c & 0xFF) << 8) | (c >> 8) for c in r] for r in rows]
    return rows


def to_png(rows: list[list[int]]) -> bytes:
    h, w = len(rows), len(rows[0])
    raw = bytearray()
    for r in rows:
        raw.append(0)       # filter: none
        for c in r:
            r5, g6, b5 = c >> 11, (c >> 5) & 0x3F, c & 0x1F
            raw += bytes(((r5 * 527 + 23) >> 6, (g6 * 259 + 33) >> 6, (b5 * 527 + 23) >> 6))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
