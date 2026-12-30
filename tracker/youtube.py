"""Public YouTube numbers for one channel, read the way youtube.com shows them (no login).

* Views and likes are exact on every video page.
* Comment counts are exact below one million: the German page prints "217.233" where the
  English one shows "217K". From one million on, YouTube only shows "1,2 Mio." to visitors,
  so with ``YOUTUBE_API_KEY`` those are read exactly from the official YouTube Data API.
* Subscriber counts are only ever published rounded to three digits ("11,9 Mio.").
"""
from __future__ import annotations

import calendar
import gzip
import html
import http.client
import json
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Tuple

from .util import dig, norm_title

INNERTUBE = "https://www.youtube.com/youtubei/v1/"
DATA_API = "https://www.googleapis.com/youtube/v3/videos"
CLIENT_VERSION = "2.20261125.00.00"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TAB_PARAMS = {"videos": "EgZ2aWRlb3PyBgQKAjoA", "live": "EgdzdHJlYW1z8gYECgJ6AA=="}
_VIDEO_ID_RE = re.compile(r"(?:[?&]v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})")
_BARE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class YouTubeError(Exception):
    pass


class CommentsOff(YouTubeError):
    """This one video has no comments to read (turned off, or the video is gone)."""
    one_post = True


def video_id(text: str) -> Optional[str]:
    """Video ID from a YouTube link (watch, youtu.be, shorts, live, embed) or a bare ID."""
    text = (text or "").strip()
    m = _VIDEO_ID_RE.search(text)
    if m:
        return m.group(1)
    return text if _BARE_ID_RE.match(text) else None


# ----------------------------------------------------------------- parsing
_DE_SUFFIX = {"tsd.": 10 ** 3, "mio.": 10 ** 6, "mrd.": 10 ** 9}


def parse_count(text: Optional[str]) -> Tuple[Optional[int], bool]:
    """German YouTube count -> (value, exact). "217.233" is exact; "1,2 Mio." means at least 1.200.000."""
    t = (text or "").replace("\u00a0", " ").replace("\u202f", " ")
    m = re.search(r"(\d[\d.]*(?:,\d+)?)\s*(Tsd\.|Mio\.|Mrd\.)?", t)
    if not m:
        return None, False
    number, suffix = m.group(1), m.group(2)
    if suffix:
        value = Decimal(number.replace(".", "").replace(",", ".")) * _DE_SUFFIX[suffix.lower()]
        return int(value), False
    return int(number.split(",")[0].replace(".", "")), True


def parse_duration(text: Optional[str]) -> Optional[int]:
    """"4:13" -> 253, "1:05:06" -> 3906."""
    if not text or not re.fullmatch(r"\d+(?::\d{2}){1,2}", text.strip()):
        return None
    secs = 0
    for part in text.strip().split(":"):
        secs = secs * 60 + int(part)
    return secs


def parse_date(text: Optional[str]) -> Optional[str]:
    """"Premiere am 28.05.2026" / "27.11.2026" -> "2026-05-28"."""
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text or "")
    return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1))) if m else None


