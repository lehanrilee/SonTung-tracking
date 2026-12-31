"""TikTok clips about the artists compared at an event (countdown.py, tab "Sự kiện"): the ones posted in the last 48 hours.

Nothing is asked twice here: the TikTok tab (tiktok.py) reads the newest posts of a list of accounts and what is listed
under hashtags, slowly and one at a time; the hashtags' own pages (countdown.py, every 15 minutes) list clips as well. ``Watch`` is shown all of it, whoever posted it, and keeps the clips whose
caption names one of the artists; only the artists' own channels ("own") are left out. When TikTok refuses, that tab
rests and so does this.

The tab's own list was made for Sơn Tùng, fan pages included. So that the others are looked for too, it also reads the
news pages of config "news" and each artist's "fans" (config, then whoever is met posting about them, FANS at most).
They still are not the same number for everyone: "channels" says how many were read for each, and the verdict
(countdown.py) does not count a lead that comes with many more of them.

``name_match`` and ``unless`` (config) are looked for in the caption without accents, spaces and signs ("#moa#": as a word
of its own). For a name that someone else has too (SOOBIN and Soobin of TXT), the rest of the caption decides: ``unless``
or Korean writing points to the other one, ``needs`` (his songs, shows, the artists around him) to ours. Vietnamese alone
proves nothing, TXT has fans here too. Neither: the clip is left out and only counted ("unclear"). A clip that names two
artists counts for both.

The covers of the clips shown are kept as pictures "cd:<clip>" (TikTok's own links to them, "pic", expire in two days).

Setting "countdown_clips" (the first event) or "event_clips:<id>": {"clips", "unclear", "at", "rule", "channels"}.
"""
from __future__ import annotations

import re
import time
from typing import Dict, List

from . import social, tiktok

HOUR = 3600
WINDOW = 48 * HOUR
DETAILS, STALE = 3, 3 * HOUR  # clips no longer on a page's first screen: this many read again per update
HOT, HOT_STALE = 5, HOUR - 120  # the most viewed of each artist come first, and sooner
SHOWN = 10  # the page opens with 5
COVERS = 12  # pictures fetched per update at most (from TikTok's picture server, not its website)
FANS = 14
RECENT = 45 * 24 * HOUR  # who posted about an artist that recently is worth reading
COUNTS = ("views", "likes", "comments", "shares")


def judge(artist: Dict, text: str) -> str:
    """"yes", "no" or "unclear": the caption is about this artist."""
    low = tiktok.fold(text)
    low += " " + "".join("#%s#" % tiktok.fold(w) for w in re.findall(r"\w+", text))
    if not re.search(artist["name_match"], low) or artist.get("unless") and re.search(artist["unless"], low):
        return "no"
    if not artist.get("needs"):
        return "yes"
    if re.search(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]", text):
        return "no"
    return "yes" if re.search(artist["needs"], low) else "unclear"


def away(shows: List[Dict], text: str) -> bool:
    """The text names one of these shows, but its night in another city or on another date ("elsewhere", unless "here")."""
    low = tiktok.fold(text)
    return any(s.get("elsewhere") and re.search(s["match"], low) and re.search(s["elsewhere"], low)
               and not (s.get("here") and re.search(s["here"], low)) for s in shows)


def on_stage(cfg: Dict, artist: Dict, text: str) -> bool:
    """A clip about the artist also names their own show of the event ("stage": the show's hashtag), or a countdown
    without naming another of the shows."""
    named = set()
    for s in cfg.get("shows") or []:
        low = tiktok.fold(text)
        if s.get("not"):
            low = re.sub(s["not"], "|", low)
        if s.get("brand") and re.search(s["brand"], low):
            named.add(s["tag"])
    return artist.get("stage") in named or not named and bool(re.search("countdown|demnguoc", tiktok.fold(text)))


