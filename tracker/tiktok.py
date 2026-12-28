"""Bounded sampling of TikTok's public pages. No login or third-party counts."""
import html
import json
import re
import unicodedata
from urllib.parse import quote

from . import social

ROOT = "https://www.tiktok.com"
TAGS = ("sontungmtp", "sơntùngmtp", "sơntùng", "mtp", "sontung")
HOUR = 3600


def fold(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", s.lower().replace("đ", "d")))


def number(value):
    if re.fullmatch(r"[0-9]{1,16}", str(value)):
        return int(value)


def objects(dom):
    """TikTok's current and legacy page state, including embedded search results."""
    for raw in re.findall(r'<script\b[^>]*\bid=["\'](?:__UNIVERSAL_DATA_FOR_REHYDRATION__|SIGI_STATE|__NEXT_DATA__)["\'][^>]*>(.*?)</script>', dom, re.S):
        try:
            todo = [json.loads(raw)]
        except ValueError:
            continue
        while todo:
            obj = todo.pop()
            if isinstance(obj, dict):
                yield obj
                todo.extend(obj.values())
            elif isinstance(obj, list):
                todo.extend(obj)


def hashtag(obj, tag, ts):
    if isinstance(obj.get("ChallengePage"), dict):
        page = obj["ChallengePage"]
        obj = page.get("challengeInfo") or page
    info = obj.get("challengeInfo") or obj
    if not isinstance(info, dict) or not isinstance(info.get("challenge"), dict):
        return {}
    if str(info["challenge"].get("title")).lower() != tag:
        return {}
    stats = info.get("statsV2") or info.get("stats") or {}
    return {k: {"value": number(stats[k]), "at": ts} for k in ("viewCount", "videoCount")
            if number(stats.get(k)) is not None}


def official(music, catalog):
    # Require a licensed track, artist credit AND a title in the artist's catalog.
    if not isinstance(music, dict) or music.get("original") is not False:
        return None
    if not re.fullmatch(r"\d{15,21}", str(music.get("id"))):
        return None
    artists = re.split(r"[,;&、]|\s+(?:x|feat\.?)\s+", music.get("authorName") or "", flags=re.I)
    if not any(fold(a) == "sontungmtp" for a in artists):
        return None
    return catalog.get(fold(music.get("title") or ""))


def clip(item, ts):
    vid = str(item.get("id", ""))
    author = item.get("author")
    handle = author.get("uniqueId") if isinstance(author, dict) else author
    at = number(item.get("createTime")) or social.tt_video_time(vid)
    if not (re.fullmatch(r"\d{15,21}", vid) and isinstance(handle, str)
            and re.fullmatch(r"[\w.]{1,40}", handle) and at and 0 <= ts-at <= 48*HOUR):
        return None
    text = item.get("desc") or ""
    if "sontung" not in fold(text) and "@capyboiii_7" not in text.lower():
        return None
    stats = item.get("statsV2") or item.get("stats") or {}
    values = [number(stats.get(k)) for k in ("diggCount", "commentCount", "shareCount", "playCount")]
    if None in values[:3]:
        return None
    return dict(id=vid, handle=handle, at=at, text=text[:2000], checked=ts,
                likes=values[0], comments=values[1], shares=values[2], views=values[3])


def read(path, browser=False):
    url = ROOT + path
    try:
        if browser:
            return social.render(url, budget_ms=8000, timeout=18)
        status, dom = social.http_get(url, social.NAVIGATE, timeout=7)
        if status == 200:
            return dom
    except (social.SocialError, OSError):
        pass
    return ""


def refresh(db, artist, ts):
    old = db.get_setting("tt_listen", {})
    if ts < old.get("next", 0):
        return
    catalog = {fold(s): s for s in ["SUPERCAR"] + [r["name"] for r in db.tracks_of(artist)] if s}
    tags, sounds = old.get("tags", {}), old.get("sounds", {})
    videos = {v["id"]: v for v in old.get("videos", []) if 0 <= ts-v["at"] <= 48*HOUR}
    turn = old.get("turn", 0)
    candidates, music_ids = {}, []
    found = set()

    def scan(dom, tag=None):
        for obj in objects(dom):
            if tag:
                tags.setdefault(tag, {}).update(hashtag(obj, tag, ts))
            if "desc" in obj and "author" in obj:
                v = clip(obj, ts)
                if v:
                    videos[v["id"]] = v
                    found.add(v["id"])
            info = obj.get("musicInfo") or obj
            if not isinstance(info, dict):
                continue
            music = info.get("music")
            title = official(music, catalog)
            if title:
                mid = str(music["id"])
                row = sounds.setdefault(mid, {"title": title})
                # Never interpret stats on a video or an artist as sound usage.
                stats = info.get("statsV2") or info.get("stats") or {}
                count = number(stats.get("videoCount")) if "musicInfo" in obj else None
                if count is not None:
                    row.update(count=count, at=ts)
        for name, vid in re.findall(r'href="(?:https://www.tiktok.com)?/@([\w.]{1,40})/video/(\d{15,21})', html.unescape(dom)):
            if 0 <= ts-social.tt_video_time(vid) <= 48*HOUR:
                candidates[vid] = name
        music_ids.extend(re.findall(r'href="(?:https://www.tiktok.com)?/music/[^"/?]*-(\d{15,21})', dom))

    # Rotate tags and songs. Only open individual video pages for fresh candidates without stats.
    tag = TAGS[turn % len(TAGS)]
    scan(read("/tag/" + quote(tag)), tag)
    if not turn and tags.get(tag):
        for other in TAGS[1:]:
            scan(read("/tag/" + quote(other)), other)
            if not tags.get(other):
                break
    query = ("Sơn Tùng M-TP", "sontungmtp", "Sơn Tùng")[turn % 3]
    scan(read("/search/video?q=" + quote(query) + "&publish_time=1", True))
    pending = sorted(set(candidates)-found, key=lambda k: videos.get(k, {}).get("checked", 0))
    for vid in pending[:5]:
        scan(read("/@" + candidates[vid] + "/video/" + vid))
    # The artist's own recent posts can identify licensed sounds even without a search hit.
    if turn % 2 == 0:
        profile = db.get_setting("social_state", {}).get("tiktok") or {}
        latest = [str(v.get("id")) for v in profile.get("latest", [])]
        handle = profile.get("handle") or ""
        if latest and re.fullmatch(r"[\w.]{1,40}", handle):
            vid = latest[(turn // 2) % len(latest)]
            if re.fullmatch(r"\d{15,21}", vid) and vid not in candidates:
                scan(read("/@" + handle + "/video/" + vid))
        titles = list(catalog.values())
        song = titles[(turn // 2) % len(titles)]
        scan(read("/search?q=" + quote(song + " Sơn Tùng M-TP"), True))
    due = sorted((mid for mid, r in sounds.items() if ts-r.get("at", 0) >= 6*HOUR),
                 key=lambda mid: sounds[mid].get("attempt", 0))
    for mid in list(dict.fromkeys(due[:1] + [m for m in music_ids if m not in sounds]))[:2]:
        if mid in sounds:
            sounds[mid]["attempt"] = ts
        scan(read("/music/-" + mid))
    ok = found or any(v["at"] == ts for v in tags.get(tag, {}).values()) or any(
        s.get("at") == ts for s in sounds.values())
    db.set_setting("tt_listen", dict(checked=ts, turn=turn+1, next=ts+(HOUR if ok else 3*HOUR),
                                     tags=tags, sounds=sounds, videos=list(videos.values())))


def snapshot(db, artist, ts):
    d = db.get_setting("tt_listen", {})
    songs = list(dict.fromkeys(["SUPERCAR"] + [r["name"] for r in db.tracks_of(artist) if r["name"]]))
    return dict(checked=d.get("checked"), tags={t: d.get("tags", {}).get(t, {}) for t in TAGS},
                sounds=d.get("sounds", {}), songs=songs,
                videos=[v for v in d.get("videos", []) if 0 <= ts-v["at"] <= 48*HOUR])
