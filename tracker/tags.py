"""Tags the owner sets by hand on the private page (positive / neutral / negative / unknown).

The website is static, so the page cannot save anything itself. It opens GitHub's "new issue" form already filled in
with the changes, encrypted and authenticated with PRIVATE_KEY (vault.py); the owner presses Create. The next update
reads the open issues with this title, publishes both pages and closes them. Anyone may open an issue, but only one
that decrypts (written with the private link) and was opened by the repository's owner or a collaborator counts: the
others are ignored and left alone, so someone who merely has the private link cannot change a tag. No password or token is on the
website or in the repository.
"""
from __future__ import annotations

import json
import re
import urllib.request
from collections import Counter
from typing import Dict, List, Optional

from . import vault
from .stance import NEGATIVE, NEUTRAL, POSITIVE, UNKNOWN

TITLE = "Cập nhật tag TikTok"  # web/js/app.js writes the same
EDITORS = ("OWNER", "COLLABORATOR")
KEEP = 30 * 86400
CHOICES = (POSITIVE, NEUTRAL, NEGATIVE, UNKNOWN)


def _github(token: str, path: str, method: str = "GET", body: Optional[Dict] = None):
    req = urllib.request.Request("https://api.github.com/repos/" + path, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def message(body: Optional[str]) -> str:
    m = re.search(r"\{[^{}]*\}", body or "")
    return m.group(0) if m else ""


def ours(key: str, text: str) -> bool:
    try:
        vault.unseal(json.loads(text), key)
        return True
    except (ValueError, KeyError, TypeError):
        return False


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


def read(db, key: str, ts: int, repo: str, token: str) -> int:
    """Oldest issue first; those the private page wrote are closed once their tags are in the database."""
    rows = [r for r in _github(token, repo + "/issues?state=open&sort=created&direction=desc&per_page=100")
            if r.get("title") == TITLE and r.get("author_association") in EDITORS and "pull_request" not in r]
    mine = [(r["number"], message(r.get("body"))) for r in reversed(rows)]
    mine = [(n, text) for n, text in mine if ours(key, text)]
    changed = apply(db, key, [text for _, text in mine], ts)
    for n, _ in mine:
        _github(token, "%s/issues/%d" % (repo, n), "PATCH", {"state": "closed"})
    return changed
