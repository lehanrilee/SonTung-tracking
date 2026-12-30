"""Sơn Tùng M-TP on social networks: followers, posts and how the latest posts did — read from each network's
public pages (no login) — plus Apple Music charts (via kworb.net).

* Facebook: the page's own HTML (exact followers, "talking about this", the newest post) and Facebook's official
  Page Plugin (the latest posts; Facebook rounds those counts to 0.1K).
* TikTok: the profile and video pages (headless Chrome only if TikTok answers with its bot check) and the creator
  embed (latest videos): exact followers, likes and videos; each video's numbers are rounded by TikTok.
* X: the FxTwitter API (exact followers and posts) and, signed in (X_SESSION), the latest posts.
* Threads: the public profile page (exact followers, threads and the latest posts' numbers).
* Instagram: signed in with the owner's Instagram login (the IG_SESSION secret): exact followers, posts and the
  latest posts; without it, Instagram's public profile embed (exact post count, followers rounded by Instagram).
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import html as htmllib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple, Union

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
APP_UA = "SonTungDataTracking/1.0 (+https://lehanrilee.github.io/SonTung-tracking/)"
VN = timezone(timedelta(hours=7))
CHROME_CANDIDATES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                     "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

FB_PAGE = "https://www.facebook.com/%s"
FB_PLUGIN = ("https://www.facebook.com/plugins/page.php?href=%s&tabs=timeline&width=500&height=3000"
             "&small_header=true&hide_cover=true&show_facepile=false&locale=en_US")
TT_PROFILE = "https://www.tiktok.com/@%s"
TT_VIDEO = "https://www.tiktok.com/@%s/video/%s"
TT_FEED = "https://www.tiktok.com/api/creator/item_list/"
X_API = "https://api.fxtwitter.com/%s"
X_REPLIES = "https://api.fxtwitter.com/2/conversation/%s"
THREADS_PAGE = "https://www.threads.com/@%s"
# X's website asks for a profile's posts with this query (as of 11/2026); the feature flags go with it.
X_TIMELINE = "https://x.com/i/api/graphql/ZFKu1DFS63hgrkLzR3Hsdw/UserOriginalsTimeline"
X_TIMELINE_FEATURES = {
    "articles_preview_enabled": True, "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "communities_web_enable_tweet_community_results_fetch": True,
    "content_disclosure_ai_generated_indicator_enabled": True, "content_disclosure_indicator_enabled": True,
    "creator_subscriptions_tweet_preview_api_enabled": True, "freedom_of_speech_not_reach_fetch_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "longform_notetweets_consumption_enabled": True, "longform_notetweets_inline_media_enabled": False,
    "longform_notetweets_rich_text_read_enabled": True, "post_ctas_fetch_enabled": False,
    "premium_content_api_read_enabled": False, "profile_label_improvements_pcf_label_in_post_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True, "responsive_web_enhance_cards_enabled": False,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_grok_analysis_button_from_backend": True,
    "responsive_web_grok_analyze_button_fetch_trends_enabled": False,
    "responsive_web_grok_analyze_post_followups_enabled": True, "responsive_web_grok_annotations_enabled": True,
    "responsive_web_grok_community_note_auto_translation_is_enabled": True,
    "responsive_web_grok_image_annotation_enabled": True, "responsive_web_grok_imagine_annotation_enabled": True,
    "responsive_web_grok_share_attachment_enabled": True, "responsive_web_grok_show_grok_translated_post": True,
    "responsive_web_jetfuel_frame": True, "responsive_web_made_on_x_label_enabled": False,
    "responsive_web_nested_quote_preview_enabled": True, "responsive_web_profile_redirect_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "rweb_cashtags_composer_attachment_enabled": True, "rweb_cashtags_enabled": True,
    "rweb_conversational_replies_downvote_enabled": False, "rweb_sports_post_context_enabled": True,
    "rweb_tipjar_consumption_enabled": False, "rweb_video_screen_enabled": False, "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "verified_phone_label_enabled": False, "view_counts_everywhere_api_enabled": True,
    "x_elections_post_context_enabled": True,
}
IG_EMBED = "https://www.instagram.com/%s/embed/"
IG_PAGE = "https://www.instagram.com/%s/"
IG_GRAPHQL = "https://www.instagram.com/api/graphql"
IG_APP_ID = "936619743392459"  # Instagram's own website
IG_ASBD_ID = "359341"
# The two queries Instagram's website runs to show a profile (as of 11/2026). If Instagram retires them, the
# tracker falls back to the public embed and the private alert says the queries need updating.
IG_POSTS_DOC = "29911767465181002"    # PolarisProfilePostsQuery: the latest 12 posts
IG_POSTS_VARS = {
    "data": {"count": 12, "include_reel_media_seen_timestamp": True, "include_relationship_info": True,
             "latest_besties_reel_media": True, "latest_reel_media": True},
    "__relay_internal__pv__PolarisMultiCaptionCarouselEnabledrelayprovider": True,
    "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider": True,
    "__relay_internal__pv__PolarisSEOIsCrawlerrelayprovider": False,
    "__relay_internal__pv__PolarisProductTagIndicatorEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisThreadsStyleCommentsEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisReelsRecoDebugOverlayEnabledrelayprovider": False,
}
IG_PROFILE_DOC = "29609640381972919"  # PolarisProfilePageContentQuery: followers, posts
IG_PROFILE_VARS = {
    "enable_integrity_filters": True,
    "__relay_internal__pv__PolarisCannesGuardianExperienceEnabledrelayprovider": True,
    "__relay_internal__pv__PolarisCASB976ProfileEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisProfileInformTreatmentBannerEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisWebSchoolsEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisProfileRingsGradientEnabledrelayprovider": True,
    "__relay_internal__pv__PolarisDSA16EntrypointEnabledrelayprovider": False,
    "__relay_internal__pv__PolarisRepostsConsumptionEnabledrelayprovider": True,
    "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider": True,
}
APPLE_CHART = "https://kworb.net/charts/apple_s/%s.html"


class SocialError(Exception):
    pass


class Blocked(SocialError):
    """The site said "too many requests": it is left alone for a while (engine._check_social, tiktok.Refresh.ask)."""


# ------------------------------------------------------------------ fetching
def http_get(url: str, headers: Optional[Dict] = None, timeout: float = 40,
             data: Union[Dict, bytes, None] = None) -> Tuple[int, str]:
    """GET (or POST ``data``: a form, or bytes as they are): (HTTP status, text)."""
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip"}
    h.update(headers or {})
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=timeout) as r:
            raw, status, enc = r.read(), r.status, r.headers.get("Content-Encoding")
    except urllib.error.HTTPError as e:
        raw, status, enc = e.read(), e.code, e.headers.get("Content-Encoding") if e.headers else None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        raise SocialError("không kết nối được (%s)" % type(e).__name__)
    if status == 429:
        raise Blocked("bị giới hạn số lần đọc (HTTP 429)")
    if (enc or "").lower() == "gzip":
        try:
            raw = gzip.decompress(raw)
        except (OSError, EOFError):
            pass
    return status, raw.decode("utf-8", "replace")


def http_bytes(url: str, timeout: float = 20) -> bytes:
    """A small public file (a video's picture)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
            return r.read(2_000_000)
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        raise SocialError("không tải được ảnh (%s)" % type(e).__name__)


def chrome_bin() -> Optional[str]:
    if os.environ.get("CHROME_BIN"):
        return os.environ["CHROME_BIN"]
    for c in CHROME_CANDIDATES:
        path = shutil.which(c) or (c if os.path.isabs(c) and os.path.exists(c) else None)
        if path:
            return path
    return None


def render(url: str, budget_ms: int = 20000, size: str = "1280,2000", timeout: float = 90) -> str:
    """The page's DOM after its scripts ran (headless Chrome) — for sites that answer plain requests with a
    bot check or build the page in the browser."""
    exe = chrome_bin()
    if not exe:
        raise SocialError("máy cập nhật chưa có Chrome")
    profile = tempfile.mkdtemp(prefix="st-chrome-")
    args = [exe, "--headless=new", "--disable-gpu", "--disable-dev-shm-usage", "--no-first-run",
            "--no-default-browser-check", "--mute-audio", "--lang=en-US", "--user-data-dir=" + profile,
            "--window-size=" + size, "--virtual-time-budget=%d" % budget_ms, "--user-agent=" + UA, "--dump-dom", url]
    if sys.platform.startswith("linux"):
        args.insert(1, "--no-sandbox")  # CI runners restrict the sandbox's user namespaces
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        raise SocialError("trang tải quá lâu")
    finally:
        shutil.rmtree(profile, ignore_errors=True)


# ------------------------------------------------------------------ helpers
def _int(s) -> Optional[int]:
    digits = re.sub(r"[^\d]", "", str(s if s is not None else ""))
    return int(digits) if digits else None


def short_count(text: str) -> Optional[int]:
    """"71.4K" -> 71400, "1.0K" -> 1000, "587" -> 587, "8.1M" -> 8100000."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([KMB]?)\s*", text or "", re.I)
    if not m:
        return None
    mult = {"": 1, "K": 10 ** 3, "M": 10 ** 6, "B": 10 ** 9}[m.group(2).upper()]
    return int(round(float(m.group(1).replace(",", ".")) * mult))


def _text_tokens(dom: str) -> List[str]:
    """Visible text of a rendered page, one token per text node."""
    dom = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", dom, flags=re.S)
    dom = re.sub(r"<svg\b.*?</svg>", " ", dom, flags=re.S)
    return [t for t in (htmllib.unescape(p).strip() for p in re.split(r"<[^>]+>", dom)) if t]


def _rehydration(dom: str, key: str) -> Optional[Dict]:
    m = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">(.*?)</script>', dom,
                  re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1)).get("__DEFAULT_SCOPE__", {}).get(key)
    except ValueError:
        return None


IG_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def ig_code_time(code: str) -> Optional[int]:
    """When an Instagram post was published, from its link code (the media ID carries the time)."""
    n = 0
    for ch in code or "":
        if ch not in IG_ALPHABET:
            return None
        n = n * 64 + IG_ALPHABET.index(ch)
    return int(((n >> 23) + 1314220021721) / 1000) if n else None


def x_id_time(post_id: str) -> Optional[int]:
    """When an X post was published, from its ID."""
    return ((int(post_id) >> 22) + 1288834974657) // 1000 if str(post_id).isdigit() else None


def tt_video_time(video_id: str) -> Optional[int]:
    """When a TikTok video was posted, from its ID."""
    return int(video_id) >> 32 if str(video_id).isdigit() else None


# ------------------------------------------------------------------ Facebook
def parse_fb_page(page: str) -> Dict:
    """Exact followers and "talking about this" (people engaging with the page in the last 7 days) from the
    page's description, and the exact numbers of its newest post."""
    meta = re.search(r'<meta name="description" content="([^"]*)"', page)
    desc = htmllib.unescape(meta.group(1)) if meta else ""
    followers = re.search(r"([\d,.]+) (?:followers|likes)", desc)
    talking = re.search(r"([\d,.]+) talking about this", desc)
    out = {"followers": _int(followers.group(1)) if followers else None,
           "talking": _int(talking.group(1)) if talking else None, "latest": None}
    m = re.search(r'"reaction_count":\{"count":(\d+)', page)
    if m:
        around = page[max(0, m.start() - 4000): m.end() + 4000]
        shares = re.search(r'"share_count":\{"count":(\d+)', around)
        comments = re.search(r'"comments":\{"total_count":(\d+)', around) or re.search(
            r'"total_comment_count":(\d+)', around)
        out["latest"] = {"reactions": int(m.group(1)), "comments": int(comments.group(1)) if comments else None,
                         "shares": int(shares.group(1)) if shares else None}
        links = {u.replace("\\/", "/") for u in re.findall(r'"permalink_url":"([^"]+)"', page)}
        if len(links) == 1:  # the one post this page shows: its link opens its comments
            out["latest"]["url"] = links.pop()
    if out["followers"] is None:
        raise SocialError("Facebook không trả về số người theo dõi")
    return out


_FB_AGE = re.compile(r"^(?:Just now|\d+\s?(?:s|m|h|d|w|mins?|hrs?|days?|weeks?)|Yesterday(?: at .*)?|"
                     r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}(?:, \d{4})?(?: at .*)?)$")
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                       "dec"), 1)}
_COUNT = re.compile(r"^\d+(?:\.\d)?[KM]?$")


