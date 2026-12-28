"""Unofficial Spotify data client.

Spotify's public Web API does not expose stream counts or monthly listeners, so
this client talks to the same GraphQL backend ("pathfinder") that the
open.spotify.com web player uses:

* an anonymous access token is read from an ``open.spotify.com/embed`` page;
* queries are "persisted" (identified by a sha256 hash). When Spotify ships a
  new web player and a hash stops working (HTTP 412), fresh hashes are scraped
  from the web player's JavaScript bundles automatically.

All numbers returned (playcount, monthly listeners, followers) are exact.
"""
from __future__ import annotations

import base64
import gzip
import html
import json
import random
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple

from .util import SHORT_LINK_RE, dig, parse_spotify_ref, to_int

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PATHFINDER_URL = "https://api-partner.spotify.com/pathfinder/v2/query"
EMBED_URL = "https://open.spotify.com/embed/artist/{id}"
WEB_PLAYER_URL = "https://open.spotify.com/artist/{id}"

DEFAULT_HASHES: Dict[str, str] = {
    "queryArtistOverview": "eafb1620d783ece118e72fbfede2b0064483e029d3c1aafafa1c2de0e25a89e7",
    "queryArtistDiscographyAll": "5e07d323febb57b4a56a42abbf781490e58764aa45feb6e3dc0591564fc56599",
    "queryArtistAppearsOn": "9a4bb7a20d6720fe52d7b47bc001cfa91940ddf5e7113761460b4a288d18a4c1",
    "getAlbum": "0b6ce3511e1b02e4a40fa95440f992acbe85080eb308af9194322d708fc1914f",
    "getTrack": "e7b1bf4e95cb3d733d48b442f93006e9712fd504e8b88d7a82e6e3bac9306a6b",
    "searchArtists": "7bf95d754fdbe32c8b161fbbe54d1ae50974900df4dce4c8f1afcbcad153224d",
}
# Lazy-loaded web player chunks that contain the hashes we need.
_HASH_CHUNK_HINTS = ("xpui-routes-artist", "xpui-routes-search", "xpui-routes-album")
_HASH_RE = re.compile(r'"([A-Za-z0-9_]+)","(?:query|mutation)","([0-9a-f]{64})"')


class SpotifyError(Exception):
    pass


