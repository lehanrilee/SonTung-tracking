"""Find the user's installed fonts by their internal (OpenType) family names.

Safari only exposes built-in system fonts to web pages, so instead of relying on
CSS ``local()`` alone, the server also serves the font files it finds in the
usual macOS font folders. Nothing is copied into the repository.
"""
from __future__ import annotations

import os
import struct
import threading
from typing import Dict, Optional

FONT_DIRS = [
    os.path.expanduser("~/Library/Fonts"),
    "/Library/Fonts",
    "/System/Library/Fonts/Supplemental",
]
FONT_EXT = (".ttf", ".otf", ".ttc")

# role -> (family name, want weights?)
ROLES = {
    "heading": "1FTV VIP Besides",
    "subheading": "SCCTLM Nha Trang Duo Display",
    "body": "Be Vietnam Pro",
}
_WEIGHTS = [
    ("extralight", 200), ("extra light", 200), ("ultralight", 200), ("semibold", 600), ("semi bold", 600),
    ("demibold", 600), ("extrabold", 800), ("extra bold", 800), ("ultrabold", 800),
    ("thin", 100), ("light", 300), ("medium", 500), ("bold", 700), ("black", 900), ("heavy", 900),
]


def _parse_name_table(t: bytes) -> Dict[int, str]:
    _fmt, count, string_offset = struct.unpack(">HHH", t[:6])
    names: Dict[int, str] = {}
    preferred: Dict[int, bool] = {}
    for i in range(count):
        pid, _eid, lid, nid, length, offset = struct.unpack(">HHHHHH", t[6 + i * 12:18 + i * 12])
        if nid not in (1, 2, 4, 6, 16, 17):
            continue
        raw = t[string_offset + offset:string_offset + offset + length]
        if pid in (0, 3):
            s = raw.decode("utf-16-be", "replace")
        elif pid == 1:
            s = raw.decode("mac_roman", "replace")
        else:
            continue
        english = pid == 3 and lid == 0x409
        if nid not in names or (english and not preferred.get(nid)):
            names[nid] = s
            preferred[nid] = english
    return names


def font_names(path: str) -> Dict[int, str]:
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            if len(head) < 12:
                return {}
            if head[:4] == b"ttcf":
                f.seek(12)
                (first,) = struct.unpack(">I", f.read(4))
                f.seek(first)
                head = f.read(12)
            (num_tables,) = struct.unpack(">H", head[4:6])
            directory = f.read(16 * num_tables)
            for i in range(num_tables):
                tag, _sum, offset, length = struct.unpack(">4sIII", directory[i * 16:(i + 1) * 16])
                if tag == b"name":
                    f.seek(offset)
                    return _parse_name_table(f.read(length))
    except (OSError, struct.error, ValueError):
        pass
    return {}


def _weight(subfamily: str) -> int:
    s = (subfamily or "").lower()
    for word, w in _WEIGHTS:
        if word in s:
            return w
    return 400


class FontRegistry:
    """Scans font folders once (in the background) and maps roles to files."""

    def __init__(self, dirs=None):
        self.dirs = dirs or FONT_DIRS
        self.files: Dict[str, str] = {}
        self.ready = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self.scan, name="font-scan", daemon=True).start()

    def scan(self) -> None:
        found: Dict[str, str] = {}
        wanted = {v.lower(): k for k, v in ROLES.items()}
        for d in self.dirs:
            try:
                entries = sorted(os.listdir(d))
            except OSError:
                continue
            for name in entries:
                if not name.lower().endswith(FONT_EXT):
                    continue
                path = os.path.join(d, name)
                names = font_names(path)
                family = (names.get(16) or names.get(1) or "").strip()
                role = wanted.get(family.lower())
                if not role:
                    continue
                sub = (names.get(17) or names.get(2) or "Regular")
                if role == "body":
                    key = "body-%d%s" % (_weight(sub), "i" if "italic" in sub.lower() else "")
                else:
                    key = role
                found.setdefault(key, path)
        self.files = found
        self.ready.set()

    def path_for(self, key: str) -> Optional[str]:
        self.ready.wait(timeout=20)
        return self.files.get(key)
