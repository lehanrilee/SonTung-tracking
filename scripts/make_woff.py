#!/usr/bin/env python3
"""Wrap an OpenType/TrueType font into WOFF 1.0 (stdlib only) for the website.

Usage: python3 scripts/make_woff.py INPUT.otf OUTPUT.woff [--meta metadata.xml]
"""
from __future__ import annotations

import struct
import sys
import zlib


def to_woff(data: bytes, metadata: bytes = b"") -> bytes:
    flavor, num_tables = struct.unpack(">IH", data[:6])
    entries = []
    for i in range(num_tables):
        tag, checksum, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        entries.append((tag, checksum, data[offset:offset + length]))
    entries.sort(key=lambda e: e[0])

    header_size, entry_size = 44, 20
    offset = header_size + entry_size * num_tables
    directory, blobs = [], []
    total_sfnt = 12 + 16 * num_tables
    for tag, checksum, table in entries:
        packed = zlib.compress(table, 9)
        stored = packed if len(packed) < len(table) else table
        directory.append(struct.pack(">4sIIII", tag, offset, len(stored), len(table), checksum))
        pad = (-len(stored)) % 4
        blobs.append(stored + b"\0" * pad)
        offset += len(stored) + pad
        total_sfnt += len(table) + (-len(table)) % 4

    meta_offset = meta_length = meta_orig = 0
    meta_blob = b""
    if metadata:
        meta_blob = zlib.compress(metadata, 9)
        meta_offset, meta_length, meta_orig = offset, len(meta_blob), len(metadata)
        offset += len(meta_blob)
    header = struct.pack(">IIIHHIHHIIIII", 0x774F4646, flavor, offset, num_tables, 0, total_sfnt,
                         1, 0, meta_offset, meta_length, meta_orig, 0, 0)
    return header + b"".join(directory) + b"".join(blobs) + meta_blob


def main(argv) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    meta = b""
    if "--meta" in argv:
        with open(argv[argv.index("--meta") + 1], "rb") as f:
            meta = f.read()
    with open(argv[1], "rb") as f:
        woff = to_woff(f.read(), meta)
    with open(argv[2], "wb") as f:
        f.write(woff)
    print("%s → %s (%d bytes)" % (argv[1], argv[2], len(woff)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