def fb_age_time(age: str, ts: int) -> Optional[int]:
    """Approximate time of a post from Facebook's "2d" / "5h" / "Nov 22" label."""
    a = age.strip().lower()
    if a == "just now":
        return ts
    m = re.match(r"(\d+)\s?(s|m|h|d|w)", a)
    if m:
        return ts - int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 7 * 86400}[m.group(2)]
    if a.startswith("yesterday"):
        return ts - 86400
    m = re.match(r"([a-z]{3})[a-z]* (\d{1,2})(?:, (\d{4}))?", a)
    if m and m.group(1) in _MONTHS:
        today = datetime.fromtimestamp(ts, VN)
        year = int(m.group(3)) if m.group(3) else today.year
        try:
            d = datetime(year, _MONTHS[m.group(1)], int(m.group(2)), 12, tzinfo=VN)
        except ValueError:
            return None
        if not m.group(3) and d > today:
            d = d.replace(year=year - 1)
        return int(d.timestamp())
    return None


def parse_fb_plugin(dom: str, name: str, ts: int) -> List[Dict]:
    """The latest posts in Facebook's Page Plugin: "<page> · 2d · text · 71.4K · 3.2K · 1.0K" (reactions,
    comments, shares — rounded by Facebook)."""
    tokens = _text_tokens(dom)
    starts = [i for i in range(len(tokens) - 1) if tokens[i] == name and _FB_AGE.match(tokens[i + 1])]
    posts: List[Dict] = []
    for n, i in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(tokens)
        body = [t for t in tokens[i + 2: end] if t != "See more on Facebook"]
        counts: List[Optional[int]] = []
        while body and _COUNT.match(body[-1]) and len(counts) < 3:
            counts.insert(0, short_count(body.pop()))
        counts = (counts + [None, None, None])[:3]  # always reactions first, then comments, shares
        posts.append({"age": tokens[i + 1], "at": fb_age_time(tokens[i + 1], ts), "text": " ".join(body)[:280],
                      "reactions": counts[0], "comments": counts[1], "shares": counts[2], "rounded": True})
    return posts


