"""What people say most under his posts outside TikTok (tiktok.py has its own): words and phrases (words.py) from a
sample of each post's public comments, the ones the network itself puts first.

One setting, ``talk``: {network: {post key: {"tried", "at", "read": comments read, "total": comments the post has,
"words": [[word, people]]}}}. Only the counted words are kept, never a comment or who wrote it.
Runs only on GitHub Actions, a few posts per refresh. A network that refuses rests: an hour, then twice as long each
time, a day at most; the others go on.
Facebook only gives the link of its newest post, so a post has words from the time it was the newest.
Not read (tried on 30/12/2026, signed out): Threads shows no reply at all; Instagram shows 12 comments per post, too few
for any word to come back, and answers "too many requests" at the third post.
"""
from __future__ import annotations

import re
import time
from typing import Callable, Dict, List, Tuple

from . import social, words

HOUR, DAY = 3600, 86400
PAUSE = 2.0          # between two posts of one network
YT_RUN, YT_PAGES = 8, 5     # YouTube: videos per refresh, pages of 100 comments each (1 quota unit a page, 10.000 a day)
X_RUN, X_PAGES = 3, 3       # X: posts per refresh, pages of replies each (about 20 to 35 a page)
FB_RUN = 1                  # Facebook: posts per refresh (one page of 4 MB, 10 comments)
Comments = Tuple[List[Tuple[str, str]], int]  # [(who, text)], how many the post has (None: unknown)


def plain(text: str) -> str:
    """A comment without the accounts it mentions."""
    return re.sub(r"@[\w.\-]+", " ", text or "")


def due(ts: int, posted: int, tried: int) -> bool:
    """Read once, then again every day in the first week, every week in the first month, every month after that."""
    age = ts - (posted or 0)
    return ts - (tried or 0) >= (1 if age < 7 * DAY else 7 if age < 30 * DAY else 30) * DAY


def refresh(db, network: str, items: List[Tuple[str, int]], read: Callable[[str], Comments], ts: int, most: int) -> str:
    """``items``: [(post key, when it was posted)]. Returns one line for the log."""
    every = db.get_setting("talk", {}) or {}
    rests = every.setdefault("rests", {})
    if ts < rests.get(network, {}).get("until", 0):
        return "%s nghỉ" % network
    kept = every.setdefault(network, {})
    todo = sorted((i for i in items if due(ts, i[1], kept.get(i[0], {}).get("tried", 0))),
                  key=lambda i: (kept.get(i[0], {}).get("tried", 0), -(i[1] or 0)))[:most]
    done = 0
    for n, (key, _) in enumerate(todo):
        if n:
            time.sleep(PAUSE)
        row = kept.setdefault(key, {})
        row["tried"] = ts
        try:
            found, total = read(key)
        except Exception as e:  # optional source: never break tracking
            row["error"] = str(e)[:120]
            if isinstance(e, social.Blocked) or not getattr(e, "one_post", False):
                again = rests.get(network, {}).get("n", 0)
                rests[network] = {"n": again + 1, "until": ts + min(HOUR * 2 ** again, DAY), "why": str(e)[:120]}
                row["tried"] = 0  # not the post's fault: first in line after the rest
                break
            continue
        row.pop("error", None)
        rests.pop(network, None)
        done += 1
        if found:
            row.update(at=ts, read=len(found), total=total, words=words.top((w, plain(t)) for w, t in found))
    db.set_setting("talk", every)
    return "%s %d/%d%s" % (network, done, len(todo), " (%s)" % rests[network]["why"] if network in rests else "")


def view(db, network: str) -> Dict[str, Dict]:
    """{post key: what the website shows}."""
    rows = (db.get_setting("talk", {}) or {}).get(network) or {}
    return {k: {f: r.get(f) for f in ("at", "read", "total", "words")} for k, r in rows.items() if r.get("at")}


# ------------------------------------------------------------------ one refresh of everything
def run(db, yt, ts: int) -> None:
    log = []
    if yt is not None and getattr(yt, "api_key", None):
        rows = {r["id"]: r for r in db.yt_videos() if r["active"] and r["kind"] and not r["upcoming"]}
        log.append(refresh(db, "youtube", [(v, r["published_at"] or 0) for v, r in rows.items()],
                           lambda v: (yt.comments(v, YT_PAGES), rows[v]["comments"]), ts, YT_RUN))
    x = db.get_setting("posts_x", {}) or {}
    handle = ((db.get_setting("social_state", {}) or {}).get("x") or {}).get("handle") or ""
    log.append(refresh(db, "x", [(k, p.get("at")) for k, p in x.items()],
                       lambda k: social.fetch_x_replies(k, handle, X_PAGES), ts, X_RUN))
    every = db.get_setting("talk", {}) or {}
    if not every.get("fb_own"):  # until 30/12/2026 the words of a Facebook post were mixed with other posts' comments
        every.pop("facebook", None)
        db.set_setting("talk", dict(every, fb_own=True))
    fb = {k: p for k, p in (db.get_setting("posts_facebook", {}) or {}).items() if p.get("url")}  # posts.py: "url"
    log.append(refresh(db, "facebook", [(k, p.get("at")) for k, p in fb.items()],
                       lambda k: (social.fetch_fb_comments(fb[k]["url"]), fb[k].get("comments")), ts, FB_RUN))
    print("talk: " + " · ".join(log), flush=True)