def judge_again(cfg: Dict, state: Dict) -> None:
    """The rule for a name changed: what was kept under the old one is judged by the new one."""
    rule = [[a.get(k) for k in ("tag", "name_match", "unless", "needs", "match", "elsewhere", "here")] for a in cfg["artists"] + cfg.get("shows", [])]
    if state.get("rule") == rule:
        return
    state["rule"] = rule
    for k in ("tags", "accounts", "rests"):  # kept by an earlier way of looking
        state.pop(k, None)
    old, state["clips"], state["channels"] = state.get("clips") or {}, {}, {}
    for c in old.values():
        keep(cfg, state, c)


def keep(cfg: Dict, state: Dict, row: Dict, main: bool = False) -> List[str]:
    """``main``: the TikTok tab already found that it is about Sơn Tùng."""
    if away(cfg.get("shows") or [], row.get("text") or ""):
        (state.get("clips") or {}).pop(row["id"], None)
        return []
    said = {a["tag"]: "yes" if main and a.get("main") else judge(a, row.get("text") or "") for a in cfg["artists"]}
    for tag, is_ in said.items():
        if is_ == "unclear":
            state.setdefault("unclear", {}).setdefault(tag, {})[row["id"]] = row["at"]
    about = [tag for tag, is_ in said.items() if is_ == "yes"]
    if about:
        clips = state.setdefault("clips", {})
        old = clips.get(row["id"], {})
        views = max((v for v in (old.get("views"), row.get("views")) if v is not None), default=None)  # a hashtag's page may know a newer count
        clips[row["id"]] = dict({k: v for k, v in old.items() if k in ("pic", "tried")}, **dict(row, about=about, views=views))
    return about


