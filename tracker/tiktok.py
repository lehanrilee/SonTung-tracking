"""The TikTok tab, read from TikTok's own public pages: no login, no browser, no typed-in numbers.

- every video of the channel, with all its counts: the feed TikTok's website loads for a creator (social.tiktok_feed);
- hashtags and sounds: TikTok's official embeds, which print the totals ("videoCount", "viewCount");
- what is being said about Sơn Tùng M-TP: recent posts whose caption or hashtags name him, on the accounts that often
  post about him (config "tiktok.accounts", plus every author met under the hashtags) and under event hashtags. New
  accounts and topics are picked up alone. TikTok's own search answers with a captcha: it is not used;
- what people say most under each video of the channel (words.py): a sample of its comments, the ones TikTok lists
  first. Only the counted words are kept, never a comment or who wrote it.

Gentle on purpose: one request at a time, two seconds apart, and each part of the site is left alone for an hour,
then two, four… up to a day when it answers "too many requests" or keeps refusing. The last numbers stay (with their
time) meanwhile. Only the update machine on GitHub reads it, never the owner's own computer (engine.py).
"""
from __future__ import annotations

import calendar
import json
import os
import re
import time
import unicodedata
from collections import Counter
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

from . import social, words

ROOT = "https://www.tiktok.com"
VERSION = 3
HOUR = 3600
DAY = 24 * HOUR
EVERY = 1800                 # the channel's newest videos (one request): every 30 minutes
FEED_FULL = 3 * HOUR         # the whole channel (about 11 requests)
LISTEN_EVERY = HOUR          # what is being said about him
STALE = 6 * HOUR             # hashtags and sounds: each read again after 6 hours
WINDOW, KEEP = 48 * HOUR, 96 * HOUR  # posts about him: the page compares 48 hours with the 48 before
BUDGET, FIRST_BUDGET = 200, 400  # seconds for one refresh; the very first one reads everything once
WARNINGS = 5                 # messages sent to the owner at most per run (the rest is in the private alert list)
PAUSE = 2.0                  # between two requests
REFUSALS = 2                 # refused twice in a row (or told "too many requests" once): leave it alone for a while
TAGS_RUN, SOUNDS_RUN, TOPICS_RUN, ACCOUNTS_RUN, DETAILS_RUN = 4, 4, 5, 14, 6
ACCOUNT_PAGES = 4            # an account's newest posts, back to its last reading (~15 per page)
CANDIDATE = 45 * DAY         # who posted about him that recently is worth following …
VIRAL = 1_000_000            # … or whoever had a post about him with that many views, however old
TALK_RUN = 5                 # videos whose comments are read per refresh …
TALK_PAGES, TALK_COUNT = 4, 50  # … about 200 comments each (4 requests)
FOLLOWED = 80                # accounts followed at most, besides those in the config

TAGS = ("sontungmtp", "sơntùngmtp", "sơntungmtp", "sontung_mtp", "son_tung_mtp", "sơn_tùng_mtp", "skysontungmtp",
        "sontungmtpsky", "sontungm_tp", "sontungmtp_winmtp_skymtp", "sontungmtp💙", "sontungmtp☁", "sontungmtp🖤",
        "sontungmtp💗", "mtp", "mtptalent", "mtpperformance", "mtpmusic", "mtpnguyễn")
# TikTok's official sounds of his songs (only which ones; every count is read from TikTok). New ones are added
# when a video uses them (official()).
SOUNDS = {
    "7706720078184876038": "SUPERCAR", "7376201443362342928": "Đừng Làm Trái Tim Anh Đau",
    "7641539894133835792": "Come My Way", "7659523196060272641": "Come My Way (softer version)",
    "6715281121359169538": "Hãy Trao Cho Anh", "7224128604890990593": "MAKING MY WAY",
    "7341324147446974465": "Chúng Ta Của Tương Lai", "6711407890030135297": "Ấn Nút Nhớ... Thả Giấc Mơ",
    "6711369208237656066": "Âm Thầm Bên Em", "6844457329514006530": "Có Chắc Yêu Là Đây",
    "6711369177141086209": "Tiến Lên Việt Nam Ơi", "6956245494246950913": "Muộn Rồi Mà Sao Còn",
    "6709400008216545281": "Nơi Này Có Anh", "7282013191339886593": "Em Của Ngày Hôm Qua",
    "6907560318550067201": "Chúng Ta Của Hiện Tại", "6709402723298576386": "Chạy Ngay Đi",
    "6711291952177874945": "Chạy Ngay Đi - Onionn Remix", "7088242813267085313": "THERE'S NO ONE AT ALL",
    "7282013191339902977": "Buông Đôi Tay Nhau Ra", "7278374345549940738": "Nơi Này Có Anh - Remix",
    "6835883718301714433": "Hãy Trao Cho Anh (Sky Tour 2019)",
    "6835883717706156033": "Em Của Ngày Hôm Qua (Sky Tour 2019)",
    "6835883717215389698": "Chắc Ai Đó Sẽ Về (Sky Tour 2019)",
}
# Videos TikTok only opens in Vietnam ("cross_border_violation"): the updater runs abroad. Tried again once
# a day; their numbers come from the owner's computer in Vietnam (scripts/tiktok-vn.py), or the page shows none.
VIETNAM_ONLY = ("7721727200453741845", "7716902960659172629", "7715310053145791745", "7715066185410383124",
                "7714692296062553365", "7611427723935812885")
