"""Small shared helpers: time, Spotify link parsing, title normalisation."""
from __future__ import annotations

import re
import time
import unicodedata
from typing import Optional, Tuple

_REF_RE = re.compile(
    r"(?:open\.spotify\.com/(?:intl-[A-Za-z-]+/)?(?:embed/)?|spotify:)"
    r"(artist|track|album)[/:]([A-Za-z0-9]{22})"
)
_BARE_ID_RE = re.compile(r"^[A-Za-z0-9]{22}$")
SHORT_LINK_RE = re.compile(r"https?://(?:spotify\.link|spotify\.app\.link)/\S+")


def now() -> int:
    return int(time.time())


def parse_spotify_ref(text: str) -> Tuple[Optional[str], Optional[str]]:
    """Return ``(kind, id)`` for a Spotify URL/URI (artist/track/album)."""
    if not text:
        return None, None
    m = _REF_RE.search(text.strip())
    if m:
        return m.group(1), m.group(2)
    return None, None


def is_bare_id(text: str) -> bool:
    return bool(_BARE_ID_RE.match((text or "").strip()))


def norm_title(s: Optional[str]) -> str:
    s = unicodedata.normalize("NFC", s or "").lower().strip()
    return re.sub(r"\s+", " ", s)


def dig(obj, *path):
    """Safely walk nested dicts: dig(d, "a", "b") -> d["a"]["b"] or None."""
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def to_int(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