class Watch:
    """Handed to tiktok.refresh: ``accounts`` to read with its own, ``see`` for every list of posts it gets."""

    def __init__(self, db, battles: List[Dict], ts: int):
        self.db, self.ts, self.accounts, self.active = db, ts, [], {}
        self.battles = [b for b in battles if b.get("artists")]
        self.states = {b["clips_key"]: db.get_setting(b["clips_key"], {}) or {} for b in self.battles}
        for b in self.battles:
            state = self.states[b["clips_key"]]
            judge_again(b, state)
            seen = state.setdefault("channels", {})
            self.accounts += b.get("news") or []
            for a in b["artists"]:
                if not a.get("main"):  # his are the TikTok tab's own list
                    met = sorted((h for h, c in seen.items() if ts - c.get("about", {}).get(a["tag"], 0) <= RECENT), key=lambda h: -seen[h]["about"][a["tag"]])
                    self.accounts += list(dict.fromkeys((a.get("fans") or []) + met))[:FANS]
            for h, c in seen.items():
                self.active[h] = max([self.active.get(h, 0), *c.get("about", {}).values()])
        self.accounts = list(dict.fromkeys(self.accounts))

    def see(self, handle: str, rows: List[Dict], read: bool = True) -> None:
        """``rows``: {"id", "at", "text", counts}. ``read``: the account itself was read, not a clip met elsewhere."""
        for b in self.battles:
            if handle.lower() in [a["own"].lower() for a in b["artists"] if a.get("own")]:
                continue
            state = self.states[b["clips_key"]]
            channel = state["channels"].get(handle, {})
            for r in rows:
                if not r.get("at") or not 0 <= self.ts - r["at"] <= RECENT:
                    continue
                known = (state.get("clips") or {}).get(r["id"], {})
                row = dict({k: r[k] if r.get(k) is not None else known.get(k) for k in COUNTS}, id=r["id"], at=r["at"], text=(r.get("text") or "")[:300],
                           handle=handle, read=self.ts if r.get("likes") is not None else known.get("read", 0))
                recent = self.ts - r["at"] <= WINDOW
                for tag in keep(b, state if recent else {}, row):
                    about = channel.setdefault("about", {})
                    about[tag] = max(r["at"], about.get(tag, 0))
                    self.active[handle] = max(r["at"], self.active.get(handle, 0))
            if read:
                channel["read"] = state["at"] = self.ts
            if channel:
                state["channels"][handle] = channel

    def posts(self, handle: str, items: List[Dict]) -> None:
        """The newest posts of an account, TikTok's full records."""
        self.see(handle, [p for p in map(social.tiktok_post, items) if p])
        for state in self.states.values():
            for it in items:
                if str(it.get("id")) in (state.get("clips") or {}) and tiktok.cover_url(it):
                    state["clips"][str(it["id"])]["pic"] = tiktok.cover_url(it)

    def listed(self, videos: List[Dict]) -> None:
        """Clips under a hashtag (TikTok's embed): caption and views only, the other counts come from the clip's page."""
        for v in videos:
            if v.get("authorUniqueId") and str(v.get("id")).isdigit():
                self.see(v["authorUniqueId"], [{"id": str(v["id"]), "at": social.tt_video_time(str(v["id"])), "text": v.get("desc"),
                                                "views": social._int(v.get("playCount"))}], read=False)

    def finish(self) -> None:
        """After the TikTok tab: its clips are taken over, a few old counts are read again, and the lot is saved."""
        tab = self.db.get_setting("tt_listen", {}) or {}
        mentions, page = tab.get("mentions") or {}, (tab.get("rests") or {}).get("page") or {}
        left = 0 if self.ts < page.get("until", 0) else DETAILS
        for b in self.battles:
            state = self.states[b["clips_key"]]
            own = [a["own"].lower() for a in b["artists"] if a.get("own")]
            clips = state.setdefault("clips", {})
            for v, m in mentions.items():
                if m.get("views") is not None and m["handle"].lower() not in own and m.get("checked", 0) >= clips.get(v, {}).get("read", 0):
                    keep(b, state, dict({k: m.get(k) for k in COUNTS}, id=v, at=m["at"], text=(m.get("text") or "")[:300], handle=m["handle"], read=m["checked"]), main=True)
                    about = state["channels"].setdefault(m["handle"], {}).setdefault("about", {})
                    for tag in clips.get(v, {}).get("about", []):
                        about[tag] = max(m["at"], about.get(tag, 0))
            for h, a in (tab.get("accounts") or {}).items():  # when the tab read them, before this event was measured too
                if h in state["channels"] and a.get("read"):
                    state["channels"][h]["read"] = max(a["read"], state["channels"][h].get("read", 0))
            for v in [v for v, c in clips.items() if self.ts - c["at"] > WINDOW]:
                del clips[v]
            state["unclear"] = {t: {v: at for v, at in seen.items() if self.ts - at <= WINDOW} for t, seen in (state.get("unclear") or {}).items()}
            state["channels"] = {h: c for h, c in state["channels"].items() if self.ts - max([c.get("read", 0), *c.get("about", {}).values()]) <= RECENT}
            hot = {c["id"] for a in b["artists"] for c in recent(b, state, a["tag"], self.ts)[:HOT]}
            asked = {v: max(c.get("read", 0), c.get("tried", 0)) for v, c in clips.items()}
            for c in sorted(clips.values(), key=lambda c: (c["id"] not in hot, asked[c["id"]], -(c.get("views") or 0))):
                if not left:
                    break
                if self.ts - asked[c["id"]] < (HOT_STALE if c["id"] in hot else STALE):
                    continue
                left, c["tried"] = left - 1, self.ts
                time.sleep(tiktok.PAUSE)
                try:
                    it = tiktok.fetch_video(c["handle"], c["id"]) or {}
                    p = social.tiktok_post(it)
                except social.SocialError:
                    left = 0  # refused: not again before the next update
                    break
                if p:
                    c.update({k: p.get(k) for k in COUNTS}, read=self.ts, pic=tiktok.cover_url(it) or c.get("pic"))
            self.covers(b, state)
            self.db.set_setting(b["clips_key"], state)
            print("countdown clips: %s · đọc lúc %s" % (" · ".join("%s %d clip %d view %d kênh (%d clip %d view cùng show)" % (
                a["tag"], v["count"], v["views"], v["channels"], v["stage"]["count"], v["stage"]["views"]) for a in b["artists"] for v in [view(self.db, b, a["tag"], self.ts)]),
                time.strftime("%H:%M %d/%m", time.gmtime(state["at"] + 7 * HOUR)) if state.get("at") else "chưa"), flush=True)
        if self.battles:
            self.db.keep_pictures("cd:", ["cd:" + c["id"] for e in self.db.get_setting("events_config", []) or [] if e["battle"]
                                          for c in shortlist(e["battle"], self.db.get_setting(e["battle"]["clips_key"], {}) or {}, self.ts)])

    def covers(self, b: Dict, state: Dict) -> None:
        """Pictures of the clips the page may show: the TikTok tab's copy, else TikTok's own."""
        left, have = COVERS, {p["id"] for p in self.db.q("SELECT id FROM pictures WHERE substr(id, 1, 3) IN ('cd:', 'tt:')")}
        for c in shortlist(b, state, self.ts):
            if "cd:" + c["id"] in have:
                continue
            if "tt:" + c["id"] in have:
                self.db.save_picture("cd:" + c["id"], self.db.pictures("tt:" + c["id"])[0]["data"])
            elif c.get("pic") and left:
                left -= 1
                row = {"id": c["id"]}
                tiktok.store_cover(self.db, row, c["pic"], "cd:")
                if not row.get("cover"):
                    c.pop("pic")  # expired: until the clip is read again