# Marked by TikTok as restricted content ("isContentClassified"): left out of the channel's list and shown without
# numbers to anyone signed out, in Vietnam too. Its page is tried again once a day.
LOGIN_ONLY = ("7652742614004845844",)
GENERIC = re.compile(r"^(xuhuong|xh$|fyp|foryou|viral|trend|tiktok|video|capcut|music$|nhac|amnhac|vpop$|sky$|skymtp$|"
                     r"mtp$|mtpentertainment$|idol|concert$|edit|giaitri|hot$|vietnam$|hanoi$)")


class Refused(social.SocialError):
    """TikTok did not answer with the page's data (bot check…)."""


class Resting(Exception):
    """That part of TikTok refused lately: not asked now."""


def fold(s: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d")))


def related(text: str) -> bool:
    """The caption (words or hashtags) names him."""
    low = unicodedata.normalize("NFC", text.lower())
    return "sontung" in fold(text) or "@capyboiii_7" in low or bool(re.search(r"\bm-?tp\b|\bsếp tùng\b", low))


def hashtags(text: str) -> List[str]:
    return list(dict.fromkeys(re.findall(r"#(\w+)", text.lower())))


def topic_tags(rows: List[Dict], extra=()) -> List[str]:
    """Hashtags worth looking under: the owner's own (config), then those most used next to Sơn Tùng lately."""
    n = Counter(t for r in rows for t in hashtags(r.get("text") or "")
                if len(t) > 3 and not GENERIC.match(fold(t)) and t not in TAGS)
    return list(dict.fromkeys(list(extra) + [t for t, _ in n.most_common(20)]))


def official(music: Optional[Dict], songs: Dict[str, str]) -> Optional[str]:
    """The song's name when ``music`` is an official sound credited to him whose title is in his catalogue."""
    if not isinstance(music, dict) or music.get("original") is not False:
        return None
    if not re.fullmatch(r"\d{15,21}", str(music.get("id"))):
        return None
    artists = re.split(r"[,;&、]|\s+(?:x|feat\.?)\s+", music.get("authorName") or "", flags=re.I)
    if not any(fold(a) == "sontungmtp" for a in artists):
        return None
    return songs.get(fold(music.get("title")))


def parse_embed(page: str) -> Dict:
    """TikTok's official embed of a hashtag or a sound: {"info": totals, "videos": [...]}."""
    m = re.search(r'<script id="__FRONTITY_CONNECT_STATE__"[^>]*>(.*?)</script>', page, re.S)
    try:
        data = json.loads(m.group(1))["source"]["data"] if m else {}
    except (ValueError, KeyError, TypeError):
        data = {}
    d = next((v for k, v in data.items() if k.startswith("/embed/") and isinstance(v, dict)), {})
    return {"info": d.get("embedInfo") or {}, "videos": d.get("videoList") or [], "found": bool(d)}


def fetch_embed(path: str) -> Dict:
    status, page = social.http_get(ROOT + path, social.NAVIGATE, timeout=15)
    if status in (400, 404):  # TikTok has no such hashtag / no longer shows this sound
        return {"info": {}, "videos": [], "found": False}
    d = parse_embed(page) if status == 200 else {}
    if not d.get("found"):
        raise Refused("HTTP %s" % status)
    return d


def fetch_video(handle: str, vid: str) -> Optional[Dict]:
    """A video's own page: TikTok's full record, or None when it is deleted, private or closed to this country."""
    status, page = social.http_get(social.TT_VIDEO % (handle, vid), social.NAVIGATE, timeout=15)
    d = social._rehydration(page, "webapp.video-detail") if status == 200 else None
    if not d:
        raise Refused("HTTP %s" % status)
    it = (d.get("itemInfo") or {}).get("itemStruct") or {}
    return it if int(it.get("createTime") or 0) else None  # restricted: an empty record


def fetch_comments(vid: str, cursor: int) -> Dict:
    """The comments TikTok's website shows under a video, in its own order (the most relevant first), signed out."""
    status, page = social.http_get("%s/api/comment/list/?aid=1988&aweme_id=%s&count=%d&cursor=%d" % (
        ROOT, vid, TALK_COUNT, cursor), {"Referer": ROOT + "/"}, timeout=15)
    try:
        d = json.loads(page) if status == 200 else None
    except ValueError:
        d = None
    if not isinstance(d, dict) or d.get("status_code") != 0:
        raise Refused("HTTP %s" % status)
    return d


def said(c: Dict) -> str:
    """A comment's text without the accounts it mentions."""
    text = c.get("text") or ""
    for x in c.get("text_extra") or []:
        name = x.get("user_unique_id") or ""
        if name:
            text = text.replace("@" + name, " ")
    return re.sub(r"@[\w.]+", " ", text)


def by_hand(rows: Dict) -> Tuple[Dict[str, Dict], List[str]]:
    """config "tiktok.by_hand": what the owner read in their own TikTok app, for a video whose numbers TikTok shows to
    signed-in people only: {id: {"views": "3.2M", "likes": "251.4K", "read": "2026-12-30 23:10"}} (Vietnam time).
    → ({id: {"views": 3200000, …, "at": when}}, the ids that could not be read)."""
    out, wrong = {}, []
    for vid, r in rows.items():
        try:
            row = {"at": int(calendar.timegm(time.strptime(r["read"], "%Y-%m-%d %H:%M"))) - 7 * HOUR}
            for k in ("views", "likes", "comments", "shares", "saves"):
                if r.get(k) not in (None, ""):
                    n, unit = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*([KMB]?)", str(r[k]).strip().upper()).groups()
                    if not unit and not n.isdigit():
                        raise ValueError(n)  # "3.200" could be 3,200 or 3.2
                    row[k] = round(float(n.replace(",", ".")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[unit])
            if r.get("text"):
                row["text"] = str(r["text"])[:280]
            if "views" not in row or not re.fullmatch(r"\d{15,21}", str(vid)):
                raise ValueError(vid)
            out[str(vid)] = row
        except (KeyError, TypeError, ValueError, AttributeError):
            wrong.append(str(vid))
    return out, wrong


def cover_url(it: Dict) -> Optional[str]:
    video = it.get("video") or {}
    return (video.get("zoomCover") or {}).get("480") or video.get("cover")


def from_vietnam() -> Dict:
    """What scripts/tiktok-vn.py read last: {"at": when, "items": [rows with "cover_url"]}."""
    try:
        d = json.loads(os.environ.get("TT_VN") or "{}")
        return {"at": int(d["at"]), "items": [r for r in d["items"] if re.fullmatch(r"\d{15,21}", str(r["id"]))
                                              and isinstance(r["views"], int) and isinstance(r["at"], int)]}
    except (ValueError, KeyError, TypeError):
        return {"at": 0, "items": []}


def fetch_sec_uid(handle: str) -> Optional[str]:
    status, page = social.http_get(social.TT_PROFILE % handle, social.NAVIGATE, timeout=15)
    try:
        return social.parse_tt_profile(page)["sec_uid"] if status == 200 else None
    except social.SocialError:
        raise Refused("HTTP %s" % status) from None


def store_cover(db, row: Dict, url: Optional[str], prefix: str = "tt:") -> None:
    """Keep the video's picture (TikTok's links to it expire after two days); the website serves its own copy."""
    if not url or row.get("cover") or not url.startswith("https://"):
        return
    try:
        data = social.http_bytes(url, 15)
    except social.SocialError:
        return
    if data[:2] == b"\xff\xd8" and len(data) < 300_000:
        db.save_picture(prefix + row["id"], data)
        row["cover"] = True


class Refresh:
    def __init__(self, db, artist: str, ts: int, listen=(), accounts=(), watch=None):
        self.db, self.ts, self.watch = db, ts, watch
        d = db.get_setting("tt_listen", {}) or {}
        self.end = time.monotonic() + (BUDGET if d.get("version") == VERSION else FIRST_BUDGET)
        if d.get("version") != VERSION:  # older samples held numbers copied from screenshots: only real reads stay
            d = {"version": VERSION, "mentions": {v["id"]: {k: x for k, x in v.items() if k not in ("cover", "attempt")}
                                                  for v in d.get("videos") or []
                                                  if v.get("likes") is not None and v.get("handle") != "capyboiii_7"}}
        for k in ("channel", "mentions", "tags", "sounds", "topics", "accounts", "talk"):
            d.setdefault(k, {})
        for sid, title in SOUNDS.items():
            d["sounds"].setdefault(sid, {"title": title})
        self.d, self.listen = d, [t.lstrip("#").lower() for t in listen]
        self.follow = with_watched(accounts, watch)
        for a in self.follow:
            d["accounts"].setdefault(a, {})
        self.songs = {fold(r["name"]): r["name"] for r in db.tracks_of(artist) if r["name"]}
        self.songs.update({fold(t): t for t in SOUNDS.values()})
        self.profile = (db.get_setting("social_state", {}) or {}).get("tiktok") or {}
        self.log: Dict[str, str] = {}
        self.refused: Counter = Counter()
        self.asked = 0

    # ---------------------------------------------------------------- helpers
    def ask(self, part: str, fetch: Callable, *args):
        """One request to a part of TikTok ("feed", "embed" or "page"), a pause after the one before. A part that
        refuses rests: an hour, then twice as long each time, a day at most."""
        rests = self.d.setdefault("rests", {})
        if self.ts < rests.get(part, {}).get("until", 0):
            raise Resting("nghỉ tới %s" % time.strftime("%H:%M", time.gmtime(rests[part]["until"] + 7 * HOUR)))
        if self.asked:
            time.sleep(PAUSE)
        self.asked += 1
        try:
            answer = fetch(*args)
        except social.SocialError as e:
            self.refused[part] += 1
            if isinstance(e, social.Blocked) or self.refused[part] >= REFUSALS:
                n = rests.get(part, {}).get("n", 0)
                rests[part] = {"n": n + 1, "until": self.ts + min(HOUR * 2 ** n, DAY), "why": str(e)[:100]}
            raise
        self.refused[part] = 0
        rests.pop(part, None)
        return answer

    def each(self, name: str, items: List, read: Callable) -> int:
        """read(item) for each; stops when time is up or that part of TikTok has to rest."""
        done, error = 0, None
        for item in items:
            if time.monotonic() > self.end:
                break
            try:
                read(item)
                done += 1
            except social.SocialError as e:
                error = str(e)
            except Resting as e:
                error = "%s, %s" % (error, e) if error else str(e)
                break
        self.log[name] = "%d/%d%s" % (done, len(items), " (%s)" % error if error else "")
        return done

    def oldest(self, rows: Dict[str, Dict], names, most: int) -> List[str]:
        """The ones to read now: never read first (all of them), then those last read over 6 hours ago."""
        new = [n for n in names if not (rows.get(n) or {}).get("tried")]
        due = sorted((n for n in names if n not in new and self.ts - rows[n]["tried"] >= STALE),
                     key=lambda n: rows[n]["tried"])
        return new + due[:max(0, most - len(new))]

    def sound(self, music: Optional[Dict]) -> Optional[str]:
        title = official(music, self.songs)
        if title:
            self.d["sounds"].setdefault(str(music["id"]), {"title": title})
        return title

    def item(self, it: Dict, rows: Dict[str, Dict], handle: Optional[str] = None) -> Optional[Dict]:
        """TikTok's record of a video → the stored row."""
        p = social.tiktok_post(it)
        if not p:
            return None
        author = it.get("author") if isinstance(it.get("author"), dict) else {}
        row = rows.setdefault(p["id"], {})
        row.update({k: v for k, v in p.items() if v is not None}, handle=handle or author.get("uniqueId"),
                   checked=self.ts, tried=self.ts, song=self.sound(it.get("music")))
        for k in ("only_vn", "vn", "login"):
            row.pop(k, None)
        store_cover(self.db, row, cover_url(it))
        return row

    # ------------------------------------------------------------------ parts
    def channel(self) -> None:
        handle, sec = self.profile.get("handle"), self.profile.get("sec_uid")
        if not sec:
            self.log["channel"] = "chưa có hồ sơ"
            return
        full = self.ts - self.d.get("full_at", 0) >= FEED_FULL
        cursor, seen = self.ts * 1000, set()
        try:
            for _ in range(40 if full else 1):
                items, more = self.ask("feed", social.tiktok_feed, sec, cursor)
                for it in items:
                    row = self.item(it, self.d["channel"], handle)
                    if row:
                        seen.add(row["id"])
                        self.record(row)
                if not full or not more or time.monotonic() > self.end:
                    break
                older = min([int(it["createTime"]) * 1000 for it in items if it.get("createTime")] or [cursor])
                cursor = older if older < cursor else cursor - 7 * 86400000
            else:
                more = False
            if full and not more and seen:
                self.d["full_at"] = self.ts
                self.locked(handle)
                # Not in a complete read any more: deleted or made private.
                self.d["channel"] = {k: v for k, v in self.d["channel"].items() if k in seen or v.get("only_vn") or v.get("vn") or v.get("login")
                                     or self.ts - v.get("checked", 0) < 2 * FEED_FULL}
            self.vietnam(handle)
            self.latest()
            self.log["channel"] = "%d video%s" % (len(seen), " (cả kênh)" if full else "")
        except (social.SocialError, Resting) as e:
            self.log["channel"] = "%d video (%s)" % (len(seen), e)

    def record(self, row: Dict) -> None:
        for k in ("views", "likes", "comments"):
            self.db.record_bucketed("tt:v:" + row["id"], k, row.get(k), row["checked"],
                                    3 * HOUR if self.ts - row["at"] < 30 * DAY else 12 * HOUR)

    def vietnam(self, handle: str) -> None:
        """Videos closed to this machine, as last read in Vietnam (its own readings are newer: they stay)."""
        d = from_vietnam()
        for r in d["items"]:
            row = self.d["channel"].get(r["id"], {})
            if row and not row.get("only_vn") and not row.get("vn") or row.get("checked", 0) >= d["at"]:
                continue
            row = self.d["channel"].setdefault(r["id"], row)
            row.update({k: v for k, v in r.items() if k != "cover_url"}, handle=handle, checked=d["at"], vn=True)
            row.pop("only_vn", None)
            store_cover(self.db, row, r.get("cover_url"))
            self.record(row)

    def latest(self) -> None:
        """The Social tab's latest videos come from the same reading: TikTok isn't asked twice."""
        state = self.db.get_setting("social_state", {}) or {}
        rows = sorted((r for r in self.d["channel"].values() if r.get("views") is not None), key=lambda r: -r["at"])[:5]
        if rows and state.get("tiktok"):
            keep = ("id", "at", "text", "likes", "comments", "shares", "views", "saves", "rounded")
            state["tiktok"].update(latest=[dict({k: r.get(k) for k in keep}, text=r["text"][:280]) for r in rows],
                                   posts_at=self.ts, posts_error=None)
            self.db.set_setting("social_state", state)
        self.d["posts"] = self.profile.get("posts")

    def locked(self, handle: str) -> None:
        closed = VIETNAM_ONLY + LOGIN_ONLY
        if self.ts - self.d.get("locked_at", 0) < DAY and all(v in self.d["channel"] for v in closed):
            return
        self.d["locked_at"] = self.ts

        def read(vid):
            it = self.ask("page", fetch_video, handle, vid)
            if it:
                self.d["channel"].pop(vid, None)
                self.item(it, self.d["channel"], handle)
            else:
                self.d["channel"][vid] = {"id": vid, "handle": handle, "at": social.tt_video_time(vid),
                                          "login" if vid in LOGIN_ONLY else "only_vn": True}
        self.each("locked", [v for v in closed if self.d["channel"].get(v, {}).get("views") is None], read)

    def talk(self) -> None:
        """What people say most under each video: read once, then again every day in its first week, every week in
        its first month and every month after that."""
        talk = self.d["talk"] = {v: t for v, t in self.d["talk"].items() if v in self.d["channel"]}

        def due(v):
            age = self.ts - v["at"]
            return self.ts - talk.get(v["id"], {}).get("tried", 0) >= (1 if age < 7 * DAY else 7 if age < 30 * DAY else 30) * DAY

        def read(vid):
            talk.setdefault(vid, {})["tried"] = self.ts
            found, cursor, total = {}, 0, None
            for _ in range(TALK_PAGES):
                d = self.ask("comments", fetch_comments, vid, cursor)
                total = social._int(d.get("total"))
                for c in d.get("comments") or []:
                    found[str(c.get("cid"))] = (str((c.get("user") or {}).get("uid")), said(c))
                if not d.get("has_more") or not d.get("cursor"):
                    break
                cursor = int(d["cursor"])
            if found:
                talk[vid].update(at=self.ts, read=len(found), total=total, words=words.top(found.values()))
        rows = sorted((v for v in self.d["channel"].values() if due(v)),
                      key=lambda v: (talk.get(v["id"], {}).get("tried", 0), -v["at"]))
        self.each("comments", [v["id"] for v in rows[:TALK_RUN]], read)

    def tag(self, name: str, rows: Dict[str, Dict]) -> List[Dict]:
        row = rows.setdefault(name, {})
        try:
            d = self.ask("embed", fetch_embed, "/embed/tag/" + quote(name))
        finally:
            row["last_try"] = self.ts
        row["tried"] = self.ts
        videos, views = social._int(d["info"].get("videoCount")), social._int(d["info"].get("viewCount"))
        if videos is not None and views is not None:
            row.update(videos=videos, views=views, at=self.ts)
            self.db.record_bucketed("tt:tag:" + name, "videos", videos, self.ts, 3 * HOUR)
            self.db.record_bucketed("tt:tag:" + name, "views", views, self.ts, 3 * HOUR)
        return d["videos"]

    def read_sound(self, sid: str) -> None:
        row = self.d["sounds"][sid]
        d = self.ask("embed", fetch_embed, "/embed/music/" + sid)
        row["tried"] = self.ts
        count = social._int(d["info"].get("videoCount"))
        if count is not None:
            row.update(count=count, at=self.ts)
            self.db.record_bucketed("tt:sound:" + sid, "videos", count, self.ts, 3 * HOUR)
        self.found(d["videos"])

    def found(self, videos: List[Dict]) -> None:
        """Posts listed under a hashtag: keep the recent ones about him, their counts come from their own page."""
        if self.watch:
            self.watch.listed(videos)
        for v in videos:
            vid, handle, text = str(v.get("id")), v.get("authorUniqueId"), v.get("desc") or ""
            at = social.tt_video_time(vid)
            if not handle or handle == self.profile.get("handle") or not at or not related(text):
                continue
            viral = (social._int(v.get("playCount")) or 0) >= VIRAL
            if viral or 0 <= self.ts - at <= CANDIDATE:
                account = self.d["accounts"].setdefault(handle, {})
                if viral:
                    account["viral"] = True
                account["at"] = max(at, account.get("at", 0))
            if 0 <= self.ts - at <= WINDOW:
                self.d["mentions"].setdefault(vid, {"id": vid, "handle": handle, "at": at, "text": text[:2000]})

    def mention(self, it: Optional[Dict]) -> None:
        if not it or not related(it.get("desc") or ""):
            return
        at = social._int(it.get("createTime"))
        if not at or not 0 <= self.ts - at <= KEEP:
            return
        row = self.item(it, self.d["mentions"])
        author = it.get("author") if isinstance(it.get("author"), dict) else {}
        if row and author.get("secUid") and author.get("uniqueId") != self.profile.get("handle"):
            account = self.d["accounts"].setdefault(author["uniqueId"], {})
            account["sec"] = author["secUid"]
            account["at"] = max(at, account.get("at", 0))

    def listening(self) -> None:
        m, acc, topics = self.d["mentions"], self.d["accounts"], self.d["topics"]
        recent = [r for r in m.values() if self.ts - r["at"] <= KEEP]
        wanted = topic_tags(recent, self.listen)
        for t in [t for t in topics if t not in wanted]:
            del topics[t]
        wanted.sort(key=lambda t: topics.get(t, {}).get("tried", 0))
        if self.each("topics", wanted[:TOPICS_RUN], lambda t: self.found(self.tag(t, topics))):
            self.d["listened"] = self.ts  # not when time was up: the next refresh does it

        def account(name):
            a, cursor = acc[name], self.ts
            since = max(a.get("read", 0), self.ts - WINDOW)
            if not a.get("sec"):
                try:
                    a["sec"] = self.ask("page", fetch_sec_uid, name)
                except social.SocialError:
                    a["tried"] = self.ts
                    raise
                a["tried"] = self.ts
            for _ in range(ACCOUNT_PAGES if a["sec"] else 0):
                items, more = self.ask("feed", social.tiktok_feed, a["sec"], cursor * 1000)
                a["tried"] = self.ts
                for it in items:
                    self.mention(it)
                if self.watch:
                    self.watch.posts(name, items)
                cursor = min([int(it["createTime"]) for it in items if it.get("createTime")] or [0])
                if not more or cursor <= since:
                    break
            a["read"] = self.ts

        def every(name):
            """Hours between two readings: the more recently they posted about him, the sooner."""
            age = self.ts - max(acc[name].get("at", 0), self.watch.active.get(name, 0) if self.watch else 0)
            hours = 3 if age < WINDOW else 12 if age < 14 * DAY else 24 if age < CANDIDATE else 72
            return (min(hours, 6) if name in self.follow else hours) * HOUR
        due = [a for a in acc if self.ts - acc[a].get("tried", 0) >= every(a) - 600]
        due.sort(key=lambda a: (self.ts - acc[a].get("tried", 0)) / every(a), reverse=True)  # the most overdue: who posts about him now goes before who rarely does
        self.each("accounts", due[:ACCOUNTS_RUN], account)
        if any(not a.get("tried") for a in acc.values()):
            self.d.pop("listened", None)  # accounts still waiting for their first reading: go on in 30 minutes

        def detail(vid):
            m[vid]["tried"] = self.ts
            it = self.ask("page", fetch_video, m[vid]["handle"], vid)
            if it:
                self.mention(it)
            elif m[vid].get("views") is None:
                del m[vid]  # deleted, private or closed to this country before it was ever read
        due = sorted((v for v, r in m.items() if self.ts - r["at"] <= WINDOW
                      and (self.ts - r.get("checked", 0) >= 3 * HOUR or not r.get("cover") and r.get("tried") != self.ts)),
                     key=lambda v: (m[v].get("tried", 0), -m[v]["at"]))
        self.each("details", due[:DETAILS_RUN], detail)

    def run(self) -> None:
        d = self.d
        try:
            self.channel()
            self.each("tags", self.oldest(d["tags"], TAGS, TAGS_RUN), lambda t: self.found(self.tag(t, d["tags"])))
            self.each("sounds", self.oldest(d["sounds"], list(d["sounds"]), SOUNDS_RUN), self.read_sound)
            if self.ts - d.get("listened", 0) >= LISTEN_EVERY - 120 or unread(d, self.follow):
                self.listening()
            self.talk()
        finally:
            gone = [v for v, r in d["mentions"].items() if self.ts - r["at"] > KEEP]
            for v in gone:
                del d["mentions"][v]
            others = sorted((x for x in d["accounts"].items() if x[0] not in self.follow
                             and (x[1].get("viral") or self.ts - x[1].get("at", 0) <= CANDIDATE)), key=lambda x: -x[1]["at"])
            d["accounts"] = dict([(a, d["accounts"][a]) for a in self.follow] + others[:FOLLOWED])
            from .weekly import pictures
            self.db.keep_pictures("tt:", ["tt:" + v for v in [*d["mentions"], *d["channel"], *pictures(self.db)]])
            self.db.x("DELETE FROM series WHERE entity LIKE 'tt:v:%' AND ts<?", (self.ts - 60 * DAY,))
            d.update(checked=self.ts, next=self.ts + EVERY - 120, log=self.log)
            self.db.set_setting("tt_listen", d)
            print("tiktok: %d lượt đọc · " % self.asked + " · ".join("%s %s" % x for x in self.log.items()), flush=True)


def with_watched(accounts, watch) -> List[str]:
    """The accounts of the config, and those read for the artists an event compares (clips.Watch)."""
    return list(dict.fromkeys([a.lstrip("@") for a in accounts] + (watch.accounts if watch else [])))


def unread(d: Dict, accounts) -> bool:
    """A channel was just added to the config: read right away (unless TikTok is refusing)."""
    return not d.get("rests") and any(not (d.get("accounts") or {}).get(a, {}).get("tried") for a in accounts)


def refresh(db, artist: str, ts: int, listen=(), accounts=(), force: bool = False, watch=None) -> None:
    old = db.get_setting("tt_listen", {}) or {}
    profile = (db.get_setting("social_state", {}) or {}).get("tiktok") or {}
    if ts < (profile.get("rest") or {}).get("until", 0):
        return  # TikTok told the Social tab "too many requests": nothing is asked until that rest is over
    new_video = (profile.get("posts") or 0) > (old.get("posts") or 0) > 0
    if not (force or new_video or unread(old, with_watched(accounts, watch))) and old.get("version") == VERSION and ts < old.get("next", 0):
        return
    Refresh(db, artist, ts, listen, accounts, watch).run()


def stances(db, ts: int) -> Dict[str, Dict]:
    """How each post about him talks about him: the owner's own tag (tags.py), else judged from its words (stance.py)."""
    from .stance import judge
    d = db.get_setting("tt_listen", {}) or {}
    own = ((db.get_setting("social_state", {}) or {}).get("tiktok") or {}).get("handle")
    tags = db.get_setting("tt_tags", {}) or {}
    return {v["id"]: tags.get(v["id"]) or judge(v.get("text") or "") for v in (d.get("mentions") or {}).values()
            if v.get("handle") != own and 0 <= ts - v["at"] <= KEEP}


def warn(db, notifier, ts: int) -> None:
    """Tell the owner, privately and once each, about new posts that criticise him: the most viewed first."""
    from .engine import fmt_num
    from .stance import NEGATIVE
    rows = (db.get_setting("tt_listen", {}) or {}).get("mentions") or {}
    bad = [(rows[i], s["why"]) for i, s in stances(db, ts).items() if s["is"] == NEGATIVE and not s.get("at")]
    sent = 0
    for v, why in sorted(bad, key=lambda b: -(b[0].get("views") or 0)):
        views = "%s lượt xem" % fmt_num(v["views"]) if v.get("views") is not None else "chưa có lượt xem"
        text = " ".join((v.get("text") or "").split())
        if notifier.alert("tt_negative", "warning", "⚠️ TikTok: clip negative về Sơn Tùng (@%s)" % v["handle"],
                          "%s · từ nhận ra: %s\n%s\n%s/@%s/video/%s" % (
                              views, why, text[:160] + ("…" if len(text) > 160 else ""), ROOT, v["handle"], v["id"]),
                          dedupe="tt_negative:" + v["id"], external=sent < WARNINGS):
            sent += 1


def snapshot(db, artist: str, ts: int) -> Dict:
    """What the TikTok tab shows."""
    from .analytics import gain_24h
    d = db.get_setting("tt_listen", {}) or {}
    if d.get("version") != VERSION:
        d = {}
    covers = {fold(r["name"]): r.get("cover") for r in db.tracks_of(artist)}

    def gain(entity, metric):
        value, span = gain_24h(db.points(entity, metric))
        return {"gain": value, "span": span} if value is not None else None

    def tag(name, r):
        return {"name": name, "videos": r.get("videos"), "views": r.get("views"), "at": r.get("at"),
                "gain_videos": gain("tt:tag:" + name, "videos"), "gain_views": gain("tt:tag:" + name, "views")}

    channel = d.get("channel") or {}
    typed = (db.get_setting("tiktok", {}) or {}).get("by_hand") or {}
    # Both pages show the tag; the words behind it stay on the private one.
    tags = {i: {k: s[k] for k in ("is", "at") if k in s} for i, s in stances(db, ts).items()} if d else {}
    series = {k: db.points_many(["tt:v:" + v for v in channel], k) for k in ("views", "likes", "comments")}

    def video(r):
        out = {k: v for k, v in r.items() if k != "tried"}
        for k, points in series.items():
            value, span = gain_24h(points.get("tt:v:" + r["id"], []))
            if value is not None:
                out.setdefault("gain", {})[k] = value
                out["span"] = span
        if r.get("cover"):
            out["cover"] = "data/tt/%s.jpg" % r["id"]
        if r["id"] in tags:
            out["stance"] = tags[r["id"]]
        said_there = (d.get("talk") or {}).get(r["id"]) or {}
        if said_there.get("at"):
            out["talk"] = {k: said_there[k] for k in ("at", "read", "total", "words")}
        if r.get("views") is None:
            # Never stored as a reading: gone by itself the day TikTok lets the app read this video.
            if r["id"] in typed:
                out.update({k: v for k, v in typed[r["id"]].items() if k != "at"}, checked=typed[r["id"]]["at"],
                           rounded=True, by_hand=True)
            if said_there.get("total") is not None:
                out["comments"] = said_there["total"]  # its comments are public
        return out

    def sound(sid, r):
        title = r["title"]
        cover = covers.get(fold(title)) or covers.get(fold(re.sub(r"\s*(\(.*| - .*)$", "", title)))
        return {"id": sid, "title": title, "cover": cover, "count": r.get("count"), "at": r.get("at"),
                "gain": gain("tt:sound:" + sid, "videos")}

    return {"checked": d.get("checked"), "full_at": d.get("full_at"),
            "tags": [tag(t, (d.get("tags") or {}).get(t) or {}) for t in TAGS],
            "topics": [tag(t, r) for t, r in (d.get("topics") or {}).items() if r.get("videos") is not None],
            "sounds": [sound(s, r) for s, r in (d.get("sounds") or {}).items()],
            "songs": list(dict.fromkeys(r["name"] for r in db.tracks_of(artist) if r["name"])),
            "channel": [video(v) for v in channel.values()],
            "videos": [video(v) for v in (d.get("mentions") or {}).values() if 0 <= ts - v["at"] <= KEEP]}
