"""Every post's engagement, kept after the post drops out of the latest five on the Social tab.

One setting per network, ``posts_<network>``: {post key: {the post, its last read numbers, ``seen`` (when they were
read), ``followers`` at that time, ``days``: {"YYYY-MM-DD" (Vietnam): the day's last numbers, in FIELDS order}}}.
A post's numbers are only read while its network still lists it, so an old post keeps the numbers of ``seen``.
TikTok is not here: tiktok.py already keeps the whole channel.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from . import talk
from .util import norm_title

VN = timezone(timedelta(hours=7))
FIELDS = {"facebook": ("reactions", "comments", "shares"), "instagram": ("likes", "comments"),
          "x": ("views", "likes", "reposts", "replies", "quotes", "bookmarks"),
          "threads": ("likes", "replies", "reposts", "quotes", "shares")}
META = ("url", "at", "text", "kind", "reel", "collab")
FB_SAME = 8 * 86400  # Facebook gives no post ID and dates like "1w": the same words within 8 days are one post


def _fb_key(kept: Dict, post: Dict, used: set) -> Optional[str]:
    words, at = norm_title(post.get("text"))[:80], post.get("at")
    if not at:
        return None
    near = [(abs(k["at"] - at), key) for key, k in kept.items() if key not in used
            and norm_title(k.get("text"))[:80] == words and abs(k["at"] - at) <= (FB_SAME if words else 86400)]
    return min(near)[1] if near else "fb" + hashlib.sha256(("%s|%d" % (words, at)).encode()).hexdigest()[:12]


def keep(db, network: str, posts: List[Dict], read_at: int, followers: Optional[int]) -> int:
    """Merge the posts just read into the history; returns how many posts are new to it."""
    fields = FIELDS.get(network)
    if not fields or not posts or not read_at:
        return 0
    kept = db.get_setting("posts_" + network, {}) or {}
    day = datetime.fromtimestamp(read_at, VN).date().isoformat()
    used, new, changed = set(), 0, False
    for p in posts:
        key = _fb_key(kept, p, used) if network == "facebook" else p.get("id")
        values = [p.get(f) for f in fields]
        if not key or key in used or all(v is None for v in values):
            continue
        used.add(key)
        old = kept.get(key)
        if old and read_at < old["seen"]:
            continue
        rec = dict(old or {"id": key, "days": {}})
        # A number missing in this reading keeps its last value.
        values = [rec.get(f) if v is None else v for f, v in zip(fields, values)]
        rec.update({f: v for f, v in zip(fields, values)})
        rec.update({m: p[m] for m in META if p.get(m) is not None})
        if old and network == "facebook":
            rec["at"] = old["at"]  # Facebook's dates get coarser as a post ages: the first one is the closest
        rec.update(rounded=bool(p.get("rounded")), seen=read_at, followers=followers or rec.get("followers"),
                   days=dict(rec["days"], **{day: values}))
        new += not old
        if rec != old:
            kept[key], changed = rec, True
    if changed:
        db.set_setting("posts_" + network, kept)
    return new


def link(db, links: List) -> int:
    """Facebook links given in the config: [[the post's first words, its link]] put on the kept posts they belong to
    (Facebook only shows the link of its newest post)."""
    kept, n = db.get_setting("posts_facebook", {}) or {}, 0
    for start, url in links:
        for p in kept.values():
            if norm_title(start) and norm_title(p.get("text")).startswith(norm_title(start)) and not p.get("url"):
                p["url"] = url
                n += 1
    if n:
        db.set_setting("posts_facebook", kept)
    return n


def fb_url(db, post: Dict) -> Optional[str]:
    """The kept link of a Facebook post that is no longer the newest."""
    kept = db.get_setting("posts_facebook", {}) or {}
    key = _fb_key(kept, post, set())
    return (kept.get(key) or {}).get("url")


def view(db, network: str, interactions) -> Dict:
    """What the website shows for one network: every kept post, newest first."""
    rows, said = [], talk.view(db, network)
    for p in (db.get_setting("posts_" + network, {}) or {}).values():
        vals = [p.get(f) for f in interactions]
        total = sum(v or 0 for v in vals) if any(v is not None for v in vals) else None
        rows.append(dict(p, interactions=total, days=[[d, *p["days"][d]] for d in sorted(p["days"])],
                         talk=said.get(p["id"]),
                         er=total / p["followers"] if total is not None and p.get("followers") else None))
    rows.sort(key=lambda p: -(p.get("at") or 0))
    return {"network": network, "fields": list(FIELDS[network]), "posts": rows}


def times(db, network: str) -> List[int]:
    """When every known post was made, oldest first: the kept ones, and those of 29/11–28/12/2026 that older versions
    of the website still had (posts_before.json, [[when, post ID or, on Facebook, its first words]])."""
    kept = db.get_setting("posts_" + network, {}) or {}
    out = [k["at"] for k in kept.values() if k.get("at")]
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "posts_before.json"), encoding="utf-8") as f:
        before = json.load(f).get(network) or []
    words = [(norm_title(k.get("text"))[:30], k["at"]) for k in kept.values() if k.get("at")] if network == "facebook" else []
    for at, key in before:
        if key not in kept and not any(w == key[:30] and abs(t - at) <= FB_SAME for w, t in words):
            out.append(at)
    return sorted(out)
