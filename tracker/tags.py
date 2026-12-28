"""Tags the owner sets by hand on the private page (positive / neutral / negative / unknown).

The website is static, so the page cannot save anything itself: it leaves each change, encrypted and authenticated
with PRIVATE_KEY (vault.py), in a mailbox on ntfy.sh whose name also comes from that key. The next update reads it and
publishes both pages. Without the private link nobody can find the mailbox, read a change or forge one, and no
password or token is on the website or in the repository.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import urllib.request
from collections import Counter
from typing import Dict, List

from . import vault
from .stance import NEGATIVE, NEUTRAL, POSITIVE, UNKNOWN

NTFY = "https://ntfy.sh/"
KEEP = 30 * 86400
CHOICES = (POSITIVE, NEUTRAL, NEGATIVE, UNKNOWN)


def mailbox(key: str) -> str:
    return "tt" + hmac.new(vault._b64d(key.strip()), b"tags", hashlib.sha256).hexdigest()[:40]


def fetch(key: str) -> List[str]:
    """The messages of the last 12 hours (ntfy.sh keeps them that long)."""
    with urllib.request.urlopen(NTFY + mailbox(key) + "/json?poll=1&since=12h", timeout=20) as r:
        rows = [json.loads(line) for line in r.read(2_000_000).decode("utf-8").splitlines() if line.strip()]
    return [r["message"] for r in rows if r.get("event") == "message" and r.get("message")]


def apply(db, key: str, messages: List[str], ts: int) -> int:
    """Keep the owner's latest choice for each video; whatever is not theirs is ignored. Only counts are logged."""
    tags: Dict[str, Dict] = {i: t for i, t in (db.get_setting("tt_tags", {}) or {}).items() if ts - t["at"] < KEEP}
    changed, skipped = 0, Counter()
    for text in messages:
        try:
            sent = vault.unseal(json.loads(text), key)
            for m in sent if isinstance(sent, list) else [sent]:
                vid, choice, at = str(m["id"]), m["is"], int(m["at"])
                if choice not in CHOICES or not vid.isdigit() or not ts - KEEP < at <= ts + 3600:
                    skipped["không hợp lệ"] += 1
                elif at > tags.get(vid, {}).get("at", 0):
                    tags[vid] = {"is": choice, "at": at}
                    changed += 1
        except (ValueError, KeyError, TypeError) as e:
            skipped[type(e).__name__] += 1
    print("tags: %d tin, %d tag đổi, đang giữ %d%s" % (len(messages), changed, len(tags), " · bỏ qua %s" % dict(skipped) if skipped else ""), flush=True)
    db.set_setting("tt_tags", tags)
    return changed


def read(db, key: str, ts: int) -> int:
    return apply(db, key, fetch(key), ts)