def _http(url: str, headers: Optional[dict] = None, data: Optional[bytes] = None,
          timeout: float = 25) -> Tuple[int, str, Dict[str, str]]:
    h = {"User-Agent": UA, "Accept-Language": "en", "Accept-Encoding": "gzip"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body, hdrs, status = r.read(), r.headers, r.status
    except urllib.error.HTTPError as e:
        body, hdrs, status = e.read(), e.headers, e.code
    if hdrs is not None and (hdrs.get("Content-Encoding") or "").lower() == "gzip":
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    lower = {k.lower(): v for k, v in (hdrs.items() if hdrs is not None else [])}
    return status, body.decode("utf-8", "replace"), lower


def _id_from_uri(uri: Optional[str]) -> Optional[str]:
    if not uri:
        return None
    return uri.rsplit(":", 1)[-1]


def _image(sources, want: int = 300) -> Optional[str]:
    best = None
    for s in sources or []:
        w = s.get("width") or s.get("maxWidth") or 0
        if best is None or abs(w - want) < abs(best[0] - want):
            best = (w, s.get("url"))
    return best[1] if best else None


def _date(d) -> Optional[str]:
    """Spotify date object -> 'YYYY-MM-DD' (or 'YYYY-MM' / 'YYYY' by precision)."""
    if not isinstance(d, dict):
        return None
    precision = (d.get("precision") or "DAY").upper()
    iso = d.get("isoString")
    if iso:
        return iso[:4] if precision == "YEAR" else iso[:7] if precision == "MONTH" else iso[:10]
    y, m, day = d.get("year"), d.get("month"), d.get("day")
    if y and m and day:
        return "%04d-%02d-%02d" % (y, m, day)
    if y and m:
        return "%04d-%02d" % (y, m)
    return str(y) if y else None


def _artists(obj) -> List[dict]:
    out = []
    for x in dig(obj, "items") or []:
        aid = x.get("id") or _id_from_uri(x.get("uri"))
        if aid:
            out.append({"id": aid, "name": dig(x, "profile", "name") or ""})
    return out


def _release(r: dict) -> dict:
    return {
        "id": r.get("id") or _id_from_uri(r.get("uri")),
        "name": r.get("name") or "",
        "type": r.get("type"),
        "date": _date(r.get("date")),
        "cover": _image(dig(r, "coverArt", "sources"), 300),
        "track_count": dig(r, "tracks", "totalCount"),
    }


def _find_first(obj, key):
    if isinstance(obj, dict):
        if key in obj and obj[key] not in (None, "", [], {}):
            return obj[key]
        for v in obj.values():
            found = _find_first(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_first(v, key)
            if found is not None:
                return found
    return None


def _clean_bio(text: Optional[str]) -> Optional[str]:
    """Spotify biography HTML -> plain text paragraphs."""
    if not text:
        return None
    s = re.sub(r"<a\b[^>]*>(.*?)</a>", r"\1", text, flags=re.S)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip() or None


def overview_signature(ov: dict) -> str:
    """Changes whenever Spotify refreshes playcounts or the discography changes."""
    parts = ["%s:%s" % (t["id"], t["playcount"]) for t in ov.get("top_tracks", [])]
    counts = ov.get("counts") or {}
    parts.append("r:%s/%s/%s" % (counts.get("albums"), counts.get("singles"), counts.get("compilations")))
    latest = ov.get("latest") or {}
    parts.append("l:%s" % latest.get("id"))
    return "|".join(parts)


class SpotifyClient:
    def __init__(self, hashes: Optional[Dict[str, str]] = None,
                 on_hashes_updated: Optional[Callable[[Dict[str, str]], None]] = None,
                 max_concurrency: int = 3, min_interval: float = 0.25,
                 seed_artist: str = "5dfZ5uSmzR7VQK0udbAVpf"):
        self.hashes = dict(DEFAULT_HASHES)
        self.hashes.update({k: v for k, v in (hashes or {}).items() if k in DEFAULT_HASHES})
        self._on_hashes_updated = on_hashes_updated
        self.seed_artist = seed_artist
        self._token: Optional[str] = None
        self._token_exp = 0.0
        self._token_lock = threading.Lock()
        self._hash_lock = threading.Lock()
        self._hash_refreshed_at = 0.0
        self._sem = threading.BoundedSemaphore(max_concurrency)
        self._pace_lock = threading.Lock()
        self._next_slot = 0.0
        self._min_interval = min_interval
        self._cooldown_until = 0.0
        self.request_count = 0

    # ------------------------------------------------------------------ auth
    def token(self, force: bool = False) -> str:
        with self._token_lock:
            if not force and self._token and time.time() < self._token_exp - 90:
                return self._token
            for attempt in range(3):
                url = EMBED_URL.format(id=self.seed_artist)
                if force or attempt:
                    url += "?_=%d%d" % (int(time.time()), attempt)  # bypass CDN cache
                status, body, _ = _http(url)
                if status != 200:
                    raise SpotifyError("Không lấy được token Spotify (HTTP %s)" % status)
                m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.S)
                if not m:
                    raise SpotifyError("Trang embed của Spotify đã đổi cấu trúc (không thấy __NEXT_DATA__)")
                session = dig(json.loads(m.group(1)), "props", "pageProps", "state", "settings", "session") or {}
                tok = session.get("accessToken")
                if not tok:
                    raise SpotifyError("Không tìm thấy accessToken trong trang embed của Spotify")
                exp_ms = session.get("accessTokenExpirationTimestampMs")
                self._token = tok
                self._token_exp = exp_ms / 1000.0 if exp_ms else time.time() + 600
                if self._token_exp - time.time() > 150:
                    break
            return self._token

    # ---------------------------------------------------------------- hashes
    def refresh_hashes(self, force: bool = False) -> bool:
        """Scrape current persisted-query hashes from the web player bundles."""
        with self._hash_lock:
            if not force and time.time() - self._hash_refreshed_at < 300:
                return True
            self._hash_refreshed_at = time.time()
            status, html, _ = _http(WEB_PLAYER_URL.format(id=self.seed_artist))
            if status != 200:
                return False
            urls = set(re.findall(
                r'src="(https://open\.spotifycdn\.com/cdn/build/web-player/web-player\.[0-9a-f]+\.js)"', html))
            m = re.search(r'<script id="__CDN_FILE_URLS__"[^>]*>(.*?)</script>', html, re.S)
            if m:
                try:
                    files = json.loads(base64.b64decode(m.group(1).strip()).decode("utf-8"))
                    for key, value in files.items():
                        if (isinstance(value, str) and value.endswith(".js")
                                and any(h in key for h in _HASH_CHUNK_HINTS)):
                            urls.add(value)
                except (ValueError, UnicodeDecodeError):
                    pass
            found: Dict[str, str] = {}
            for url in urls:
                st, js, _ = _http(url, timeout=60)
                if st == 200:
                    for op, h in _HASH_RE.findall(js):
                        if op in DEFAULT_HASHES:
                            found[op] = h
            if not found:
                return False
            self.hashes.update(found)
            if self._on_hashes_updated:
                self._on_hashes_updated(dict(self.hashes))
            return True

    # --------------------------------------------------------------- queries
    def _pace(self) -> None:
        with self._pace_lock:
            t = time.time()
            start = max(t, self._next_slot, self._cooldown_until)
            self._next_slot = start + self._min_interval
        if start > t:
            time.sleep(start - t)

    def query(self, op: str, variables: dict, _attempt: int = 0) -> dict:
        h = self.hashes.get(op)
        if not h:
            raise SpotifyError("Thiếu mã truy vấn cho %s" % op)
        payload = json.dumps({
            "variables": variables,
            "operationName": op,
            "extensions": {"persistedQuery": {"version": 1, "sha256Hash": h}},
        }).encode("utf-8")
        with self._sem:
            if self._cooldown_until - time.time() > 120:  # told to wait longer than that: not asked before
                raise SpotifyError("Spotify đang giới hạn số lần đọc, app tạm nghỉ")
            self._pace()
            try:
                tok = self.token()
                status, text, hdrs = _http(PATHFINDER_URL, {
                    "Authorization": "Bearer " + tok,
                    "Content-Type": "application/json;charset=UTF-8",
                    "Accept": "application/json",
                    "App-Platform": "WebPlayer",
                }, payload)
            except (urllib.error.URLError, OSError) as e:
                status, text, hdrs = 0, str(e), {}
            self.request_count += 1
        if status == 200:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            if isinstance(data, dict):
                if data.get("errors") and not data.get("data"):
                    raise SpotifyError("Spotify báo lỗi (%s): %s" % (op, data["errors"][0].get("message")))
                return data.get("data") or {}
            status = 0
        if _attempt >= 4:
            raise SpotifyError("Spotify lỗi HTTP %s khi gọi %s: %s" % (status, op, text[:160]))
        low = text.lower()
        if status == 401:
            self.token(force=True)
        elif status in (400, 404, 412) and ("hash" in low or "persisted" in low):
            if not self.refresh_hashes():
                raise SpotifyError("Spotify đổi API (%s) và chưa tự cập nhật được mã truy vấn" % op)
        elif status == 429:
            retry_after = hdrs.get("retry-after", "")
            delay = float(retry_after) if retry_after.isdigit() else 5.0 * (2 ** _attempt)
            self._cooldown_until = time.time() + delay
        elif status == 0 or status >= 500:
            time.sleep(1.5 * (2 ** _attempt) + random.random())
        else:
            raise SpotifyError("Spotify lỗi HTTP %s khi gọi %s: %s" % (status, op, text[:160]))
        return self.query(op, variables, _attempt + 1)

    # ------------------------------------------------------------ high level
    def artist_overview(self, artist_id: str) -> dict:
        d = self.query("queryArtistOverview", {
            "uri": "spotify:artist:" + artist_id, "locale": "", "includePrelease": True})
        a = d.get("artistUnion") or {}
        if a.get("__typename") != "Artist":
            raise SpotifyError("Không tìm thấy nghệ sĩ %s trên Spotify" % artist_id)
        stats = a.get("stats") or {}
        disc = a.get("discography") or {}
        top = []
        for it in dig(disc, "topTracks", "items") or []:
            t = it.get("track") or {}
            tid = t.get("id") or _id_from_uri(t.get("uri"))
            if tid:
                top.append({
                    "id": tid, "name": t.get("name") or "", "playcount": to_int(t.get("playcount")),
                    "artists": _artists(t.get("artists")),
                    "cover": _image(dig(t, "albumOfTrack", "coverArt", "sources"), 64),
                })
        latest = disc.get("latest")
        pre = a.get("preRelease")
        pre_release = None
        if isinstance(pre, dict):
            pre_release = {
                "name": _find_first(pre, "name"),
                "uri": _find_first(pre, "uri"),
                "date": (_find_first(pre, "isoString") or "")[:19] or None,
                "cover": _image(_find_first(pre, "sources"), 300),
            }
        return {
            "id": a.get("id") or artist_id,
            "name": dig(a, "profile", "name") or "",
            "bio": _clean_bio(dig(a, "profile", "biography", "text")),
            "image": _image(dig(a, "visuals", "avatarImage", "sources"), 320),
            "header": _image(dig(a, "headerImage", "data", "sources"), 1500),
            "monthly_listeners": to_int(stats.get("monthlyListeners")),
            "followers": to_int(stats.get("followers")),
            "world_rank": to_int(stats.get("worldRank")) or None,
            "top_cities": [
                {"city": c.get("city"), "country": c.get("country"), "listeners": to_int(c.get("numberOfListeners"))}
                for c in dig(stats, "topCities", "items") or []
            ],
            "top_tracks": top,
            "counts": {k: dig(disc, k, "totalCount") for k in ("albums", "singles", "compilations")},
            "latest": _release(latest) if isinstance(latest, dict) and latest.get("uri") else None,
            "pre_release": pre_release,
        }

    def artist_releases(self, artist_id: str, include_appears_on: bool = False) -> List[dict]:
        """Releases in the artist's discography (albums, singles, compilations),
        optionally followed by releases of other artists they appear on."""
        uri = "spotify:artist:" + artist_id
        out: List[dict] = []
        seen = set()
        offset = 0
        while True:
            d = self.query("queryArtistDiscographyAll", {
                "uri": uri, "offset": offset, "limit": 100, "order": "DATE_DESC"})
            block = dig(d, "artistUnion", "discography", "all") or {}
            items = block.get("items") or []
            for it in items:
                for r in dig(it, "releases", "items") or []:
                    rel = _release(r)
                    if rel["id"] and rel["id"] not in seen:
                        seen.add(rel["id"])
                        rel["appears_on"] = False
                        out.append(rel)
            offset += len(items)
            if not items or offset >= (block.get("totalCount") or 0):
                break
        if not include_appears_on:
            return out
        d = self.query("queryArtistAppearsOn", {"uri": uri})
        for it in dig(d, "artistUnion", "relatedContent", "appearsOn", "items") or []:
            for r in dig(it, "releases", "items") or []:
                rel = _release(r)
                if rel["id"] and rel["id"] not in seen:
                    seen.add(rel["id"])
                    rel["appears_on"] = True
                    out.append(rel)
        return out

    def album_tracks(self, album_id: str) -> Tuple[dict, List[dict]]:
        uri = "spotify:album:" + album_id
        info: Optional[dict] = None
        tracks: List[dict] = []
        offset = 0
        while True:
            d = self.query("getAlbum", {"uri": uri, "locale": "", "offset": offset, "limit": 50})
            a = d.get("albumUnion") or {}
            if not a or a.get("__typename") not in (None, "Album"):
                raise SpotifyError("Không đọc được album %s" % album_id)
            if info is None:
                info = {
                    "id": album_id, "name": a.get("name") or "", "type": a.get("type"),
                    "date": _date(a.get("date")), "cover": _image(dig(a, "coverArt", "sources"), 300),
                    "label": a.get("label"), "artists": _artists(a.get("artists")),
                }
            items = dig(a, "tracksV2", "items") or []
            for it in items:
                t = it.get("track") or {}
                tid = _id_from_uri(t.get("uri"))
                if tid:
                    tracks.append({
                        "id": tid, "name": t.get("name") or "",
                        "playcount": to_int(t.get("playcount")),
                        "artists": _artists(t.get("artists")),
                        "duration_ms": dig(t, "duration", "totalMilliseconds"),
                        "playable": dig(t, "playability", "playable"),
                    })
            offset += len(items)
            if not items or offset >= (dig(a, "tracksV2", "totalCount") or 0):
                break
        return info or {"id": album_id}, tracks

    def track(self, track_id: str) -> dict:
        d = self.query("getTrack", {"uri": "spotify:track:" + track_id})
        t = d.get("trackUnion") or {}
        if t.get("__typename") != "Track":
            raise SpotifyError("Không tìm thấy bài hát %s trên Spotify" % track_id)
        artists = _artists(t.get("firstArtist")) + _artists(t.get("otherArtists"))
        alb = t.get("albumOfTrack") or {}
        return {
            "id": t.get("id") or track_id,
            "name": t.get("name") or "",
            "playcount": to_int(t.get("playcount")),
            "artists": artists,
            "duration_ms": dig(t, "duration", "totalMilliseconds"),
            "album": {
                "id": alb.get("id") or _id_from_uri(alb.get("uri")),
                "name": alb.get("name") or "", "type": alb.get("type"),
                "date": _date(alb.get("date")),
                "cover": _image(dig(alb, "coverArt", "sources"), 300),
            },
        }

    def search_artists(self, term: str, limit: int = 8) -> List[dict]:
        d = self.query("searchArtists", {
            "searchTerm": term, "offset": 0, "limit": limit, "numberOfTopResults": 5,
            "includeAudiobooks": False, "includePreReleases": False})
        out = []
        for it in dig(d, "searchV2", "artists", "items") or []:
            a = it.get("data") or {}
            aid = _id_from_uri(a.get("uri"))
            if aid:
                out.append({
                    "id": aid, "name": dig(a, "profile", "name") or "",
                    "image": _image(dig(a, "visuals", "avatarImage", "sources"), 160),
                })
        return out

    @staticmethod
    def resolve_link(text: str) -> Tuple[Optional[str], Optional[str]]:
        """Parse a Spotify link; follows spotify.link short links if needed."""
        kind, sid = parse_spotify_ref(text)
        if kind:
            return kind, sid
        m = SHORT_LINK_RE.search(text or "")
        if not m:
            return None, None
        try:
            req = urllib.request.Request(m.group(0), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                final_url = r.geturl()
                body = r.read(200000).decode("utf-8", "replace")
        except (urllib.error.URLError, OSError):
            return None, None
        kind, sid = parse_spotify_ref(final_url)
        if kind:
            return kind, sid
        return parse_spotify_ref(body)