def fetch_facebook(page_name: str) -> Dict:
    """The page itself: exact followers, "talking about this" and the newest post's exact numbers."""
    status, page = http_get(FB_PAGE % page_name, {"Accept": "text/html", "Sec-Fetch-Mode": "navigate"})
    if status != 200:
        raise SocialError("Facebook trả lỗi HTTP %s" % status)
    out = parse_fb_page(page)
    title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
    out["name"] = htmllib.unescape(title.group(1)) if title else page_name
    return out


def merge_fb_latest(posts: List[Dict], latest: Optional[Dict]) -> bool:
    """Give the newest post the page's exact numbers when they belong to it: close to the plugin's rounded
    numbers, or — once exact — grown since the last check."""
    p = posts[0] if posts else None
    if not p or not latest or not p.get("reactions") or latest.get("reactions") is None:
        return False
    if p.get("rounded"):
        if abs(p["reactions"] - latest["reactions"]) > max(600, p["reactions"] // 100):
            return False
    elif not p["reactions"] <= latest["reactions"] <= p["reactions"] * 1.5 + 1000:
        return False
    p.update(reactions=latest["reactions"], rounded=False,
             comments=latest["comments"] if latest.get("comments") is not None else p.get("comments"),
             shares=latest["shares"] if latest.get("shares") is not None else p.get("shares"))
    if latest.get("url"):
        p["url"] = latest["url"]
    return True


def parse_fb_comments(page: str) -> List[Tuple[str, str]]:
    """[(who, text)] of the comments a post's public page carries for visitors who aren't signed in: 10 of them.
    The same page also carries about ten other posts of the account with theirs; a comment's ID ("comment:<post>_<comment>"
    in base64) tells whose it is, and the page's first post ID is its own post."""
    own = re.search(r'"post_id":"(\d+)"', page)
    found: Dict[str, Tuple[str, str]] = {}
    for block in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', page, re.S) if own else []:
        if '"Comment"' not in block:
            continue
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for o in _dicts(data):
            if o.get("__typename") == "Comment" and isinstance(o.get("body"), dict) and o.get("id"):
                try:
                    of = base64.b64decode(o["id"] + "==").decode("utf-8", "replace")
                except ValueError:
                    continue
                if of.startswith("comment:%s_" % own.group(1)):
                    who = o.get("author") or {}
                    found[o["id"]] = (str(who.get("id") or who.get("name") or o["id"]), o["body"].get("text") or "")
    return list(found.values())


def fetch_fb_comments(url: str) -> List[Tuple[str, str]]:
    status, page = http_get(url, NAVIGATE)
    found = parse_fb_comments(page) if status == 200 else []
    if not found:
        raise SocialError("Facebook không hiện bình luận (HTTP %s)" % status)
    return found


def fetch_facebook_posts(page_name: str, name: str, latest: Optional[Dict]) -> List[Dict]:
    """The latest 5 posts from Facebook's Page Plugin (rendered in headless Chrome)."""
    dom = render(FB_PLUGIN % urllib.parse.quote("https://www.facebook.com/" + page_name, safe=""), size="600,3000")
    posts = parse_fb_plugin(dom, name, int(time.time()))[:5]
    if not posts:
        raise SocialError("Facebook không trả về bài đăng")
    merge_fb_latest(posts, latest)
    return posts


# ------------------------------------------------------------------ TikTok
def parse_tt_profile(dom: str) -> Dict:
    ud = _rehydration(dom, "webapp.user-detail") or {}
    info = ud.get("userInfo") or {}
    st = info.get("statsV2") or info.get("stats") or {}
    if not st:
        raise SocialError("TikTok không trả về số liệu hồ sơ")
    ids = list(dict.fromkeys(re.findall(r'/video/(\d{18,20})', dom)))
    return {"followers": _int(st.get("followerCount")), "likes": _int(st.get("heartCount") or st.get("heart")),
            "posts": _int(st.get("videoCount")), "name": (info.get("user") or {}).get("nickname"),
            "sec_uid": (info.get("user") or {}).get("secUid"),
            "video_ids": sorted(ids, key=lambda v: -int(v))}


def tiktok_post(it: Dict) -> Optional[Dict]:
    """One video from TikTok's own record of it (its page or a creator's feed)."""
    st = it.get("statsV2") or it.get("stats") or {}
    if not it.get("id") or _int(st.get("playCount")) is None:
        return None
    return {"id": str(it["id"]), "at": _int(it.get("createTime")) or tt_video_time(str(it["id"])),
            "text": (it.get("desc") or "")[:2000],
            "likes": _int(st.get("diggCount")), "comments": _int(st.get("commentCount")),
            "shares": _int(st.get("shareCount")), "views": _int(st.get("playCount")),
            "saves": _int(st.get("collectCount")), "duration": _int((it.get("video") or {}).get("duration")),
            "ad": bool(it.get("isAd")), "region": it.get("locationCreated"), "rounded": True}


# A browser opening the page (TikTok's bot check lets these through, also from GitHub's servers).
NAVIGATE = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none", "Sec-Fetch-Dest": "document", "Sec-Fetch-User": "?1", "Upgrade-Insecure-Requests": "1"}


def _tt_page(url: str) -> str:
    """A TikTok page with its data: a plain request first, headless Chrome if TikTok answers with its bot check
    (Chrome itself gets a captcha on GitHub's servers). Told "too many requests", it doesn't try again."""
    try:
        status, page = http_get(url, NAVIGATE)
        if status == 200 and "__UNIVERSAL_DATA_FOR_REHYDRATION__" in page:
            return page
    except Blocked:
        raise
    except SocialError:
        pass
    return render(url)


def fetch_tiktok(handle: str) -> Dict:
    return parse_tt_profile(_tt_page(TT_PROFILE % handle))


_TT_DEVICE = "7290000000000000001"  # the feed wants one; always the same


def tiktok_feed(sec_uid: str, cursor: int) -> Tuple[List[Dict], bool]:
    """A creator's public videos older than ``cursor`` (milliseconds), ~15 per page, with every count: the list
    TikTok's website loads. Returns (TikTok's records, whether there are older ones)."""
    q = {"aid": "1988", "app_language": "en", "app_name": "tiktok_web", "browser_language": "en-US",
         "browser_name": "Mozilla", "browser_online": "true", "browser_platform": "MacIntel",
         "browser_version": "5.0 (Macintosh)", "channel": "tiktok_web", "cookie_enabled": "true", "count": "15",
         "cursor": str(cursor), "device_id": _TT_DEVICE, "device_platform": "web_pc", "focus_state": "true",
         "from_page": "user", "history_len": "2", "is_fullscreen": "false", "is_page_visible": "true",
         "language": "en", "os": "mac", "region": "US", "screen_height": "1080", "screen_width": "1920",
         "secUid": sec_uid, "type": "1", "tz_name": "UTC", "webcast_language": "en"}
    status, body = http_get(TT_FEED + "?" + urllib.parse.urlencode(q), {"Referer": "https://www.tiktok.com/"}, 20)
    try:
        d = json.loads(body) if status == 200 else None
    except ValueError:
        d = None
    if not isinstance(d, dict) or d.get("statusCode") not in (0, None):
        raise SocialError("TikTok không trả về danh sách video (HTTP %s)" % status)
    return d.get("itemList") or [], bool(d.get("hasMorePrevious"))


# ------------------------------------------------------------------ X
def fetch_x(handle: str) -> Dict:
    for attempt in range(2):  # FxTwitter now and then answers 404 for an existing account: one more try
        status, text = http_get(X_API % handle, {"User-Agent": APP_UA, "Accept": "application/json"})
        try:
            user = json.loads(text)["user"]
            break
        except (ValueError, KeyError, TypeError):
            if attempt:
                raise SocialError("FxTwitter trả lỗi HTTP %s" % status)
            time.sleep(3)
    return {"followers": _int(user.get("followers")), "posts": _int(user.get("tweets") or user.get("statuses")),
            "likes": _int(user.get("likes")), "media": _int(user.get("media_count")), "name": user.get("name"),
            "user_id": str(user.get("id") or "") or None}


def fetch_x_replies(post_id: str, handle: str, pages: int) -> Tuple[List[Tuple[str, str]], Optional[int]]:
    """([(who, text)] of the replies under a post, how many it has), from FxTwitter: public, no login."""
    found: Dict[str, Tuple[str, str]] = {}
    cursor, total = "", None
    for _ in range(pages):
        status, text = http_get(X_REPLIES % post_id + ("?cursor=" + urllib.parse.quote(cursor) if cursor else ""),
                                {"User-Agent": APP_UA, "Accept": "application/json"})
        try:
            d = json.loads(text) if status == 200 else None
        except ValueError:
            d = None
        if not isinstance(d, dict) or not d.get("status"):
            raise SocialError("FxTwitter trả lỗi HTTP %s" % status)
        total, before = _int(d["status"].get("replies")), len(found)
        for r in d.get("replies") or []:
            who = (r.get("author") or {}).get("screen_name") or ""
            if who.lower() != handle.lower():
                found[str(r.get("id"))] = (who, r.get("text") or "")
        cursor = (d.get("cursor") or {}).get("bottom")
        if not cursor or len(found) == before:
            break
        time.sleep(1)
    return list(found.values()), total


class XLoginError(SocialError):
    """X refused the saved login."""


def x_session() -> Optional[Dict]:
    """The X login saved as the X_SESSION secret: {"cookie": "...", "ua": "...", "bearer": "Bearer …"} — the
    bearer is the public key of X's own website, the same for every visitor."""
    try:
        data = json.loads(os.environ.get("X_SESSION") or "")
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    # Cloudflare's cookies only hold for the computer that logged in: never sent from elsewhere.
    parts = [c for c in (data.get("cookie") or "").split("; ")
             if c.split("=", 1)[0] not in ("cf_clearance", "__cf_bm", "gt")]
    ct0 = next((c.split("=", 1)[1] for c in parts if c.startswith("ct0=")), None)
    if not ct0 or not any(c.startswith("auth_token=") for c in parts) or not data.get("bearer"):
        return None
    return {"cookie": "; ".join(parts), "ct0": ct0, "ua": data.get("ua") or UA, "bearer": data["bearer"]}


def _x_tweet_nodes(o, found: Dict, pinned: set):
    if isinstance(o, dict):
        if o.get("type") == "TimelinePinEntry":
            res = ((((o.get("entry") or {}).get("content") or {}).get("itemContent") or {}).get("tweet_results")
                   or {}).get("result") or {}
            if (res.get("tweet") or res).get("rest_id"):
                pinned.add((res.get("tweet") or res)["rest_id"])
        res = (o.get("tweet_results") or {}).get("result") if isinstance(o.get("tweet_results"), dict) else None
        if res:
            t = res.get("tweet") or res  # "TweetWithVisibilityResults" wraps the tweet
            if t.get("rest_id") and isinstance(t.get("legacy"), dict):
                found.setdefault(t["rest_id"], t)
            return  # never the quoted tweet inside
        for v in o.values():
            _x_tweet_nodes(v, found, pinned)
    elif isinstance(o, list):
        for v in o:
            _x_tweet_nodes(v, found, pinned)


def parse_x_timeline(data: Dict, user_id: str, handle: str) -> List[Dict]:
    """The account's own latest posts from X's profile timeline, newest first: no reposts, no replies (a thread's
    follow-ups), exact numbers."""
    found: Dict[str, Dict] = {}
    pinned: set = set()
    _x_tweet_nodes(data, found, pinned)
    posts = []
    for tid, t in found.items():
        lg = t["legacy"]
        if lg.get("user_id_str") != user_id or lg.get("retweeted_status_result") or lg.get("in_reply_to_status_id_str"):
            continue
        try:
            at = int(datetime.strptime(lg["created_at"], "%a %b %d %H:%M:%S %z %Y").timestamp())
        except (KeyError, ValueError):
            at = x_id_time(tid)
        text = re.sub(r"\s*https://t\.co/\w+\s*$", "", lg.get("full_text") or "")
        posts.append({"id": tid, "url": "https://x.com/%s/status/%s" % (handle, tid), "at": at, "text": text[:280],
                      "likes": lg.get("favorite_count"), "reposts": lg.get("retweet_count"),
                      "replies": lg.get("reply_count"), "quotes": lg.get("quote_count"),
                      "bookmarks": lg.get("bookmark_count"), "views": _int((t.get("views") or {}).get("count")),
                      "pinned": tid in pinned, "rounded": False})
    posts.sort(key=lambda p: -(p["at"] or 0))
    return posts


def fetch_x_posts(handle: str, user_id: str) -> List[Dict]:
    """Signed in (X_SESSION): the latest posts on the profile, asked the way X's website asks (one request)."""
    sess = x_session()
    if not sess:
        raise XLoginError("chưa có phiên đăng nhập X")
    features = dict(X_TIMELINE_FEATURES)
    for attempt in range(2):
        query = urllib.parse.urlencode({
            "variables": json.dumps({"userId": user_id, "count": 20, "includePromotedContent": False,
                                     "withQuickPromoteEligibilityTweetFields": False, "withVoice": True},
                                    separators=(",", ":")),
            "features": json.dumps(features, separators=(",", ":")),
            "fieldToggles": json.dumps({"withPayments": False, "withArticlePlainText": False}, separators=(",", ":"))})
        status, text = http_get(X_TIMELINE + "?" + query, {
            "User-Agent": sess["ua"], "Cookie": sess["cookie"], "authorization": sess["bearer"],
            "x-csrf-token": sess["ct0"], "x-twitter-auth-type": "OAuth2Session", "x-twitter-active-user": "yes",
            "x-twitter-client-language": "en", "content-type": "application/json", "Accept": "*/*",
            "Referer": "https://x.com/%s" % handle})
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        # X added a required feature flag: add the ones it names and ask once more.
        missing = re.search(r"features cannot be null: ([\w, ]+)", text) if status == 400 and not attempt else None
        if missing:
            features.update({f.strip(): False for f in missing.group(1).split(",") if f.strip()})
            continue
        break
    if status in (401, 403):
        raise XLoginError("X từ chối phiên đăng nhập (HTTP %s)" % status)
    if status != 200 or not isinstance(data, dict) or not data.get("data"):
        raise SocialError("X đã đổi cách lấy bài đăng (HTTP %s)" % status)
    return parse_x_timeline(data, user_id, handle)


# ------------------------------------------------------------------ Threads
def _dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _dicts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _dicts(v)


def parse_threads(page: str, username: str) -> Dict:
    """Threads' public profile page: exact followers, the number of threads ("821.2K Followers • 21 Threads")
    and the latest posts it carries for visitors who aren't signed in (4 or so), each with exact likes,
    replies, reposts, quotes and shares."""
    desc = ""
    for tag in re.findall(r"<meta\b[^>]*>", page):
        if re.search(r'(?:name|property)="(?:og:)?description"', tag):
            m = re.search(r'content="([^"]*)"', tag)
            if m:
                desc = htmllib.unescape(m.group(1))
                break
    f_text = re.search(r"([\d.,]+[KMB]?) Followers", desc)
    p_text = re.search(r"([\d.,]+) Threads", desc)
    out = {"followers": None, "followers_text": f_text.group(1) if f_text else None, "name": None,
           "posts": _int(p_text.group(1)) if p_text else None, "latest": []}
    posts: Dict[str, Dict] = {}
    for block in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', page, re.S):
        if "follower_count" not in block and "thread_items" not in block:
            continue
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for o in _dicts(data):
            if out["followers"] is None and o.get("username") == username and isinstance(o.get("follower_count"), int):
                out.update(followers=o["follower_count"], name=o.get("full_name"))
            items = o.get("thread_items")
            if not isinstance(items, list) or not items or not isinstance(items[0], dict):
                continue
            p = items[0].get("post") or {}  # a thread's first post; the next items are the author's follow-ups
            tp = p.get("text_post_app_info") or {}
            if not p.get("code") or (p.get("user") or {}).get("username") != username or p["code"] in posts:
                continue  # also skips reposts of other accounts' posts
            posts[p["code"]] = {
                "id": p["code"], "url": "https://www.threads.com/@%s/post/%s" % (username, p["code"]),
                "at": p.get("taken_at"), "text": ((p.get("caption") or {}).get("text") or "")[:280],
                "likes": p.get("like_count"), "replies": tp.get("direct_reply_count"),
                "reposts": tp.get("repost_count"), "quotes": tp.get("quote_count"), "shares": tp.get("reshare_count"),
                "pinned": bool((tp.get("pinned_post_info") or {}).get("is_pinned_to_profile")), "rounded": False}
    if out["followers"] is None and not out["followers_text"]:
        raise SocialError("Threads không trả về hồ sơ")
    out["latest"] = sorted(posts.values(), key=lambda x: -(x["at"] or 0))
    return out


def fetch_threads(username: str) -> Dict:
    status, page = http_get(THREADS_PAGE % username, NAVIGATE)
    if status != 200:
        raise SocialError("Threads trả lỗi HTTP %s" % status)
    return parse_threads(page, username)


# ------------------------------------------------------------------ Instagram
def parse_ig_embed(dom: str) -> Dict:
    """Instagram's public profile embed: "8.1M followers • 40 posts" (followers rounded by Instagram)."""
    text = " ".join(_text_tokens(dom))
    f = re.search(r"([\d.,]+[KMB]?) followers", text)
    p = re.search(r"([\d.,]+) posts", text)
    if not f and not p:
        raise SocialError("Instagram không trả về hồ sơ")
    return {"followers": None, "followers_text": f.group(1) if f else None, "posts": _int(p.group(1)) if p else None}


class IgLoginError(SocialError):
    """Instagram refused the saved login (signed out, or asks to confirm it in the app)."""


def ig_session() -> Optional[Dict]:
    """The Instagram login saved as the IG_SESSION secret: the site's cookies, optionally as JSON together with
    the browser that logged in ({"cookie": "...", "ua": "..."})."""
    raw = (os.environ.get("IG_SESSION") or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        data = {"cookie": raw}
    cookie = (data.get("cookie") if isinstance(data, dict) else "") or ""
    if "sessionid=" not in cookie:
        return None
    csrf = re.search(r"(?:^|;\s*)csrftoken=([^;]+)", cookie)
    return {"cookie": cookie, "ua": data.get("ua") or UA, "csrf": csrf.group(1) if csrf else ""}


def ig_session_key() -> Optional[str]:
    """A short fingerprint of the saved Instagram login (never the login itself): tells whether it was replaced."""
    sess = ig_session()
    return hashlib.sha256(sess["cookie"].encode()).hexdigest()[:12] if sess else None


def _ig_post(n: Dict, owner: Optional[str]) -> Dict:
    code = n.get("code")
    likes = n.get("like_count")
    return {"id": code, "url": "https://www.instagram.com/p/%s/" % code if code else None,
            "at": n.get("taken_at") or ig_code_time(code),
            "kind": {1: "photo", 2: "video", 8: "album"}.get(n.get("media_type"), "post"),
            "reel": n.get("product_type") == "clips", "text": ((n.get("caption") or {}).get("text") or "")[:280],
            "likes": None if n.get("like_and_view_counts_disabled") or not isinstance(likes, int) else likes,
            "comments": n.get("comment_count"), "pinned": bool(n.get("timeline_pinned_user_ids")),
            "collab": bool(owner and str((n.get("user") or {}).get("pk") or n.get("owner_id") or owner) != owner),
            "rounded": False}


def parse_ig_posts(data: Dict, username: str) -> Tuple[Optional[str], List[Dict]]:
    """(the account's user ID, its latest posts newest first) from the website's posts query. Pinned posts
    come first on the profile, so posts are sorted by time; collab posts by another account are marked."""
    conn = ((data or {}).get("data") or {}).get("xdt_api__v1__feed__user_timeline_graphql_connection")
    if not conn:
        raise SocialError("Instagram không trả về bài đăng")
    nodes = [e.get("node") or {} for e in conn.get("edges") or []]
    owners = [str((n.get("user") or {}).get("pk")) for n in nodes
              if ((n.get("user") or {}).get("username") or "").lower() == username.lower()]
    owner = max(set(owners), key=owners.count) if owners else None
    posts = [_ig_post(n, owner) for n in nodes if n.get("code")]
    posts.sort(key=lambda p: -(p["at"] or 0))
    return owner, posts


def parse_ig_user(data: Dict) -> Dict:
    user = ((data or {}).get("data") or {}).get("user")
    if not user or user.get("follower_count") is None:
        raise SocialError("Instagram không trả về hồ sơ")
    return {"followers": user.get("follower_count"), "following": user.get("following_count"),
            "posts": user.get("media_count"), "name": user.get("full_name")}


def _ig_graphql(sess: Dict, tokens: Dict, username: str, doc_id: str, variables: Dict) -> Dict:
    status, text = http_get(IG_GRAPHQL, {
        "User-Agent": sess["ua"], "Cookie": sess["cookie"], "Content-Type": "application/x-www-form-urlencoded",
        "X-CSRFToken": sess["csrf"], "X-IG-App-ID": IG_APP_ID, "X-FB-LSD": tokens["lsd"], "X-ASBD-ID": IG_ASBD_ID,
        "Accept": "*/*", "Origin": "https://www.instagram.com", "Referer": IG_PAGE % username,
        "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty",
    }, data={"fb_dtsg": tokens["dtsg"], "lsd": tokens["lsd"], "doc_id": doc_id,
             "variables": json.dumps(variables, separators=(",", ":"))})
    if text.startswith("for (;;);"):  # Instagram's error envelope; never echo the request (it carries the login)
        try:
            err = json.loads(text[9:])
        except ValueError:
            err = {}
        raise IgLoginError("Instagram từ chối yêu cầu (mã %s)" % err.get("error", status))
    try:
        data = json.loads(text)
    except ValueError:
        raise IgLoginError("Instagram không nhận phiên đăng nhập (HTTP %s)" % status)
    if data.get("errors") and not data.get("data"):
        raise SocialError("Instagram đã đổi cách lấy số liệu: %s" % (data["errors"][0].get("message") or "")[:120])
    return data


def fetch_instagram(username: str) -> Dict:
    """Signed in (IG_SESSION): exact followers and the latest posts, asked exactly the way Instagram's website
    asks — 3 requests: the profile page (for the page's request tokens), its posts, then its numbers."""
    sess = ig_session()
    if not sess:
        return fetch_instagram_embed(username)
    status, page = http_get(IG_PAGE % username, {
        "User-Agent": sess["ua"], "Cookie": sess["cookie"], "Accept": "text/html,application/xhtml+xml",
        "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document",
        "Upgrade-Insecure-Requests": "1"})
    dtsg = re.search(r'"DTSGInitialData",\[\],\{"token":"([^"]+)"', page)
    lsd = re.search(r'"LSD",\[\],\{"token":"([^"]+)"', page)
    if status != 200 or not dtsg or not lsd or '"actorID":"0"' in page:
        raise IgLoginError("Instagram không nhận phiên đăng nhập (HTTP %s)" % status)
    tokens = {"dtsg": dtsg.group(1), "lsd": lsd.group(1)}
    owner, posts = parse_ig_posts(
        _ig_graphql(sess, tokens, username, IG_POSTS_DOC, dict(IG_POSTS_VARS, username=username)), username)
    if not owner:
        raise SocialError("Instagram không trả về tài khoản %s" % username)
    out = parse_ig_user(_ig_graphql(sess, tokens, username, IG_PROFILE_DOC, dict(IG_PROFILE_VARS, id=owner)))
    out.update(latest=posts[:5], recent=posts, user_id=owner, source="login")
    return out


def fetch_instagram_embed(username: str) -> Dict:
    out = parse_ig_embed(render(IG_EMBED % username, size="600,1200"))
    out["source"] = "embed"
    return out


# ------------------------------------------------------------------ Apple Music
def parse_apple_chart(page: str) -> Dict:
    """kworb.net's copy of an Apple Music country chart (Top Songs, daily): position, change, artist, title."""
    rows = []
    body = re.search(r"<tbody>(.*?)</tbody>", page, re.S)
    for tr in re.findall(r"<tr>(.*?)</tr>", body.group(1) if body else page, re.S):
        cells = [htmllib.unescape(re.sub(r"<[^>]+>", "", c)).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) < 3 or not cells[0].isdigit():
            continue
        artist, _, title = cells[2].partition(" - ")
        rows.append({"pos": int(cells[0]), "change": cells[1], "artist": artist, "title": title or cells[2]})
    when = re.search(r'<span class="pagetitle">[^|<]*\|\s*([^|<]+?)\s*\|', page)
    return {"updated": when.group(1) if when else None, "rows": rows}


def fetch_apple_chart(country: str) -> Dict:
    status, page = http_get(APPLE_CHART % country, {"Accept": "text/html"})
    if status == 404:
        return {"updated": None, "rows": []}
    if status != 200:
        raise SocialError("kworb trả lỗi HTTP %s" % status)
    return parse_apple_chart(page)