def utc_ts(text: Optional[str]) -> Optional[int]:
    """"2016-12-31T17:00:01Z" -> Unix time."""
    try:
        return calendar.timegm(time.strptime((text or "")[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None


def _text(obj) -> str:
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, dict):
        return ""
    if "simpleText" in obj:
        return obj["simpleText"] or ""
    if "content" in obj:
        return obj["content"] or ""
    return "".join(r.get("text", "") for r in obj.get("runs") or [])


def _walk(obj, key):
    """Every value stored under ``key`` anywhere inside ``obj``."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def _first(obj, key):
    return next(_walk(obj, key), None)


# ----------------------------------------------------------- which videos
_EXCLUDE = re.compile(
    r"teaser|trailer|teasing|behind the scenes|\bbts\b|\bmaking (?:mv|music video|of|the show)\b|\bmv making\b|"
    r"\bstage\b|backstage|\blive\b|livestream|liveshow|perform|concert|recap|coming soon|call to action|unboxing|"
    r"fancam|fan ?meeting|fansign|họp báo|trực tiếp|short film|movingtoon|comic|episode|preview|stay tuned|"
    r"casting|\btvc\b|reaction|practice|vlog|highlight|countdown|tuyển tập|nhật ký|#shorts", re.I)
_MV = re.compile(r"music video|\bm/?v\b|visuali[sz]er|official video|official audio|lyric|bản chính thức|"
                 r"theme song|official music", re.I)
_MARKERS = re.compile(r"official music video|official music|music video|official mv|official visuali[sz]er|"
                      r"official video|official audio|official|360 degree mv|\bm/?v\b|visuali[sz]er|theme song|"
                      r"bản chính thức|viral clip|lyric video", re.I)
_CREDIT = re.compile(r"s[ơo]n t[ùu]ng m-?tp", re.I)
_VERSION = re.compile(r"\bremix\b|\bversion\b|\bver\.", re.I)


def song_keys(names: Iterable[str]) -> List[str]:
    """Song names to recognise older MVs whose titles are just "Song - Artist"."""
    keys = {norm_title(n.split(" - ")[0]) for n in names if n}
    return sorted(k for k in keys if len(k) >= 5)


def video_kind(title: str) -> str:
    t = title.lower()
    if "visuali" in t:
        return "visualizer"
    if re.search(r"\bremix\b", t):
        return "remix"
    if _VERSION.search(t):
        return "version"
    if "lyric" in t:
        return "lyric"
    return "mv"


def classify(title: str, duration_s: Optional[int], songs: Iterable[str]) -> Optional[str]:
    """Kind of music video ("mv", "visualizer", "remix", "version", "lyric"), or None for anything
    else: teasers, trailers, behind the scenes, stages, livestreams, ads, Shorts…"""
    if not title or _EXCLUDE.search(title):
        return None
    d = duration_s or 0
    if _MV.search(title):
        return video_kind(title) if not d or 60 <= d <= 20 * 60 else None
    t = norm_title(title)
    if 120 <= d <= 16 * 60 and any(k in t for k in songs):
        return video_kind(title)
    return None


def _smart_case(text: str) -> str:
    def word(w: str) -> str:
        letters = [c for c in w if c.isalpha()]
        if len(letters) < 2 or w != w.upper():
            return w
        i = next(i for i, c in enumerate(w) if c.isalpha())
        return w[:i] + w[i].upper() + w[i + 1:].lower()
    return " ".join(word(w) for w in text.split())


def song_name(title: str, songs: Iterable[str] = (), keep_case: Iterable[str] = ()) -> str:
    """Readable song name from a video title: "SON TUNG M-TP x TYGA | COME MY WAY | OFFICIAL MUSIC VIDEO"
    -> "Come My Way". Names in ``keep_case`` (e.g. "SUPERCAR") keep their own spelling."""
    parts = []
    for p in re.split(r"\s*\|\s*|\s+-\s+", title or ""):
        p = _MARKERS.sub("", p).strip(" -|'\"‘’“”")
        if re.fullmatch(r"[(\[].*[)\]]", p) and p.count("(") + p.count("[") == 1:
            p = p[1:-1].strip()  # "(Official MV Teaser)" leftovers like "(…)"
        if p and not _CREDIT.search(p):
            parts.append(p)
    if not parts:
        return title or ""
    keys = list(songs)
    main = next((p for p in parts if any(k in norm_title(p) for k in keys)), parts[0])
    extra = next((p for p in parts if p is not main and _VERSION.search(p)), None)
    if extra and not _VERSION.search(main):
        main = "%s (%s)" % (main, extra)
    for name in keep_case:
        if name and norm_title(name) == norm_title(main):
            return name
    return _smart_case(main)


# ------------------------------------------------------------------ client
def _request(url: str, data: Optional[bytes] = None, headers: Optional[dict] = None,
             timeout: float = 30) -> Tuple[int, str]:
    h = {"User-Agent": UA, "Accept-Encoding": "gzip", "Accept-Language": "de"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body, enc, status = r.read(), r.headers.get("Content-Encoding"), r.status
    except urllib.error.HTTPError as e:
        body, status = e.read(), e.code
        enc = e.headers.get("Content-Encoding") if e.headers else None
    if (enc or "").lower() == "gzip":
        try:
            body = gzip.decompress(body)
        except (OSError, EOFError):  # cut-off body: unreadable, the caller retries
            pass
    return status, body.decode("utf-8", "replace")


class YouTubeClient:
    def __init__(self, api_key: Optional[str] = None, max_concurrency: int = 4, min_interval: float = 0.15):
        self.api_key = api_key or None
        self._sem = threading.BoundedSemaphore(max_concurrency)
        self._pace_lock = threading.Lock()
        self._next_slot = 0.0
        self._min_interval = min_interval
        self.request_count = 0
        self._told_to_stop = 0.0  # YouTube said "too many requests": nothing more is asked for 10 minutes

    def _pace(self) -> None:
        with self._pace_lock:
            t = time.time()
            start = max(t, self._next_slot)
            self._next_slot = start + self._min_interval
        if start > t:
            time.sleep(start - t)

    def call(self, endpoint: str, body: Dict, _attempt: int = 0) -> Dict:
        payload = dict(body, context={"client": {"clientName": "WEB", "clientVersion": CLIENT_VERSION,
                                                 "hl": "de", "gl": "VN"}})
        with self._sem:
            if time.time() - self._told_to_stop < 600:
                raise YouTubeError("YouTube đang giới hạn số lần đọc, app tạm nghỉ")
            self._pace()
            try:
                status, text = _request(INNERTUBE + endpoint + "?prettyPrint=false", json.dumps(payload).encode(), {
                    "Content-Type": "application/json", "Origin": "https://www.youtube.com",
                    "X-YouTube-Client-Name": "1", "X-YouTube-Client-Version": CLIENT_VERSION})
            except (urllib.error.URLError, OSError, http.client.HTTPException, EOFError) as e:
                status, text = 0, str(e)  # also a response cut off half-way: retried like a network error
            self.request_count += 1
            if status == 429:
                self._told_to_stop = time.time()
        if status == 200:
            try:
                return json.loads(text)
            except ValueError:
                status = 0
        if _attempt >= 3 or status in (400, 401, 403, 404, 429):
            raise YouTubeError("YouTube lỗi HTTP %s khi đọc %s" % (status, endpoint))
        time.sleep(2.0 * (2 ** _attempt) + random.random())
        return self.call(endpoint, body, _attempt + 1)

    # ------------------------------------------------------------ channel
    def channel(self, channel_id: str) -> Dict:
        """Name, subscribers (rounded by YouTube), the channel's own view counter and video count."""
        home = self.call("browse", {"browseId": channel_id})
        meta = dig(home, "metadata", "channelMetadataRenderer") or {}
        about = {}
        token = _first(home.get("header") or {}, "continuationCommand")
        if token and token.get("token"):
            about = _first(self.call("browse", {"continuation": token["token"]}), "aboutChannelViewModel") or {}
        subs_text = about.get("subscriberCountText") or ""
        if not subs_text:
            subs_text = next((t for t in _walk(home.get("header") or {}, "content")
                              if isinstance(t, str) and "Abonnent" in t), "")
        if not subs_text and not meta:
            raise YouTubeError("Không đọc được kênh YouTube %s" % channel_id)
        return {
            "id": channel_id, "title": meta.get("title") or "",
            "avatar": (dig(meta, "avatar", "thumbnails") or [{}])[0].get("url"),
            "url": "https://www.youtube.com/channel/%s" % channel_id,
            "handle": about.get("displayCanonicalChannelUrl"),
            "subs": parse_count(subs_text)[0], "subs_text": subs_text,
            "views": parse_count(about.get("viewCountText"))[0],
            "videos": parse_count(about.get("videoCountText"))[0],
        }

    def uploads(self, channel_id: str, tab: str = "videos", max_pages: Optional[int] = None) -> List[Dict]:
        """Videos listed on a channel tab, newest first (views here are rounded; see ``video``)."""
        r = self.call("browse", {"browseId": channel_id, "params": TAB_PARAMS[tab]})
        out: List[Dict] = []
        pages = 0
        while True:
            token = None
            for item in _grid_items(r):
                if "richItemRenderer" in item:
                    v = _lockup(dig(item, "richItemRenderer", "content", "lockupViewModel"))
                    if v:
                        out.append(dict(v, tab=tab))
                elif "continuationItemRenderer" in item:
                    token = dig(item, "continuationItemRenderer", "continuationEndpoint", "continuationCommand",
                                "token")
            pages += 1
            if not token or (max_pages and pages >= max_pages):
                return out
            r = self.call("browse", {"continuation": token})

    # ----------------------------------------------------------- playlist
    def playlist_ids(self, playlist_id: str) -> List[str]:
        """Video ids of a playlist in its order — the first page (100 videos), enough for YouTube's
        weekly charts such as the global Top 100 music videos."""
        r = self.call("browse", {"browseId": "VL" + playlist_id})
        out: List[str] = []
        for lv in _walk(r, "lockupViewModel"):
            if lv.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO" and lv.get("contentId") not in out:
                out.append(lv["contentId"])
        if not out:
            raise YouTubeError("Không đọc được danh sách phát YouTube %s" % playlist_id)
        return out

    # -------------------------------------------------------------- video
    def video(self, vid: str) -> Dict:
        """Exact numbers from the watch page: views, likes, comments (see module notes) — and, around a
        premiere, how many people are waiting for it or watching it at the same time."""
        r = self.call("next", {"videoId": vid})
        primary = _first(r, "videoPrimaryInfoRenderer")
        if not primary:
            return {"id": vid, "available": False}
        vc = dig(primary, "viewCount", "videoViewCountRenderer") or {}
        views_text = _text(vc.get("viewCount"))
        waiting = "wart" in views_text.lower()  # "123 warten": premiere not started yet (YouTube marks it isLive too)
        live = bool(vc.get("isLive")) and not waiting  # "Aktuell 1.479 Zuschauer": a premiere (or live stream) running
        views = parse_count(views_text)[0] if "aufruf" in views_text.lower() else None
        raw = str(vc.get("originalViewCount") or "")
        people = int(raw) if raw.isdigit() and int(raw) > 0 else parse_count(views_text)[0]
        date_text = _text(primary.get("dateText"))  # "Premiere am 28.05.2026" once a premiere is over
        like = _first(_first(r, "likeButtonViewModel") or {}, "accessibilityText") or ""
        lm = re.search(r"\d[\d.]*", like)
        comments_text = None
        for panel in _walk(r, "engagementPanelSectionListRenderer"):
            if panel.get("panelIdentifier") == "engagement-panel-comments-section":
                comments_text = _text(dig(panel, "header", "engagementPanelTitleHeaderRenderer", "contextualInfo"))
        comments, exact = parse_count(comments_text)
        owner = dig(_first(r, "videoOwnerRenderer") or {}, "navigationEndpoint", "browseEndpoint", "browseId")
        return {
            "id": vid, "available": True, "title": _text(primary.get("title")),
            "channel_id": owner, "published": parse_date(date_text),
            "views": views, "likes": int(lm.group(0).replace(".", "")) if lm else None,
            "comments": comments, "comments_exact": exact if comments is not None else False,
            "live": live, "upcoming": waiting,
            "watching": people if live else None, "waiting": people if waiting else None,
            "premiere": "premiere" in date_text.lower(),
        }

    def live_count(self, vid: str) -> Optional[Dict]:
        """The count the watch page shows right now, read from the small update YouTube's own page asks for
        while it is open (every 30 seconds in a premiere's waiting room, every 5 seconds while it runs):
        ``kind`` "waiting" (people waiting for the premiere), "watching" (people watching it at the same
        time) or "views" (once it is over); ``every``: seconds YouTube's page waits before asking again."""
        r = self.call("updated_metadata", {"videoId": vid})
        vc = _first(r, "videoViewCountRenderer") or {}
        shown = _text(vc.get("viewCount"))
        text = shown.lower()
        raw = str(vc.get("originalViewCount") or "")
        n = int(raw) if raw.isdigit() else parse_count(shown)[0]
        waiting = "wart" in text or "waiting" in text  # German as asked ("259 warten"), English just in case
        views = "aufruf" in text or "view" in text
        kind = "waiting" if waiting else "watching" if vc.get("isLive") else "views" if views else None
        if n is None or kind is None:
            return None
        ms = dig(_first(r, "timedContinuationData") or {}, "timeoutMs")
        return {"kind": kind, "n": n, "every": int(ms) / 1000 if str(ms or "").isdigit() else None}

    def _data_api(self, url: str, **params) -> Dict:
        """One request to the official YouTube Data API.
        Errors never carry the key, the request or Google's message (it names the cloud project)."""
        try:
            status, text = _request(url + "?" + urllib.parse.urlencode(dict(params, key=self.api_key)))
        except (urllib.error.URLError, OSError):
            raise YouTubeError("Nguồn số chính thức của YouTube không phản hồi")
        if status != 200:
            try:
                reason = json.loads(text)["error"]["errors"][0]["reason"]
            except (ValueError, KeyError, IndexError, TypeError):
                reason = ""
            raise YouTubeError("Nguồn số chính thức của YouTube lỗi HTTP %s%s"
                               % (status, " (%s)" % re.sub(r"[^A-Za-z]", "", reason) if reason else ""))
        return json.loads(text)

    def posted(self, channel_id: str) -> Dict[str, int]:
        """{video ID: when it came out} of everything public on the channel, Shorts too: the playlist YouTube keeps of
        a channel's uploads (needs YOUTUBE_API_KEY; one small request per 50 videos)."""
        out: Dict[str, int] = {}
        page: Dict[str, str] = {}
        while self.api_key:
            data = self._data_api(DATA_API.rsplit("/", 1)[0] + "/playlistItems", part="contentDetails",
                                  playlistId="UU" + channel_id[2:], maxResults=50, **page)
            for item in data.get("items") or []:
                d = item.get("contentDetails") or {}
                if d.get("videoId") and d.get("videoPublishedAt"):
                    out[d["videoId"]] = utc_ts(d["videoPublishedAt"])
            if not data.get("nextPageToken") or data["nextPageToken"] == page.get("pageToken"):
                break
            page = {"pageToken": data["nextPageToken"]}
        return out

    def search(self, words: str, after: int) -> List[Dict]:
        """The 50 newest public videos YouTube finds for ``words`` published after ``after``: [{"id", "at", "text"}], the
        text being the title and the start of the description (needs YOUTUBE_API_KEY; search has a daily limit of its
        own, 100 requests)."""
        data = self._data_api(DATA_API.rsplit("/", 1)[0] + "/search", part="snippet", type="video", order="date",
                              maxResults=50, regionCode="VN", q=words,
                              publishedAfter=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(after)))
        return [{"id": i["id"]["videoId"], "at": utc_ts(i["snippet"]["publishedAt"]),
                 "text": html.unescape("%s %s" % (i["snippet"].get("title") or "", i["snippet"].get("description") or ""))}
                for i in data.get("items") or [] if dig(i, "id", "videoId") and dig(i, "snippet", "publishedAt")]

    def comments(self, vid: str, pages: int) -> List[Tuple[str, str]]:
        """[(who, text)] of a video's comments, the most relevant first, 100 a page, without the replies below them
        (needs YOUTUBE_API_KEY; one quota unit a page)."""
        out: List[Tuple[str, str]] = []
        page: Dict[str, str] = {}
        for _ in range(pages):
            try:
                data = self._data_api(DATA_API.rsplit("/", 1)[0] + "/commentThreads", part="snippet", videoId=vid,
                                      maxResults=100, order="relevance", textFormat="plainText", **page)
            except YouTubeError as e:
                if "commentsDisabled" in str(e) or "videoNotFound" in str(e):
                    raise CommentsOff(str(e))
                raise
            for item in data.get("items") or []:
                top = dig(item, "snippet", "topLevelComment") or {}
                c = top.get("snippet") or {}
                who = dig(c, "authorChannelId", "value") or c.get("authorDisplayName") or top.get("id")
                out.append((str(who), c.get("textDisplay") or ""))
            if not data.get("nextPageToken"):
                break
            page = {"pageToken": data["nextPageToken"]}
        return out

    def api_stats(self, ids: List[str]) -> Dict[str, Dict]:
        """Exact statistics from the official YouTube Data API (needs YOUTUBE_API_KEY)."""
        out: Dict[str, Dict] = {}
        if not self.api_key:
            return out
        for i in range(0, len(ids), 50):
            data = self._data_api(DATA_API, part="snippet,statistics,liveStreamingDetails", id=",".join(ids[i:i + 50]))
            for item in data.get("items") or []:
                st = item.get("statistics") or {}
                row = {k: int(st[f]) for k, f in (("views", "viewCount"), ("likes", "likeCount"),
                                                  ("comments", "commentCount")) if st.get(f)}
                live = item.get("liveStreamingDetails") or {}
                # The exact moment it came out: the watch page only gives a date, in California's time.
                row["published_at"] = utc_ts(live.get("actualStartTime") or (item.get("snippet") or {}).get("publishedAt"))
                if live:  # a premiere or a live stream: scheduled, running or over
                    row["upcoming"] = not live.get("actualStartTime")
                    row["live"] = bool(live.get("actualStartTime")) and not live.get("actualEndTime")
                    if row["live"] and str(live.get("concurrentViewers") or "").isdigit():
                        row["watching"] = int(live["concurrentViewers"])  # people watching at the same time
                out[item["id"]] = row
        return out


def _grid_items(r: Dict) -> List[Dict]:
    for tab in dig(r, "contents", "twoColumnBrowseResultsRenderer", "tabs") or []:
        grid = dig(tab, "tabRenderer", "content", "richGridRenderer")
        if grid:
            return grid.get("contents") or []
    for action in r.get("onResponseReceivedActions") or []:
        items = (action.get("appendContinuationItemsAction") or action.get("reloadContinuationItemsCommand")
                 or {}).get("continuationItems")
        if items:
            return items
    return []


def _lockup(lv: Optional[Dict]) -> Optional[Dict]:
    if not lv or not lv.get("contentId"):
        return None
    meta = dig(lv, "metadata", "lockupMetadataViewModel") or {}
    badges = [b.get("text") for b in _walk(lv.get("contentImage") or {}, "thumbnailBadgeViewModel")]
    duration = next((parse_duration(b) for b in badges if parse_duration(b)), None)
    sources = dig(lv, "contentImage", "thumbnailViewModel", "image", "sources") or []
    return {"id": lv["contentId"], "title": _text(meta.get("title")), "duration_s": duration,
            "thumb": sources[0]["url"] if sources else None}
