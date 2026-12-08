# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""16-bit greyscale PNG files (the displacement maps "Blender to Daz" writes; plan item 8.3).

Standard library only: one IDAT stream, filter type 0 on every row, no interlacing. read_gray16() reads only files of
this shape (what write_gray16() writes), for tests and checks.
"""

import array
import struct
import sys
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PNGError(Exception):
    pass


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def encode_gray16(width, height, values):
    """PNG bytes of a width x height image; values: width * height integers 0..65535, rows top to bottom."""
    if width <= 0 or height <= 0 or len(values) != width * height:
        raise PNGError(f"{len(values)} values for {width} x {height}")
    a = array.array("H", values)
    if sys.byteorder == "little":
        a.byteswap()  # PNG samples are big-endian
    return encode_gray16_raw(width, height, a.tobytes())


def encode_gray16_raw(width, height, raw):
    """encode_gray16() from the samples as big-endian bytes (numpy: values.astype(">u2").tobytes())."""
    if width <= 0 or height <= 0 or len(raw) != 2 * width * height:
        raise PNGError(f"{len(raw)} bytes of samples for {width} x {height}")
    raw = bytes(raw)
    row = 2 * width
    body = b"".join(b"\x00" + raw[y * row:(y + 1) * row] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 16, 0, 0, 0, 0)  # 16-bit greyscale
    return SIGNATURE + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(body, 6)) + _chunk(b"IEND", b"")


def write_gray16(path, width, height, values):
    with open(path, "wb") as f:
        f.write(encode_gray16(width, height, values))
    return path


def read_gray16(path):
    """(width, height, values) of a file write_gray16() wrote."""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(SIGNATURE):
        raise PNGError(f"{path}: not a PNG file")
    pos, idat, header = 8, b"", None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + n
    if header is None or header[2:] != (16, 0, 0, 0, 0):
        raise PNGError(f"{path}: not a 16-bit greyscale PNG without interlacing")
    width, height = header[:2]
    raw = zlib.decompress(idat)
    row = 2 * width + 1
    if len(raw) != row * height or any(raw[y * row] != 0 for y in range(height)):
        raise PNGError(f"{path}: rows are not filter type 0")
    a = array.array("H", b"".join(raw[y * row + 1:(y + 1) * row] for y in range(height)))
    if sys.byteorder == "little":
        a.byteswap()
    return width, height, a
