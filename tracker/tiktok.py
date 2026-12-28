"""Bounded sampling of TikTok's public pages. No login or third-party counts."""
import html
import json
import re
import unicodedata
from urllib.parse import quote

from . import social
from .tiktok_start import CHANNEL, OBSERVED, VIEWS_M, MENTIONS
import time

ROOT = "https://www.tiktok.com"
TAGS = ("sontungmtp", "sơntùngmtp", "sơntùng", "mtp", "sontung", "skysontungmtp", "sontungmtpsky", "sontung_mtp", "son_tung_mtp", "sơn_tùng_mtp")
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
            return social.render(url, budget_ms=8000, timeout=14)
        status, dom = social.http_get(url, social.NAVIGATE, timeout=5)
        if status == 200:
            return dom
    except (social.SocialError, OSError):
        pass
    return ""


def initial(ts):
    rows = {}
    if ts >= OBSERVED:
        for line in VIEWS_M.strip().splitlines():
            vid, views = line.split()
            rows[vid] = dict(id=vid, handle=CHANNEL, at=social.tt_video_time(vid), checked=OBSERVED,
                             views=round(float(views)*1e6), rounded=True, text="")
        rows["7715806047822269748"].update(text="Tới đê … Tới đê … 💋❤️🔥", likes=672600,
                                         comments=8813, saves=12700, shares=90100, duration=57)
        for line in MENTIONS.strip().splitlines():
            handle, vid, text = line.split(" ", 2)
            at = social.tt_video_time(vid)
            if 0 <= ts-at <= 96*HOUR:
                rows[vid] = dict(id=vid, handle=handle, at=at, checked=OBSERVED, text=text)
    return rows


def merge(rows, v):
    row = rows.setdefault(v["id"], {})
    if row.get("checked", 0) > v.get("checked", 0):
        # The profile grid only has views. An older detail page can fill the other metrics.
        if row.get("likes") is not None or v.get("likes") is None:
            return
        row["views_at"] = row["checked"]
        v = {k: x for k, x in v.items() if k != "views"}
    elif v.get("views") is not None:
        row["views_at"] = v["checked"]
    for k, val in v.items():
        if val is not None and val != "":
            row[k] = val


def cards(dom):
    # Profile and hashtag grids populate after initial HTML. Caption is the cover alt text.
    for a, body in re.findall(r'<a\b([^>]+)>(.*?)</a>', dom, re.S):
        m = re.search(r'href="(?:https://www.tiktok.com)?/@([\w.]{1,40})/video/(\d{18,20})', a)
        if not m:
            continue
        img = re.search(r'<img\b([^>]+)>', body)
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', img[1])) if img else {}
        caption = html.unescape(attrs.get("alt", "")).split(" created by ")[0]
        views = re.search(r'data-e2e="video-views"[^>]*>([0-9.,KMB]+)<', body)
        yield m[1], m[2], caption, html.unescape(attrs.get("src", "")), social.short_count(views[1]) if views else None


def related(text):
    return "sontung" in fold(text) or "@capyboiii_7" in text.lower()


