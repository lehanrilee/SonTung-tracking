"""Defaults: settings, main artist, starting rivals and the Vpop leaderboard pool."""
from __future__ import annotations

MAIN_ARTIST = ("5dfZ5uSmzR7VQK0udbAVpf", "Sơn Tùng M-TP")

DEFAULT_SETTINGS = {
    "main_artist_id": MAIN_ARTIST[0],
    "refresh_minutes": 15,          # how often Spotify is checked
    "pool_refresh_hours": 24,       # full re-count for leaderboard-only artists
    "viberate_refresh_hours": 6,
    "milestone_step": 10_000_000,   # alert every +10M total streams
    "song_milestone_step": 10_000_000,
    "new_song_step": 1_000_000,     # pinned / new songs under 10M: alert every +1M
    "target": 1_000_000_000,        # the 1B journey
    "danger_gap": 30_000_000,       # gap <= 30M      -> NGUY HIỂM
    "potential_gap": 100_000_000,   # 30M < gap <= 100M -> TIỀM NĂNG NGUY HIỂM, > 100M -> CHƯA CÓ VẤN ĐỀ
    "compare_basis": "total",       # total (incl. features) | lead
    "auto_rival_top": 10,           # Top N Vpop by streams automatically become rivals
    "ml_peaks": {},                 # manual all-time ML peaks: {artist_id: {value, date, source}}
    "rival_milestones": False,
    "youtube": {                    # the main artist's official channel; add/hide: video links or IDs
        "channel": "UClyA28-01x4z60eWQ2kiNbA",
        "add": [],
        "hide": [],
    },
    "yt_milestone_step": 10_000_000,  # every +10M views of a music video
    "social": {                     # the main artist's accounts (Social tab); empty = not tracked
        "facebook": "MTP.Fan",
        "instagram": "sontungmtp",
        "tiktok": "capyboiii_7",
        "x": "sontungmtp777",
        "threads": "sontungmtp",
    },
    # Hashtags (events…) the TikTok tab always looks under and channels it always follows; it finds others alone.
    "tiktok": {"listen": [], "accounts": []},
    "yt_new_step": 1_000_000,       # new / pinned music videos under 10M views: every +1M
    "yt_subs_step": 1_000_000,      # subscribers: 12M, 13M…
    "yt_total_step": 100_000_000,   # total channel views without Shorts: every +100M
    "notify_macos": True,
    "notify_sound": True,
    "telegram_token": "",
    "telegram_chat_id": "",
    "discord_webhook": "",
    "upcoming": {
        "title": "SUPERCAR",
        "release_at": "2026-12-03T20:00:00+07:00",
        "track_id": None,
    },
}

# Starting rivals (editable in the app).
DEFAULT_RIVALS = [
    ("5HZtdKfC4xU0wvhEyYDWiY", "HIEUTHUHAI"),
    ("57g2v7gJZepcwsuwssIfZs", "Vũ."),
    ("5jTFNkoZebPnX90CbB3F2A", "MONO"),
    ("1LEtM3AleYg1xabW6CRkpi", "Đen"),
    ("1zSv9qZANOWB4HRE8sxeTL", "RPT MCK"),
    ("5xY6E5PMZNtz9jDvxTRiGI", "Dangrangto"),
    ("7Cp2hGcriAaDUAWpXnSEwm", "buitruonglinh"),
    ("3KJopZ2uUclqEtLxQg0FNn", "Jack - J97"),
]

