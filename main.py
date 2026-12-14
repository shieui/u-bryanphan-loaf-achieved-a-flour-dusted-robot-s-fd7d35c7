#!/usr/bin/env python3
"""Loaf Achieved: copy the pre-rendered picture to /output/entry.png.

The art is pre-rendered (art.png, beside this file) so judging needs
nothing but the Python standard library: no image libraries, no
external binaries. Before copying, the PNG is validated from its raw
bytes -- signature, IHDR dimensions and the contest's size caps -- so
a corrupt or oversized asset fails loudly instead of silently
shipping an invalid entry.

Path handling is deliberately forgiving: art.png is looked for beside
this file first and then in the working directory, and if /output
cannot be created or written (a plain local run, say) the picture
falls back to ./output/entry.png. The write itself is atomic -- bytes
land in a temp file in the destination directory and are renamed
into place -- so a reader never sees a half-copied PNG.
"""

import os
import struct
import sys
import tempfile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 1_048_576  # 1 MiB gate cap
MAX_SIDE = 1024        # gate cap, pixels per side


def png_dimensions(data):
    """Return (width, height) parsed from the PNG IHDR chunk.

    Layout: 8-byte signature, then the first chunk is
    length(4) + type(4)="IHDR" + width(4) + height(4) + ...
    Raises ValueError on anything that is not a well-formed PNG head.
    """
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE):
        raise ValueError("art.png: missing PNG signature")
    chunk_type = data[12:16]
    if chunk_type != b"IHDR":
        raise ValueError(f"art.png: first chunk is {chunk_type!r}, not IHDR")
    width, height = struct.unpack(">II", data[16:24])
    if width == 0 or height == 0:
        raise ValueError(f"art.png: degenerate dimensions {width}x{height}")
    return width, height


def validate(data):
    """Enforce the gate: whole PNG, at most 1 MiB and 1024x1024."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"art.png: {len(data)} bytes exceeds {MAX_BYTES}")
    width, height = png_dimensions(data)
    if width > MAX_SIDE or height > MAX_SIDE:
        raise ValueError(f"art.png: {width}x{height} exceeds {MAX_SIDE}px cap")
    # A complete PNG ends with the IEND chunk (type + CRC).
    if b"IEND" not in data[-16:]:
        raise ValueError("art.png: no IEND chunk, file looks truncated")
    return width, height


def find_art():
    """Locate art.png: beside this file, else in the working directory."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "art.png"),
                      os.path.join(os.getcwd(), "art.png")):
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError(
        f"art.png not found beside main.py ({here}) or in {os.getcwd()}")


def destination():
    """Pick the output path, honouring an override, then /output.

    ENTRY_PNG overrides everything (handy for local testing). The
    judged path is /output/entry.png; when /output is not writable
    (local run without privileges) fall back to ./output/entry.png.
    """
    override = os.environ.get("ENTRY_PNG")
    if override:
        return override
    try:
        os.makedirs("/output", exist_ok=True)
        if os.access("/output", os.W_OK):
            return "/output/entry.png"
    except OSError:
        pass
    return os.path.join(os.getcwd(), "output", "entry.png")


def write_atomic(path, data):
    """Write data to path via a temp file + rename in the same dir."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".entry-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main():
    try:
        src = find_art()
        with open(src, "rb") as fh:
            data = fh.read()
        width, height = validate(data)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    dest = destination()
    write_atomic(dest, data)
    print(f"wrote {dest} ({width}x{height}, {len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