def recent(cfg: Dict, state: Dict, tag: str, ts: int) -> List[Dict]:
    """The clips about one artist, the most viewed first."""
    if ts > cfg["until"]:  # over: the page keeps the 48 hours of the last reading
        ts = state.get("at") or ts
    return sorted((c for c in (state.get("clips") or {}).values() if tag in c["about"] and c.get("views") is not None
                   and ts - c["at"] <= WINDOW), key=lambda c: -c["views"])


def shortlist(cfg: Dict, state: Dict, ts: int) -> List[Dict]:
    """The clips that may be listed; twice as many as are, because the public page leaves some out."""
    return list({c["id"]: c for a in cfg.get("artists") or [] for c in recent(cfg, state, a["tag"], ts)[:2 * SHOWN]}.values())


def total(rows: List[Dict]) -> Dict:
    return dict({k: sum(c.get(k) or 0 for c in rows) for k in COUNTS}, count=len(rows))


def short(c: Dict) -> Dict:
    return {k: c.get(k) for k in ("id", "handle", "at", "text") + COUNTS}


def view(db, cfg: Dict, tag: str, ts: int, hide=lambda c: False) -> Dict:
    """``hide``: clips counted but not listed."""
    state = db.get_setting(cfg["clips_key"], {}) or {}
    rows = recent(cfg, state, tag, ts)
    if ts > cfg["until"]:
        ts = state.get("at") or ts
    top = [short(c) for c in rows if not hide(c)][:SHOWN]
    for c in top:
        if db.q("SELECT id FROM pictures WHERE id=?", ("cd:" + c["id"],)):
            c["cover"] = "data/cd/%s.jpg" % c["id"]
    artist = next((a for a in cfg.get("artists") or [] if a["tag"] == tag), {})
    fans = artist.get("fans") or []
    channels = sum(1 for h, c in (state.get("channels") or {}).items() if c.get("read")
                   and (h in (cfg.get("news") or []) or h in fans or tag in c.get("about", {})))
    return dict(total(rows), at=state.get("at"), channels=channels, stage=total([c for c in rows if on_stage(cfg, artist, c.get("text") or "")]), top=top,
                unclear=sum(ts - at <= WINDOW for at in (state.get("unclear") or {}).get(tag, {}).values()))