def refresh(db, artist, ts):
    old = db.get_setting("tt_listen", {})
    if old.get("version") == 2 and ts < old.get("next", 0):
        return
    rows = initial(ts) if not old.get("version") else {}
    rows.update({v["id"]: v for v in old.get("videos", []) if v["handle"] == CHANNEL or 0 <= ts-v["at"] <= 96*HOUR})
    tags, sounds = old.get("tags", {}), old.get("sounds", {})
    sounds.setdefault("7706720078184876038", {"title": "SUPERCAR", "slug": "SUPERCAR"})
    turn = old.get("turn", 0) if old.get("version") else 0
    catalog = {fold(s): s for s in ["SUPERCAR"] + [r["name"] for r in db.tracks_of(artist)] if s}
    profile = db.get_setting("social_state", {}).get("tiktok") or {}
    if profile.get("handle") == CHANNEL:
        for v in profile.get("latest", []):
            if v.get("at") and v.get("likes") is not None:
                merge(rows, dict(v, handle=CHANNEL, checked=profile.get("posts_at") or 0))
    deadline = time.monotonic() + 95
    links = {}
    stats = dict(cards=0, details=0, music=0)
    def page(path, js=False):
        if time.monotonic() >= deadline:
            return ""
        return read(path, js)

    def scan(dom, tag=None, target=None):
        for name, vid, caption, cover, views in cards(dom):
            at = social.tt_video_time(vid)
            if name != CHANNEL and (not related(caption) or not 0 <= ts-at <= 48*HOUR):
                continue
            stats["cards"] += 1
            row = rows.setdefault(vid, dict(id=vid, handle=name, at=at, checked=ts, text=caption))
            if cover.startswith("https://"):
                row["cover"] = cover
            if caption and not row.get("text"):
                row["text"] = caption
            if views is not None:
                row.update(views=views, views_at=ts, rounded=True)
        for obj in objects(dom):
            if tag and ("challengeInfo" in obj or "challenge" in obj):
                tags.setdefault(tag, {}).update(hashtag(obj, tag, ts))
            if "desc" in obj and "author" in obj:
                vid = str(obj.get("id"))
                v = clip(obj, ts)
                if target == vid and vid in rows:
                    st = obj.get("statsV2") or obj.get("stats") or {}
                    if number(st.get("diggCount")) is not None:
                        v = dict(id=vid, at=number(obj.get("createTime")) or social.tt_video_time(vid),
                                 handle=rows[vid]["handle"], checked=ts, text=(obj.get("desc") or "")[:2000],
                                 likes=number(st.get("diggCount")), comments=number(st.get("commentCount")),
                                 shares=number(st.get("shareCount")), views=number(st.get("playCount")))
                if v:
                    media = obj.get("video") or {}
                    v.update(duration=number(media.get("duration")), cover=media.get("cover"),
                             saves=number((obj.get("statsV2") or obj.get("stats") or {}).get("collectCount")),
                             rounded=True, ad=obj.get("isAd"), region=obj.get("locationCreated"))
                    merge(rows, v)
                    stats["details"] += 1
            info = obj.get("musicInfo") or obj
            if not isinstance(info, dict):
                continue
            music = info.get("music")
            title = official(music, catalog)
            if title:
                mid = str(music["id"])
                row = sounds.setdefault(mid, {"title": title})
                count = number((info.get("statsV2") or info.get("stats") or {}).get("videoCount"))
                if "musicInfo" in obj and count is not None:
                    row.update(count=count, at=ts, rounded=False)
                    stats["music"] += 1
        for slug, mid in re.findall(r'href="(?:https://www.tiktok.com)?/music/([^"/?]*)-(\d{15,21})', dom):
            links[mid] = slug

    scan(page("/tag/sontungmtp", True), "sontungmtp")
    tag = TAGS[1+turn % (len(TAGS)-1)]
    scan(page("/tag/" + quote(tag)), tag)
    if turn % 2 == 0:
        scan(page("/@" + CHANNEL, True))
    else:
        scan(page("/search/video?q=" + quote("Sơn Tùng M-TP") + "&publish_time=1", True))
    due = sorted((mid for mid,r in sounds.items() if ts-r.get("at",0) >= 4*HOUR),
                 key=lambda mid: sounds[mid].get("attempt",0))
    for mid in list(dict.fromkeys(due[:2]+list(links)))[:3]:
        row = sounds.get(mid, {})
        row["attempt"] = ts
        slug = links.get(mid, row.get("slug", ""))
        path = "/music/" + slug + "-" + mid
        dom = page(path)
        scan(dom)
        if sounds.get(mid, {}).get("at") != ts:
            dom = page(path, True)
            scan(dom)
        if mid in sounds:
            row = sounds[mid]
            row["slug"] = slug
            visible = " ".join(social._text_tokens(dom))[:1200]
            m = re.search(r"([\d,.]+[KMB]?)\s+(?:videos|posts)\b", visible, re.I)
            if m and row.get("at") != ts and fold(row["title"]) in fold(visible) and "sontungmtp" in fold(visible):
                n = social.short_count(m[1].replace(",", ""))
                if n is not None:
                    row.update(count=n, at=ts, rounded=m[1][-1].isalpha())
                    stats["music"] += 1
    def priority(v):
        return (v.get("attempt", 0), v.get("likes") is not None, -v["at"])
    for own, limit in [(False, 10), (True, 5)]:
        queue = sorted((v for v in rows.values() if (v["handle"] == CHANNEL) == own
                        and (own or ts-v["at"] <= 48*HOUR)), key=priority)
        for v in queue[:limit]:
            if time.monotonic() >= deadline:
                break
            v["attempt"] = ts
            path = "/@" + v["handle"] + "/video/" + v["id"]
            dom = page(path)
            if not dom or "__UNIVERSAL_DATA_FOR_REHYDRATION__" not in dom:
                dom = page(path, True)
            scan(dom, target=v["id"])
            # TikTok oEmbed exposes public poster URLs even when no stats are returned.
            if not v.get("cover") and time.monotonic() < deadline:
                try:
                    meta = json.loads(page("/oembed?url=" + quote(ROOT + path, safe="")))
                    if str(meta.get("thumbnail_url", "")).startswith("https://"):
                        v["cover"] = meta["thumbnail_url"]
                        if not v.get("text"):
                            v["text"] = (meta.get("title") or "")[:2000]
                except (ValueError, AttributeError):
                    pass
    db.set_setting("tt_listen", dict(version=2, checked=ts, turn=turn+1, next=ts+(1800 if any(stats.values()) else HOUR),
                                     scan=stats, tags=tags, sounds=sounds, videos=list(rows.values())))


def snapshot(db, artist, ts):
    d = db.get_setting("tt_listen", {})
    tracks = db.tracks_of(artist)
    songs = list(dict.fromkeys(["SUPERCAR"] + [r["name"] for r in tracks if r["name"]]))
    rows = initial(ts) if not d.get("version") else {}
    rows.update({v["id"]: v for v in d.get("videos", [])})
    return dict(checked=d.get("checked"), scan=d.get("scan"), tags={t: d.get("tags", {}).get(t, {}) for t in TAGS},
                sounds=d.get("sounds", {}), songs=songs, covers={r["name"]:r.get("cover") for r in tracks},
                channel=[v for v in rows.values() if v["handle"] == CHANNEL],
                videos=[v for v in rows.values() if v["handle"] != CHANNEL and 0 <= ts-v["at"] <= 96*HOUR])