# Leaderboard candidates for "Top 5 Vpop" (users can add more in the app).
VPOP_POOL = DEFAULT_RIVALS + [
    ("3diftVOq7aEIebXKkC34oR", "tlinh"),
    ("6OzE2OdvV2tGAxSBsBuZ74", "Hoàng Dũng"),
    ("6TITnFVRcl0AcZ4syE7Toe", "Low G"),
    ("5M3ffmRiOX9Q8Y4jNeR5wu", "Wren Evans"),
    ("4KPyQxL1zqEiBcTwW6c9HE", "Dương Domic"),
    ("6d0dLenjy5CnR5ZMn2agiV", "GREY D"),
    ("3BWBxpXDxofgji3RKZPIz8", "Hoà Minzy"),
    ("2aQnC3DbZB9GbauvhAw7ve", "AMEE"),
    ("5fa13NJjmn2uQ3dxZDi2Ge", "Bích Phương"),
    ("0r63ReVRjxrS4ATbLrdcrL", "Hoàng Thùy Linh"),
    ("0aNyWetkjBvIdZvJY00yEa", "Phan Mạnh Quỳnh"),
    ("0ZbgKh0FgPYeFP38nVaEGp", "Obito"),
    ("4grjJqg7iwQ8RKHs8d9Snh", "Andree Right Hand"),
    ("2NRcG7E1j2sSi8vnUzCcpi", "Quân A.P"),
    ("1L1VfizWn4DkFt602yD80U", "ERIK"),
    ("0V2DfUrZvBuUReS1LFo5ZI", "Ngọt"),
    ("2xK6qcvfXuFFbU0NL95aeo", "Thịnh Suy"),
    ("6NF9Oa4ThQWCj6mogFSrVD", "W/N"),
    ("0dBcEvEklr1jx4uZuhFX5e", "Ronboogz"),
    ("4fg8aMZ23d2bxKz7r2vt9v", "Negav"),
    ("0slOzRzTQb1RBBVJbvRITP", "Quang Hùng MasterD"),
    ("1n9JKdEdLxrbgJiqz1WZFJ", "Tăng Duy Tân"),
    # seed v2: Viberate top 10 + more names for the Vpop records boards
    ("1MhkIGTycLTXCgjfr1v5s5", "Khoai Lang Thang"),
    ("1BcjfrXV4Oe3fK0c8dnxFF", "Phương Mỹ Chi"),
    ("6CGGvCBHWqQ4HXtn5aLhbh", "SOOBIN"),
    ("5FWPIKz9czXWaiNtw45KQs", "Đức Phúc"),
    ("0IdAjS2LRieBR3gzoazdAw", "MIN"),
    ("7yquVKfxBuNFJbG9cy2R8A", "Vũ Cát Tường"),
    ("2xvW7dgL1640K8exTcRMS4", "Chillies"),
    ("2j3AXmye1FJXoGOXr6tufj", "Cá Hồi Hoang"),
    ("1OIYKbmhG0RxPXvVPNj3NN", "Madihu"),
    ("1y28JlO6rDMUB5rkcA4RAh", "52Hz"),
    ("63SNH9m8M034lCGELVC1dm", "Văn Mai Hương"),
    ("1CWwyDPjCowRTO4p6A7r6g", "Mỹ Tâm"),
    ("3FwYnbtGNt8hJfjNuOfpeG", "Hà Anh Tuấn"),
    ("0qkGQFUrj8ERPAZcdpa79j", "Phúc Du"),
    ("1pKPrziZw7C4GvOlBIXqP5", "CAPTAIN BOY"),
    ("1Jmkhzve9TuXHUUWGmpANw", "Wxrdie"),
    ("40JnMfFlpwqBnWitkL96g4", "Isaac"),
    ("5lAfakPZgxFKgiJD6xAF1G", "Orange"),
    ("2nSO7JYDbJrYbJmP39qUzj", "Binz"),
    ("1W2pigH6UYwuTuFbwoSfVZ", "RHYDER"),
    ("5ulyphh5uJrH4Gb1JpSMkV", "HURRYKNG"),
    ("13c4ijEkXNvEFoxGxwp5Su", "Pháp Kiều"),
    ("51wGpVg4Z3lv1IjuZAQjXn", "Juky San"),
    ("3E6LGptA8lBEXPHAQCE3vr", "Kai Đinh"),
    # seed v4: artists with big historical monthly-listener peaks
    ("3rjcQ5VIWCN4q7UFetzdeO", "JustaTee"),
    ("5Kh0ta0UY4uJ4g2CIdq9V9", "Phương Ly"),
]
SEED_VERSION = 4

# "Peak 24h stream" days of records set before the app read Spotify's Vietnam daily chart, looked up once on
# Spotify Charts (Top Songs Vietnam, daily); used only while kworb still reports exactly that peak.
VN_PEAK_DATES = {
    "31VNCmwspR7nVJ6kruUuJt": ("2024-06-10", 689902),  # Sơn Tùng M-TP - Đừng Làm Trái Tim Anh Đau
    "6HGOxrNik4iPurqStawTFQ": ("2023-05-05", 455604),  # Sơn Tùng M-TP - MAKING MY WAY
    "3OVMe3H6iAxbLF8iD2UYrw": ("2024-03-08", 432060),  # Sơn Tùng M-TP - Chúng Ta Của Tương Lai
    "6ELX356o21U28T73ZxruUj": ("2026-07-03", 391108),  # Hngle - Tìm Em
    "7326q9PcJDcKuAFcrSkN0t": ("2026-05-29", 387744),  # Sơn Tùng M-TP - Come My Way
    "4qYfRfSxsmhJ1WMaywtLyI": ("2023-11-02", 355680),  # Wren Evans - Từng Quen
    "0oSc7X1uRQGuEqNRtXEeQL": ("2025-02-09", 347143),  # ERIK - Dù Cho Tận Thế
    "3CmacJj7VC4W6daC8BWd0h": ("2024-12-22", 334762),  # Dương Domic - Mất Kết Nối
}

RIVAL_COLORS = ["#f5f5f5", "#ffb020", "#3ec7ff", "#a78bfa", "#34d399", "#f472b6", "#facc15", "#60a5fa",
                "#fb923c", "#2dd4bf", "#c084fc", "#94a3b8"]
MAIN_COLOR = "#ff1f3d"

# Best place of a release's MV on YouTube's trending lists (kworb), per country. The app only keeps this by itself
# since 29/12/2026; SUPERCAR's was read back from the versions of this website published from 3/12 to 18/12/2026.
RECAP_TRENDING = {"KIvToUOc2Tc": {
    "overall": {"vn": 1, "jp": 1, "de": 1, "au": 1, "ca": 7, "tw": 7, "uk": 10, "kr": 13, "us": 16, "ru": 18, "fi": 22,
                "fr": 34, "sg": 39},
    "music": {"vn": 1, "au": 7, "fi": 13, "sg": 20, "tw": 21, "ca": 25, "de": 27, "jp": 28},
    "most": 13}}  # countries at the same time
