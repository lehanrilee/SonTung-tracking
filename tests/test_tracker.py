import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import analytics, mmv, viberate  # noqa: E402
from tracker.catalog import build_catalog, role_of  # noqa: E402
from tracker.db import DB  # noqa: E402
from tracker.engine import Engine  # noqa: E402
from tracker.seeds import DEFAULT_SETTINGS  # noqa: E402
from tracker.util import parse_spotify_ref  # noqa: E402

ME, OTHER = "A" * 22, "B" * 22


def track(tid, name, pc, *artists):
    return {"id": tid, "name": name, "playcount": pc, "artists": [{"id": a, "name": a} for a in artists]}


class CatalogTest(unittest.TestCase):
    def test_role(self):
        self.assertEqual(role_of(ME, [{"id": ME}]), "solo")
        self.assertEqual(role_of(ME, [{"id": ME}, {"id": OTHER}]), "lead")
        self.assertEqual(role_of(ME, [{"id": OTHER}, {"id": ME}]), "feature")
        self.assertIsNone(role_of(ME, [{"id": OTHER}]))

    def test_same_recording_on_two_releases_counts_once(self):
        single = ({"id": "s1", "date": "2017-01-01"}, [track("t1", "Lạc Trôi", 100, ME)])
        album = ({"id": "a1", "date": "2022-01-01"}, [track("t2", "Lạc trôi ", 100, ME), track("t3", "Intro", 5, ME)])
        feat = ({"id": "x1", "date": "2020-01-01", "appears_on": True}, [track("t4", "Collab", 40, OTHER, ME)])
        unrelated = ({"id": "x2"}, [track("t5", "Not mine", 999, OTHER)])
        recs, tot = build_catalog(ME, [single, album, feat, unrelated])
        self.assertEqual(tot, {"total": 145, "lead": 105, "solo": 105, "feature": 40, "tracks": 3})
        lac = next(r for r in recs if r["name"] == "Lạc Trôi")
        self.assertEqual(lac["id"], "t1")  # earliest original release wins
        self.assertEqual(lac["aliases"], ["t2"])

    def test_known_id_keeps_history_continuous(self):
        rels = [({"id": "s1", "date": "2017-01-01"}, [track("t1", "Song", 10, ME)]),
                ({"id": "a1", "date": "2022-01-01"}, [track("t2", "Song", 10, ME)])]
        recs, _ = build_catalog(ME, rels, known_ids=["t2"])
        self.assertEqual(recs[0]["id"], "t2")

    def test_copy_read_while_spotify_updates_counts_once(self):
        """3/12: during Spotify's update (after the Wrapped pause) the album copy still showed yesterday's count,
        so single and album were counted twice. Same title and length, counts that close: one recording, newest
        count. A different version (other length) or a separately counted release (far count) stays apart."""
        def song(tid, pc, ms, name="Bước Qua Mùa Cô Đơn"):
            return dict(track(tid, name, pc, ME), duration_ms=ms)
        single = ({"id": "s1", "date": "2020-12-10"}, [song("t1", 56_880_306, 278_823)])
        album = ({"id": "a1", "date": "2022-09-09"}, [song("t2", 56_849_508, 278_823),
                                                      song("t3", 56_849_000, 301_000),       # another version
                                                      song("t4", 13_371_443, 225_830, "Em"),
                                                      song("t5", 4_852_262, 225_830, "Em")])  # counted apart
        recs, tot = build_catalog(ME, [single, album])
        self.assertEqual(sorted((r["id"], r["playcount"], r["aliases"]) for r in recs),
                         [("t1", 56_880_306, ["t2"]), ("t3", 56_849_000, []), ("t4", 13_371_443, []),
                          ("t5", 4_852_262, [])])
        self.assertEqual(tot["total"], 56_880_306 + 56_849_000 + 13_371_443 + 4_852_262)

    def test_versions_sharing_one_count_count_once(self):
        """AMEE's "hai mươi hai (22)" / "hai mươi hai (22) [feat. AMEE]": Spotify gives linked versions one shared
        count, so the very same count means one song. A remix with its own count stays apart."""
        rels = [({"id": "s1", "date": "2022-05-25"}, [track("t1", "hai mươi hai (22)", 20_545_289, OTHER, ME),
                                                      track("t2", "Chạy Ngay Đi", 17_300_000, ME)]),
                ({"id": "a1", "date": "2022-05-31"}, [track("t3", "hai mươi hai (22) [feat. AMEE]", 20_545_289, OTHER, ME),
                                                      track("t4", "Chạy Ngay Đi - Onionn Remix", 29_200_000, ME),
                                                      track("t5", "Anh Đánh Rơi! - From \"Phim\"", 36_238_700, ME)]),
                ({"id": "s2", "date": "2019-07-15"}, [track("t6", "Anh Đánh Rơi", 36_238_700, ME)])]
        recs, tot = build_catalog(ME, rels)
        self.assertEqual(sorted((r["id"], r["aliases"]) for r in recs),
                         [("t1", ["t3"]), ("t2", []), ("t4", []), ("t6", ["t5"])])
        self.assertEqual(tot["total"], 20_545_289 + 17_300_000 + 29_200_000 + 36_238_700)


class AnalyticsTest(unittest.TestCase):
    def test_zones(self):
        f = lambda gap: analytics.classify_gap(gap, 30_000_000, 100_000_000)
        self.assertEqual(f(-1), "overtaken")
        self.assertEqual(f(27_470_292), "danger")
        self.assertEqual(f(30_000_000), "danger")
        self.assertEqual(f(52_000_000), "potential")
        self.assertEqual(f(100_000_001), "safe")
        self.assertIsNone(f(None))

    def test_ten_million_milestones(self):
        step = 10_000_000
        self.assertEqual(analytics.crossed_milestones(965_338_200, 970_000_001, step), [970_000_000])
        self.assertEqual(analytics.crossed_milestones(869_000_000, 891_000_000, step), [870_000_000, 880_000_000, 890_000_000])
        self.assertEqual(analytics.crossed_milestones(970_000_000, 970_000_000, step), [])
        self.assertEqual(analytics.next_milestone(965_338_200, step), 970_000_000)

    def test_daily_rate_ignores_first_observation_time(self):
        day = analytics.DAY
        pts = [(1000, 100, "initial"), (1000 + day, 1100, "change"), (1000 + 2 * day, 2300, "change")]
        self.assertAlmostEqual(analytics.daily_rate(pts), 1200)
        self.assertEqual(analytics.last_change(pts), (1200, 1000 + 2 * day, 1000 + day))
        self.assertIsNone(analytics.daily_rate([(1000, 5, "initial")]))

    def test_overtake_needs_rival_to_be_faster(self):
        self.assertAlmostEqual(analytics.overtake_days(1000, 500, 600), 10)
        self.assertIsNone(analytics.overtake_days(1000, 600, 500))


class ParserTest(unittest.TestCase):
    def test_spotify_links(self):
        self.assertEqual(parse_spotify_ref("https://open.spotify.com/intl-vi/track/1J3SmWwlYAG68LGKr86MVH?si=x"),
                         ("track", "1J3SmWwlYAG68LGKr86MVH"))
        self.assertEqual(parse_spotify_ref("spotify:artist:5dfZ5uSmzR7VQK0udbAVpf"),
                         ("artist", "5dfZ5uSmzR7VQK0udbAVpf"))
        self.assertEqual(parse_spotify_ref("hello"), (None, None))

    def test_viberate_chart(self):
        html = ('<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"data":{"updated_at":"x",'
                '"data":[{"name":"SON TUNG M-TP","slug":"son-tung-m-tp","images":["i.jpg"],'
                '"genres":[{"name":"Pop"}],"metric":{"value":2336160}}]}}}}</script>')
        chart = viberate.parse_chart(html)
        self.assertEqual(chart["rows"][0]["popularity"], 2336160)
        self.assertEqual(viberate.guess_spotify_id("SON TUNG M-TP", {"Sơn Tùng M-TP": "id1"}), "id1")

    def test_sea_public_metrics(self):
        profile = '<p class="artist-summary">LISA is a Pop artist with 18.8M Spotify monthly listeners and 17.4M Spotify followers as of <time datetime="2026-12-27">December 27, 2026</time>.</p>'
        self.assertEqual(viberate.parse_profile_followers(profile), {"followers": "17.4M", "followers_date": "2026-12-27"})
        self.assertEqual(viberate.parse_profile_followers("<p>30M TikTok followers</p>"), {})
        kworb = 'Last updated: 2026/12/27<table><tr><td>Streams</td><td>5,975,340,939</td><td>5,197,841,358</td></tr></table>'
        self.assertEqual(viberate.parse_kworb_streams(kworb), {"streams": 5975340939, "streams_date": "2026-12-27"})
        self.assertEqual(viberate.parse_kworb_streams("<tr><td>Daily</td><td>999</td></tr>"), {})

    def test_mmv_history(self):
        raw = r"[{\u0022date\u0022:\u00222026-10-31\u0022,\u0022listeners\u0022:1877934}]"
        html = "x-effect=\"if (showListenersModal) initChart(JSON.parse('" + raw + "'))\""
        hist = mmv.parse_history(html)
        self.assertEqual(len(hist["ml"]), 1)
        self.assertEqual(hist["ml"][0][1], 1877934)


class AutoRivalsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(os.path.join(self.tmp.name, "t.db"))
        self.engine = Engine(self.db, sp=None, notifier=None, settings=lambda: dict(DEFAULT_SETTINGS))

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def add(self, aid, total, role="pool", **kw):
        self.db.upsert_artist(aid, name=aid, role=role, in_pool=1, total=total, **kw)

    def test_rivals_follow_latest_top_n(self):
        s = dict(DEFAULT_SETTINGS, auto_rival_top=2)
        self.add("main", 965_000_000, role="main")
        self.add("old", 120_000_000, role="rival", auto=1)   # seeded rival that is no longer top 2
        self.add("mine", 50_000_000, role="rival", auto=0)   # added by the user: always kept
        self.add("p1", 840_000_000)
        self.add("p2", 727_000_000)
        self.add("near", 940_000_000, dismissed=1)           # removed by the user: never re-added
        self.engine._auto_rivals(s, "total", self.db.artist("main"))
        roles = {a["id"]: a["role"] for a in self.db.artists()}
        self.assertEqual(roles["p1"], "rival")
        self.assertEqual(roles["p2"], "rival")
        self.assertEqual(roles["old"], "pool")
        self.assertEqual(roles["mine"], "rival")
        self.assertEqual(roles["near"], "pool")

    def test_anyone_within_potential_gap_is_a_rival(self):
        s = dict(DEFAULT_SETTINGS, auto_rival_top=0)
        self.add("main", 965_000_000, role="main")
        self.add("close", 900_000_000)
        self.add("far", 500_000_000)
        self.engine._auto_rivals(s, "total", self.db.artist("main"))
        self.assertEqual(self.db.artist("close")["role"], "rival")
        self.assertEqual(self.db.artist("far")["role"], "pool")


class PublicSiteTest(unittest.TestCase):
    """The public website must stay neutral: nothing about rivals, zones or gaps."""

    def setUp(self):
        from tracker.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)
        self.main = self.app.settings()["main_artist_id"]

    def tearDown(self):
        self.app.db.conn.close()
        self.tmp.cleanup()

    def test_sea_viberate_ranking(self):
        from unittest.mock import patch
        db = self.app.db
        rows = [{"rank": i, "slug": "vn%d" % i, "name": "VN%d" % i, "popularity": 100 - i}
                for i in range(1, 11)]
        rows[0]["slug"] = "son-tung-m-tp"
        db.save_viberate(200000, rows)

        def chart(country):
            return {"url": country, "rows": [{"name": country, "slug": country,
                                               "popularity": 101 if country == "thailand" else 2}]}

        check = self.app.engine._check_viberate_sea
        with patch("tracker.engine.time.sleep"), patch("tracker.engine.now", return_value=200001), \
                patch.object(viberate, "sea_spotify_stats", return_value={"followers": "1M"}) as stats, \
                patch.object(viberate, "country_chart", side_effect=chart) as fetch:
            check({}, False)
            check({}, False)
            self.assertEqual(fetch.call_count, 10)  # Vietnam reused, second check cached
            self.assertEqual(stats.call_count, 10)
            data = self.app.viberate({}, {})
            sea = data["sea"]
            self.assertEqual((len(sea["rows"]), len(sea["sources"]), sea["missing"]), (10, 11, []))
            self.assertEqual(sea["rows"][0]["country"], "Thái Lan")
            self.assertEqual(sea["rows"][0]["followers"], "1M")
            self.assertTrue(sea["rows"][1]["is_main"])
            self.assertEqual(data["rows"][0]["rank"], 1)
            fetch.side_effect = viberate.ViberateError("offline")
            check({}, True)
            stale = self.app.viberate({}, {})["sea"]
            self.assertEqual(stale["rows"], sea["rows"])
            self.assertEqual(len(stale["unavailable"]), 10)

    def test_sea_viberate_partial_and_duplicate(self):
        row = {"name": "A", "slug": "a", "popularity": 101}
        chart = {"rows": [row], "url": "test"}
        sea = viberate.sea_chart({"vietnam": chart, "singapore": chart},
                                {"rows": [dict(row, popularity=103)]})
        self.assertEqual(len(sea["rows"]), 1)
        self.assertEqual(sea["rows"][0]["delta"], -2)
        self.assertEqual(len(sea["missing"]), 9)

    def test_youtube_history_uses_the_same_non_shorts_total_as_the_card(self):
        db = self.app.db
        entity = "yc:" + self.app.settings()["youtube"]["channel"]
        t = 1798736399
        db.set_setting("yt_state", {"checked_at": t + 86400, "channel": {"views": 5000}})
        db.record(entity, "views", 3000, t)
        db.record(entity, "views", 3200, t + 86400)
        db.record("y:other", "views", 999, t)
        ch = self.app.youtube({}, {})["channel"]
        self.assertEqual((ch["total"], ch["total_gain_24h"], ch["views_all"]), (3200, 200, 5000))
        self.assertEqual([r["total"] for r in ch["daily_views"]], [3000, 3200])

    def test_only_main_artist_alerts_are_public(self):
        from tracker.publish import public_alerts
        db, other = self.app.db, "5HZtdKfC4xU0wvhEyYDWiY"
        db.upsert_track("T" * 22, name="Mine", artists=[{"id": self.main}])
        db.upsert_track("U" * 22, name="Theirs", artists=[{"id": other}])
        db.add_alert("milestone", "success", "main 970M", artist_id=self.main)
        db.add_alert("song_milestone", "success", "main song", track_id="T" * 22)
        db.add_alert("zone", "danger", "rival close", artist_id=other)
        db.add_alert("milestone", "success", "rival milestone", artist_id=other)
        db.add_alert("song_milestone", "success", "rival song", track_id="U" * 22)
        self.assertEqual([a["title"] for a in public_alerts(self.app, 10)], ["main song", "main 970M"])

    def test_neutral_view_drops_rival_fields(self):
        from tracker.publish import neutral
        view = {"id": "x", "role": "rival", "auto": 1, "zone": "danger", "gap": 5, "overtake_at": 1, "total": 9}
        self.assertEqual(neutral(view, self.main), {"id": "x", "role": "artist", "total": 9})

    def test_config_is_applied_once(self):
        from tracker import config
        rival = "5HZtdKfC4xU0wvhEyYDWiY"
        cfg = {"settings": {"milestone_step": 5_000_000, "unknown": 1},
               "ml_peaks": {"https://open.spotify.com/artist/%s" % self.main: {"value": "2.485.000", "when": "06/2026"}},
               "hide_rivals": [rival]}
        self.assertTrue(config.apply(self.app, cfg))
        s = self.app.settings()
        self.assertEqual(s["milestone_step"], 5_000_000)
        self.assertEqual(s["ml_peaks"][self.main]["value"], 2_485_000)
        top = self.app.records({}, {})["ml_peak"][0]
        self.assertEqual((top["artist_id"], top["value"], top["when"]), (self.main, 2_485_000, "06/2026"))
        self.assertEqual(self.app.db.artist(rival)["dismissed"], 1)
        self.assertEqual(config.apply(self.app, cfg), [])


class VaultTest(unittest.TestCase):
    def test_round_trip_and_wrong_key(self):
        from tracker import vault
        key = vault.new_key()
        data = {"rivals": [{"name": "Tên có dấu", "gap": 27_470_292}], "big": "x" * 40000}
        box = vault.seal(data, key)
        self.assertNotIn("27470292", box["data"])
        self.assertEqual(vault.unseal(box, key), data)
        with self.assertRaises(ValueError):
            vault.unseal(box, vault.new_key())

    def test_database_file_is_unreadable_without_the_key(self):
        from tracker import vault
        key = vault.new_key()
        db = b"SQLite format 3\x00" + "NGUY HIỂM: HIEUTHUHAI".encode() * 3000
        blob = vault.seal_bytes(db, key)
        self.assertNotIn(b"HIEUTHUHAI", blob)
        self.assertEqual(vault.unseal_bytes(blob, key), db)
        with self.assertRaises(ValueError):
            vault.unseal_bytes(blob, vault.new_key())
        with self.assertRaises(ValueError):
            vault.unseal_bytes(db, key)  # an old, unencrypted copy is never mistaken for encrypted data


class YouTubeParsingTest(unittest.TestCase):
    def test_counts_dates_and_links(self):
        from tracker import youtube as yt
        self.assertEqual(yt.parse_count("44.388.843 Aufrufe"), (44388843, True))
        self.assertEqual(yt.parse_count("2963"), (2963, True))
        self.assertEqual(yt.parse_count("1,2\xa0Mio."), (1200000, False))
        self.assertEqual(yt.parse_count("11,9 Mio. Abonnenten"), (11900000, False))
        self.assertEqual(yt.parse_date("Premiere am 28.05.2026"), "2026-05-28")
        self.assertEqual(yt.parse_duration("1:05:06"), 3906)
        self.assertEqual(yt.video_id("https://youtu.be/FN7ALfpGxiI?si=x"), "FN7ALfpGxiI")
        self.assertEqual(yt.video_id("https://www.youtube.com/watch?v=knW7-x7Y7RE&t=5"), "knW7-x7Y7RE")

    def test_only_music_videos_are_tracked(self):
        from tracker.youtube import classify, song_keys, song_name
        songs = song_keys(["Nắng Ấm Xa Dần", "MAKING MY WAY", "Lạc Trôi - Triple D Remix"])
        mv = lambda title, secs=240: classify(title, secs, songs)
        self.assertEqual(mv("SON TUNG M-TP | MAKING MY WAY | OFFICIAL VISUALIZER"), "visualizer")
        self.assertEqual(mv("SƠN TÙNG M-TP x TYGA | COME MY WAY | OFFICIAL MUSIC VIDEO"), "mv")
        self.assertEqual(mv("Nắng Ấm Xa Dần - Sơn Tùng M-TP"), "mv")  # old MV, recognised by the song name
        self.assertEqual(mv("LẠC TRÔI | PIANO VERSION | SƠN TÙNG M-TP"), "version")
        for other in ("SON TUNG M-TP | SUPERCAR | OFFICIAL TEASER", "COME MY WAY | BEHIND THE SCENES",
                      "SƠN TÙNG M-TP | HÃY TRAO CHO ANH | MV MAKING", "Buông Đôi Tay Nhau Ra | Stage Version",
                      "Âm Thầm Bên Em | LIVE STREAMING | BẢN CHÍNH THỨC", "Sơn Tùng M-TP Về Thăm Thái Bình"):
            self.assertIsNone(mv(other), other)
        self.assertIsNone(mv("M-TP | Tuyển tập các ca khúc Sơn Tùng", 9000))
        self.assertEqual(song_name("SON TUNG M-TP | COME MY WAY (softer version) | OFFICIAL MUSIC VIDEO", songs),
                         "Come My Way (softer version)")
        self.assertEqual(song_name("SƠN TÙNG M-TP | HÃY TRAO CHO ANH ft. Snoop Dogg | Official MV", songs),
                         "Hãy Trao Cho Anh ft. Snoop Dogg")
        self.assertEqual(song_name("SON TUNG M-TP | SUPERCAR | OFFICIAL MUSIC VIDEO", songs, ["SUPERCAR"]), "SUPERCAR")

    def test_official_api_errors_never_reveal_the_key(self):
        from unittest import mock
        from tracker import youtube as yt
        key = "AIzaSyTESTKEY-not-real-123456789012345"
        body = ('{"error": {"message": "API key %s in project 123456789012 is invalid", '
                '"errors": [{"reason": "keyInvalid"}]}}' % key)
        with mock.patch.object(yt, "_request", return_value=(400, body)):
            with self.assertRaises(yt.YouTubeError) as ctx:
                yt.YouTubeClient(api_key=key).api_stats(["FN7ALfpGxiI"])
        self.assertNotIn(key, str(ctx.exception))
        self.assertNotIn("123456789012", str(ctx.exception))


class FakeYouTube:
    api_key = None

    def __init__(self):
        self.subs, self.views = 11_900_000, {"mv1": 9_990_000, "bts": 500_000, "old": 300_000}

    def channel(self, ch):
        return {"id": ch, "title": "Kênh", "subs": self.subs, "subs_text": "x", "views": 1, "videos": 3}

    def uploads(self, ch, tab="videos", max_pages=None):
        if tab == "live":
            return [{"id": "old", "title": "LIVESTREAM | HỌP BÁO", "duration_s": 5000, "thumb": None, "tab": "live"}]
        return [{"id": "mv1", "title": "SON TUNG M-TP | SUPERCAR | OFFICIAL MUSIC VIDEO", "duration_s": 240,
                 "thumb": None, "tab": "videos"},
                {"id": "bts", "title": "SUPERCAR | BEHIND THE SCENES", "duration_s": 600, "thumb": None, "tab": "videos"}]

    def video(self, vid):
        return {"id": vid, "available": True, "title": vid, "channel_id": "UC", "published": None,
                "views": self.views[vid], "likes": 7, "comments": 1_000_000 if vid == "mv1" else 3,
                "comments_exact": vid != "mv1", "live": False, "upcoming": False}

    def api_stats(self, ids):
        return {"mv1": {"views": 1, "likes": 1, "comments": 1_000_270}}

    def posted(self, ch):
        return {"mv1": 1796302800, "short": 1796400000}


class YouTubeTrackingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(os.path.join(self.tmp.name, "t.db"))

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_daily_channel_views_use_vietnam_dates_and_actual_closing_totals(self):
        # 31 December 2026 at 23:59:59 in Vietnam. No interpolated midnight estimates.
        t = 1798736399
        points = [(t - 3600, 100, "initial"), (t, 110, "change"), (t + 1, 117, "change"),
                  (t + 86400, 130, "change"), (t + 2 * 86400, 145, "change"),
                  (t + 3 * 86400, 168, "change"), (t + 3 * 86400 + 1, 171, "change")]
        rows = analytics.daily_channel_views(points, points[-1][0])
        self.assertEqual([r["date"] for r in rows], ["2026-12-31", "2027-01-01", "2027-01-02",
                                                     "2027-01-03", "2027-01-04"])
        self.assertEqual([r["gain"] for r in rows], [10, 20, 15, 23, 3])
        self.assertEqual([r["diff"] for r in rows], [None, None, -5, 8, None])
        self.assertEqual((rows[1]["at"], rows[1]["total"]), (t + 86400, 130))
        self.assertTrue(rows[0]["partial"])
        self.assertTrue(rows[-1]["provisional"])

    def test_daily_channel_views_keep_gaps_and_corrections(self):
        t = 1798736399
        self.assertEqual(analytics.daily_channel_views([], None), [])
        points = [(t, 100, "initial"), (t + 2 * 86400, 200, "change"),
                  (t + 3 * 86400, 199, "change"), (t + 4 * 86400, 199, "change")]
        rows = analytics.daily_channel_views(points, t + 5 * 86400)
        self.assertEqual([r["total"] for r in rows], [100, None, 200, 199, 199, None])
        self.assertEqual([r["gain"] for r in rows], [None, None, None, -1, 0, None])
        self.assertEqual([r["diff"] for r in rows], [None, None, None, None, 1, None])

    def test_music_videos_totals_and_milestones(self):
        class Notes:
            def __init__(self):
                self.titles = []

            def alert(self, kind, level, title, *a, **k):
                self.titles.append((kind, title))

            def broadcast(self, *a):
                pass

        yt, notes = FakeYouTube(), Notes()
        yt.api_key = "k"
        s = dict(DEFAULT_SETTINGS, upcoming={"title": "SUPERCAR"})
        from types import SimpleNamespace
        engine = Engine(self.db, sp=SimpleNamespace(request_count=0), notifier=notes, settings=lambda: s, yt=yt)
        engine._check_youtube(s, False)
        rows = {r["id"]: r for r in self.db.yt_videos()}
        self.assertEqual(rows["mv1"]["kind"], "mv")
        self.assertIsNone(rows["bts"]["kind"])
        self.assertEqual(rows["mv1"]["comments"], 1_000_270)  # "1 Mio." on the page, exact from the API
        self.assertTrue(rows["mv1"]["pinned"])                # the upcoming release gets dense history
        self.assertEqual(self.db.points("yc:UClyA28-01x4z60eWQ2kiNbA", "views")[-1][1], 10_790_000)
        yt.subs, yt.views["mv1"] = 12_000_000, 10_000_001
        engine._check_youtube(s, False)
        kinds = [k for k, _ in notes.titles]
        self.assertIn("yt_subs", kinds)       # 12M subscribers
        self.assertIn("yt_milestone", kinds)  # 10M views of the MV
        self.assertIn("yt_release", kinds)
        self.assertNotIn("yt_new", kinds)     # first look at the channel: nothing is "new"


class FakeSpotify:
    """Catalogue whose listing depends on where the request comes from."""

    def __init__(self, albums):
        self.albums = albums  # album id -> tracks; a missing album fails to load
        self.dates = {}       # album id -> release date
        self.listing = []

    def artist_releases(self, artist_id, include_appears_on=False):
        return [{"id": i, "name": i, "type": "SINGLE", "date": self.dates.get(i, "2020-01-01"), "appears_on": False}
                for i in self.listing]

    def album_tracks(self, album_id):
        from tracker.spotify import SpotifyError
        if album_id not in self.albums:
            raise SpotifyError("gone")
        return {"id": album_id, "name": album_id, "type": "SINGLE"}, self.albums[album_id]


class RegionCatalogTest(unittest.TestCase):
    """Spotify lists a different catalogue per country: totals must not jump between them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(os.path.join(self.tmp.name, "t.db"))

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_release_listed_in_another_country_keeps_counting(self):
        sp = FakeSpotify({"vn": [track("t1", "Song A", 1000, ME)], "us": [track("t2", "Song B", 500, ME)]})
        engine = Engine(self.db, sp=sp, notifier=None, settings=lambda: dict(DEFAULT_SETTINGS))
        self.db.upsert_artist(ME, name="me", role="pool", in_pool=1)
        scan = lambda: engine.scan_artist(self.db.artist(ME), dict(DEFAULT_SETTINGS), "sig", store_tracks=False)
        sp.listing = ["vn"]
        scan()
        sp.listing = ["us"]
        scan()
        self.assertEqual(self.db.artist(ME)["total"], 1500)
        self.assertEqual([p[1] for p in self.db.points("a:" + ME, "total")], [1000, 1500])
        del sp.albums["vn"]  # gone everywhere: dropped after three failed loads
        for _ in range(3):
            scan()
        self.assertEqual(self.db.artist(ME)["total"], 500)
        self.assertEqual([r["id"] for r in self.db.known_releases(ME)], ["us"])

    def test_only_fresh_songs_are_announced_as_new(self):
        from datetime import date

        class Notes:
            kinds = []

            def alert(self, kind, *a, **k):
                self.kinds.append(kind)

        sp, notes = FakeSpotify({"a": [track("t1", "Old", 10, ME)]}), Notes()
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming={})
        engine = Engine(self.db, sp=sp, notifier=notes, settings=lambda: s)
        self.db.upsert_artist(ME, name="me", role="main", in_pool=1)
        scan = lambda: engine.scan_artist(self.db.artist(ME), s, "sig", store_tracks=True)
        sp.listing = ["a"]
        scan()
        sp.albums.update(b=[track("t2", "Old song listed abroad", 5, ME)], c=[track("t3", "Brand new", 1, ME)])
        sp.dates["c"] = date.today().isoformat()
        sp.listing = ["a", "b", "c"]
        scan()
        self.assertEqual(notes.kinds, ["new_song"])

    def test_big_rise_waits_for_a_second_count(self):
        """3/12: a count read while Spotify was updating jumped ~100M and set off milestone alerts. A rise of
        over 2% (and 5M) in one count is now held back, without alerts, until the next count confirms it."""
        class Notes:
            kinds = []

            def alert(self, kind, *a, **k):
                self.kinds.append(kind)

        sp, notes = FakeSpotify({"a": [track("t1", "Hit", 968_000_000, ME)]}), Notes()
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming={})
        engine = Engine(self.db, sp=sp, notifier=notes, settings=lambda: s)
        self.db.upsert_artist(ME, name="me", role="main", in_pool=1)
        scan = lambda: engine.scan_artist(self.db.artist(ME), s, "sig", store_tracks=False)
        sp.listing = ["a"]
        scan()
        sp.albums["b"] = [track("t2", "Another song", 99_000_000, ME)]
        sp.listing = ["a", "b"]
        scan()
        a = self.db.artist(ME)
        self.assertEqual((a["total"], a["scan_state"], notes.kinds), (968_000_000, "suspect", []))
        self.assertEqual([p[1] for p in self.db.points("a:" + ME, "total")], [968_000_000])
        scan()  # the next count says the same: now it counts, milestones included
        self.assertEqual(self.db.artist(ME)["total"], 1_067_000_000)
        self.assertIn("target", notes.kinds)

    def test_old_database_restarts_totals_from_one_count(self):
        path = os.path.join(self.tmp.name, "old.db")
        old = DB(path)
        old.upsert_artist(ME, name="me", role="rival", in_pool=1, total=12, signature="x")
        old.upsert_track("t1", name="Song", album_id="alb1", album_type="SINGLE", playcount=12)
        old.link_track(ME, "t1", "solo")
        old.record("a:" + ME, "total", 10, 100)
        old.record("a:" + ME, "total", 12, 200)
        old.record("t:t1", "plays", 12, 100)
        old.conn.execute("DROP TABLE releases")
        old.conn.close()
        db = DB(path)
        self.assertEqual([r["id"] for r in db.known_releases(ME)], ["alb1"])
        self.assertEqual(db.points("a:" + ME, "total"), [])
        self.assertEqual(len(db.points("t:t1", "plays")), 1)
        self.assertIsNone(db.artist(ME)["signature"])
        db.record("a:" + ME, "total", 15, 300)
        db.conn.close()
        again = DB(path)
        self.assertEqual(len(again.points("a:" + ME, "total")), 1)  # the one-off ran only once
        again.conn.close()


class PeakStreamTest(unittest.TestCase):
    """Peak 24h stream: highest one-day streams in Vietnam per Vpop song, dated."""

    TOTALS = """<p>Covers charts from 2018/03/14 to 2026/11/27. Totals do not include time spent outside the daily chart.</p>
<table><tbody>
<tr> <td class="text mp"><div><a href="../artist/KPOPKPOPKPOPKPOPKPOP00.html">Idol</a> - <a href="../track/KSONGKSONGKSONGKSONG00.html">Hit</a></div></td> <td>99</td> <td>9</td> <td>1</td><td class="np mini text">(x5)</td> <td>1,245,518</td> <td>9,999,999</td></tr>
<tr> <td class="text mp"><div><a href="../artist/%s.html">S&#417;n T&#249;ng</a> - <a href="../track/OLDOLDOLDOLDOLDOLDOLD0.html">Old record</a></div></td> <td>903</td> <td>50</td> <td>1</td><td class="np mini text">(x9)</td> <td>689,902</td> <td>64,625,806</td></tr>
<tr> <td class="text mp"><div><a href="../artist/VNVNVNVNVNVNVNVNVNVN00.html">Hngle</a> - <a href="../track/NEWNEWNEWNEWNEWNEWNEW0.html">T&#236;m Em</a></div></td> <td>162</td> <td>80</td> <td>1</td><td class="np mini text">(x82)</td> <td>%s</td> <td>30,668,456</td></tr>
</tbody></table>"""
    DAILY = """<div class="daily">
<table><tr><th>Date</th>
<th>VN</th>
</tr>
<tr class="s tot"><td>Total</td><td>30,668,456</td></tr>
<tr><td>2026/11/26</td><td><span class="p">2</span><span class="b"> (</span><span class="s">391,108</span><span class="b">)</span></td></tr>
<tr><td>2026/11/27</td><td><span class="p">1</span><span class="b"> (</span><span class="s">400,001</span><span class="b">)</span></td></tr>
</table>
</div>"""

    class Sp:
        request_count = 0

        def __init__(self):
            self.looked_up = []

        def artist_overview(self, artist_id):
            self.looked_up.append(artist_id)
            return {"top_cities": [{"city": "Ho Chi Minh City" if artist_id.startswith("VN") else "Seoul",
                                    "country": "VN" if artist_id.startswith("VN") else "KR"}]}

        def track(self, track_id):
            return {"artists": [{"id": "x", "name": "Hngle"}, {"id": "y", "name": "Bảo Anh"}],
                    "album": {"cover": "c.jpg", "date": "2026-06-18"}}

    class Notes:
        def broadcast(self, *a):
            pass

    def setUp(self):
        from tracker.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)
        self.db = self.app.db
        self.db.upsert_artist(ME, name="Sơn Tùng", role="main", in_pool=1)
        self.sp = self.Sp()
        self.engine = Engine(self.db, sp=self.sp, notifier=self.Notes(), settings=lambda: dict(DEFAULT_SETTINGS))

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def check(self, peak):
        from unittest import mock
        from tracker import kworb
        page = self.TOTALS % (ME, "{:,}".format(peak))
        with mock.patch.object(kworb, "_get", side_effect=lambda url: page if "totals" in url else self.DAILY), \
                mock.patch.dict("tracker.engine.VN_PEAK_DATES", {"OLDOLDOLDOLDOLDOLDOLD0": ("2024-06-10", 689902)}):
            self.engine._check_peaks(force=True)
        return {r["track_id"]: r for r in self.db.get_setting("vn_peaks")["rows"]}

    def test_vpop_songs_with_the_day_of_their_peak(self):
        rows = self.check(391108)
        self.assertEqual(list(rows), ["OLDOLDOLDOLDOLDOLDOLD0", "NEWNEWNEWNEWNEWNEWNEW0"])  # the K-pop hit is left out
        self.assertEqual(rows["OLDOLDOLDOLDOLDOLDOLD0"]["date"], "2024-06-10")  # set before tracking: Spotify Charts
        self.assertEqual(rows["NEWNEWNEWNEWNEWNEWNEW0"]["date"], "2026-11-26")  # day with exactly that many streams
        self.assertEqual(rows["NEWNEWNEWNEWNEWNEWNEW0"]["artist_names"], "Hngle, Bảo Anh")
        self.assertEqual(self.sp.looked_up, ["KPOPKPOPKPOPKPOPKPOP00", "VNVNVNVNVNVNVNVNVNVN00"])
        self.check(391108)
        self.assertEqual(len(self.sp.looked_up), 2)  # an artist's country is looked up once
        self.assertEqual(self.check(400001)["NEWNEWNEWNEWNEWNEWNEW0"]["date"], "2026-11-27")  # new record, new day
        self.db.upsert_track("OLDOLDOLDOLDOLDOLDOLD0", name="Old record", artists=[], playcount=1)
        board = self.app.records({}, {})["songs_peak24"]
        self.assertEqual([(r["value"], r["date"]) for r in board], [(689902, "2024-06-10"), (400001, "2026-11-27")])
        self.assertEqual(board[0]["track_id"], "OLDOLDOLDOLDOLDOLDOLD0")  # tracked here: opens the song details
        self.assertNotIn("track_id", board[1])


class SongDayGainTest(unittest.TestCase):
    def setUp(self):
        from tracker.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)

    def tearDown(self):
        self.app.db.conn.close()
        self.tmp.cleanup()

    def test_day_gain_is_streams_per_day_between_refreshes(self):
        db, tid = self.app.db, "T" * 22
        db.upsert_track(tid, name="Song", artists=[], playcount=3000)
        view = lambda: self.app._track_view(db.track(tid), db.points("t:" + tid, "plays"), self.app.settings())
        db.record("t:" + tid, "plays", 1000, 1_000_000)
        self.assertIsNone(view()["day_gain"])  # no Spotify refresh seen yet
        db.record("t:" + tid, "plays", 3000, 1_000_000 + 2 * 86400)  # a missed day: two days of streams
        self.assertEqual(view()["day_gain"], 1000)


class NewSongTest(unittest.TestCase):
    """New Songs tab: one release — countdown, minute-by-minute views around the premiere, kworb and chart data."""

    COUNTRIES = """<div class="daily">
<table><tr><th>Date</th><th>Global</th><th>VN</th><th>KH</th></tr>
<tr class="s tot"><td>Total</td><td>1</td><td>2</td><td>3</td></tr>
<tr class="pr"><td>Peak</td><td><span class="p">80</span> (<span class="s">1,200,000</span>)</td><td><span class="p">1</span> (<span class="s">700,000</span>)</td><td><span class="p">2</span> (<span class="s">30,000</span>)</td></tr>
<tr><td>2026/12/04</td><td><span class="p">90</span> (<span class="s">1,000,000</span>)</td><td><span class="p">1</span> (<span class="s">650,000</span>)</td><td></td></tr>
<tr><td>2026/12/05</td><td><span class="p">87</span> (<span class="s">1,101,234</span>)</td><td><span class="p">2</span> (<span class="s">612,345</span>)</td><td><span class="p">3</span> (<span class="s">20,345</span>)</td></tr>
</table></div>"""
    TRENDING = """<div class="overall"><a href="/youtube/trending/vn.html">#1 Vietnam</a> <a href="/youtube/trending/kh.html">#4 Cambodia</a></div>
<div class="music" style="display: none;"><a href="/youtube/trending/vn.html">#1 Vietnam</a></div>"""
    STATS = """Most views in a day: 6,123,456 (2026/12/04)<br>Likes: 480,000<br>
<a href="/youtube/archive.html">Peaked at #7</a> and charted for 1 week
<div class="daily"><table><tr><th>Date</th><th>Views</th></tr><tr><td>2026/12/04</td><td>6,123,456</td></tr></table></div>"""

    def setUp(self):
        from tracker.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)
        self.db = self.app.db

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    @staticmethod
    def iso(ts):
        from datetime import datetime, timedelta, timezone
        return datetime.fromtimestamp(ts, timezone(timedelta(hours=7))).isoformat()

    MAIN = "5dfZ5uSmzR7VQK0udbAVpf"

    def chart(self, day="2026/12/26", rows=((19, "+2", "A" * 22, "Âm Thầm Bên Em", 81057),), size=200):
        def tr(pos, change, tid, title, streams, artist=self.MAIN):
            return ('<tr><td class="np">%d</td><td class="np"><span>%s</span></td><td class="text mp"><div><a href="../artist/%s.html">'
                    'X</a> - <a href="../track/%s.html">%s</a></div></td><td>2258</td><td>4</td><td class="mini text"></td><td>%s</td>'
                    '<td>-10</td><td>493,253</td><td>1</td><td>73,563,108</td></tr>' % (pos, change, artist, tid, title, format(streams, ",")))
        his = {r[0]: r for r in rows}
        body = "\n".join(tr(*his[i]) if i in his else tr(i, "=", "Z" * 22, "Khác", 30000, "O" * 22) for i in range(1, size + 1))
        return ('<span class="pagetitle">Spotify Daily Chart - Vietnam - %s</span><table><thead><tr><th>Pos</th><th>P+</th><th>Artist and Title'
                '</th><th>Days</th><th>Pk</th><th>(x?)</th><th>Streams</th><th>Streams+</th><th>7Day</th><th>7Day+</th><th>Total</th></tr>'
                '</thead><tbody>%s</tbody></table>' % (day, body))

    def test_vietnam_chart_page(self):
        from tracker import kworb
        c = kworb.parse_chart(self.chart(), self.MAIN)
        self.assertEqual((c["date"], c["size"]), ("2026-12-26", 200))
        self.assertEqual(c["songs"], [{"track_id": "A" * 22, "title": "Âm Thầm Bên Em", "pos": 19, "change": "+2",
                                       "days": 2258, "peak_pos": 4, "streams": 81057}])
        for broken in ("", self.chart(size=20), self.chart().replace("<th>Streams</th>", "<th>?</th>")):
            with self.assertRaises(kworb.KworbError):
                kworb.parse_chart(broken, self.MAIN)

    def test_vietnam_ranks_are_kept_day_by_day(self):
        from unittest import mock
        from tracker import engine as eng, kworb
        db, main, tid = self.db, self.app.settings()["main_artist_id"], "T" * 22
        self.assertEqual(main, self.MAIN)
        db.upsert_track(tid, name="Âm Thầm Bên Em", artists=[{"id": main, "name": "Sơn Tùng M-TP"}], playcount=84_000_000)
        db.x("INSERT INTO artist_tracks(artist_id, track_id, role, active) VALUES (?,?,'solo',1)", (main, tid))
        engine = Engine(db, sp=mock.Mock(request_count=0), notifier=mock.Mock(), settings=self.app.settings, yt=None)
        self.assertIsNone(self.app.songs({}, {})["vn_chart"])
        pages = {"chart": self.chart()}
        history = mock.Mock(return_value={"vn_days": [["2026-12-24", 25, 70000], ["2026-12-26", 20, 1]]})
        with mock.patch.object(kworb, "_get", side_effect=lambda url, **k: pages["chart"]), \
                mock.patch.object(kworb, "fetch_track_countries", history), mock.patch.object(eng, "APPLE_PAUSE", 0):
            engine._check_vn_chart(main, False)
            pages["chart"] = self.chart("2026/12/27", rows=())
            engine._check_vn_chart(main, False)  # not due yet: nothing is asked
            self.assertEqual(self.app.songs({}, {})["vn_chart"]["date"], "2026-12-26")
            self.assertEqual(self.app.songs({}, {})["vn_chart"]["songs"][0]["track_id"], tid)  # kworb's other release
            engine._check_vn_chart(main, True)
            self.assertEqual(self.app.songs({}, {})["vn_chart"]["songs"], [])  # off the chart; the past days stay
            pages["chart"] = self.chart("2026/12/28", rows=((30, "RE", "A" * 22, "Âm Thầm Bên Em", 60000),))
            engine._check_vn_chart(main, True)
            pages["chart"] = "lỗi"
            engine._check_vn_chart(main, True)  # unreadable: the last ranks stay
        history.assert_called_once_with("A" * 22)
        view = self.app.songs({}, {})["vn_chart"]
        self.assertEqual((view["date"], bool(view["error"])), ("2026-12-28", True))
        self.assertEqual(self.app.song_detail({}, {}, tid)["vn_days"],
                         [["2026-12-24", 25, 70000], ["2026-12-26", 19, 81057], ["2026-12-28", 30, 60000]])

    def test_kworb_pages_of_a_new_release(self):
        from tracker import kworb
        c = kworb.parse_track_countries(self.COUNTRIES)
        self.assertEqual(c["date"], "2026-12-05")  # the latest charting day
        self.assertEqual([(x["code"], x["pos"], x["streams"], x["peak_pos"]) for x in c["countries"]],
                         [("vn", 2, 612345, 1), ("kh", 3, 20345, 2), ("global", 87, 1101234, 80)])
        self.assertEqual(c["vn_days"], [["2026-12-04", 1, 650000], ["2026-12-05", 2, 612345]])
        t = kworb.parse_video_trending(self.TRENDING)
        self.assertEqual([(x["code"], x["pos"]) for x in t["overall"]], [("vn", 1), ("kh", 4)])
        self.assertEqual([(x["code"], x["pos"]) for x in t["music"]], [("vn", 1)])
        self.assertEqual(kworb.parse_video_trending(None), {"overall": [], "music": []})  # 404: not trending
        st = kworb.parse_video_stats(self.STATS)
        self.assertEqual((st["best_day"], st["likes"], st["chart_peak"], st["chart_weeks"], st["daily"]),
                         ({"views": 6123456, "date": "2026-12-04"}, 480000, 7, 1, [["2026-12-04", 6123456]]))
        self.assertIsNone(kworb.parse_video_stats(None))
        # The daily global chart: 500 most viewed music videos in the past 24 hours (new entries link to YouTube).
        # kworb labels the time "EDT" even in winter: it is New York time (10:15 on 2 December = 15:15 UTC).
        daily = ('<span>Most viewed videos in the past 24 hours | 2026-12-02 10:15 EDT</span><table>'
                 '<tr> <th></th><th></th><th class="text">Video</th> <th>Views</th> <th>Likes</th> </tr>'
                 '<tr><td>1</td><td>+16</td><td class="text"><div><a href="video/b68HETiNO98.html">A &#124; B</a></div>'
                 '</td> <td>18,155,487</td> <td>3,174</td> </tr>'
                 '<tr><td>2</td><td>NEW</td><td class="text"><div><a href="https://www.youtube.com/watch?v=SUPERCAR_01">'
                 'SON TUNG M-TP | SUPERCAR</a></div></td> <td>9,876,543</td> <td>812,345</td> </tr></table>')
        self.assertEqual(kworb.parse_daily_chart(daily, "SUPERCAR_01"),
                         {"pos": 2, "views": 9_876_543, "size": 2, "at": 1796224500})
        self.assertEqual(kworb.parse_daily_chart(daily, "OTHER_VIDEO")["pos"], None)
        # Music videos trending worldwide: kworb adds up every country's trending list (# = in how many countries).
        world = ('<span class="pagetitle"><strong>Music videos trending worldwide | 2026-12-03 13:40 EST</strong></span>'
                 '<table><tr><th></th><th></th><th class="text">Video</th><th>#</th><th class="text">Highlights</th></tr>'
                 '<tr><td>1</td><td>NEW</td><td class="text"><div><a href="/youtube/trending/video/12s3TIigzeI.html">'
                 'Love is Blind</a></div></td>\n<td>50</td><td class="mp text"><div>#1 Mexico, #1 Brazil</div></td></tr>'
                 '<tr><td>2</td><td><span class="up">+3</span></td><td class="text"><div><a href="/youtube/trending/video/'
                 'SUPERCAR_01.html">SON TUNG M-TP | SUPERCAR</a></div></td>\n<td>13</td><td class="mp text"><div>#1 Japan, '
                 '#1 Vietnam, #19 United States</div></td></tr></table>')
        self.assertEqual(kworb.parse_world_trending(world, "SUPERCAR_01"),
                         {"pos": 2, "countries": 13, "top": "#1 Japan, #1 Vietnam, #19 United States", "size": 2,
                          "at": 1796323200})  # 18:40 UTC
        self.assertEqual(kworb.parse_world_trending(world, "OTHER_VIDEO")["pos"], None)

    def test_kworb_reads_a_page_again_only_when_changed(self):
        """Within a run kworb is asked whether a page changed (If-Modified-Since): "304" keeps the copy already
        read. The page's Last-Modified is when kworb made the trending lists."""
        from unittest import mock
        from tracker import kworb
        lm = "Thu, 03 Dec 2026 18:10:19 GMT"
        sent, replies = [], [(200, self.TRENDING, {"last-modified": lm}), (304, "", {}), (404, "", {})]

        def http(url, headers, data=None, timeout=None):
            sent.append(headers.get("If-Modified-Since"))
            return replies.pop(0)
        with mock.patch.object(kworb, "_http", side_effect=http), mock.patch.dict(kworb._COPIES, clear=True):
            first = kworb.fetch_video_trending("SUPERCAR_01")
            self.assertEqual(([x["code"] for x in first["overall"]], first["at"]), (["vn", "kh"], 1796321419))
            self.assertEqual(kworb.fetch_video_trending("SUPERCAR_01"), first)      # 304: unchanged
            self.assertEqual(kworb.fetch_video_trending("SUPERCAR_01"), {"overall": [], "music": [], "at": None})
        self.assertEqual(sent, [None, lm, lm])

    def test_milestone_times(self):
        pts = [(1000, 50_000), (1060, 120_000), (4600, 900_000), (8200, 1_300_000)]
        ms = {m["mark"]: m for m in analytics.milestone_times(pts, 940, [10_000, 100_000, 1_000_000, 5_000_000])}
        self.assertTrue(ms[10_000]["upper"])                      # already past it at the first count
        self.assertEqual((ms[100_000]["within"], ms[100_000]["seen"]), (60, 1060))
        self.assertEqual(ms[100_000]["after"], 1042 - 940)        # interpolated between the two counts
        self.assertEqual(ms[1_000_000]["within"], 3600)           # counts an hour apart: shown with ≈
        self.assertNotIn(5_000_000, ms)

    def test_states_countdown_live_none(self):
        from tracker.util import now
        t = now()
        self.db.set_setting("upcoming", {})
        self.assertEqual(self.app.new_song({}, {})["state"], "none")
        self.db.set_setting("upcoming", {"title": "SUPERCAR", "release_at": self.iso(t + 3 * 86400), "logo": "supercar"})
        d = self.app.new_song({}, {})
        self.assertEqual((d["state"], d["release_at"], d["logo"]), ("countdown", t + 3 * 86400, "supercar"))
        self.assertNotIn("youtube", d)
        self.assertEqual(d["days"], 15)
        self.assertEqual(d["marks"]["youtube"][:4], [1_000_000, 5_000_000, 10_000_000, 15_000_000])  # N/A tables list them
        self.assertEqual(d["marks"]["spotify"][:3], [1_000_000, 2_000_000, 3_000_000])  # Spotify: every +1M
        rel, vid = t - 2 * 3600, "SUPERCAR_01"
        self.db.set_setting("upcoming", {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": vid})
        self.db.upsert_yt_video(vid, title="SUPERCAR MV", song="SUPERCAR", kind="mv", tab="videos", views=5_200_000)
        for ts, v in ((rel + 60, 400_000), (rel + 120, 1_050_000), (rel + 5400, 4_000_000), (t - 60, 5_200_000)):
            self.db.record("y:" + vid, "views", v, ts)
        self.db.set_setting("premiere", {"vid": vid, "status": "over", "peak": 123_456, "peak_at": rel + 150})
        y = self.app.new_song({}, {})["youtube"]
        self.assertEqual([m["mark"] for m in y["milestones"]], [1_000_000, 5_000_000])  # no 100K / 500K marks
        self.assertEqual(y["milestones"][0]["within"], 60)
        self.assertIsNone(y["first24h"])                          # not 24 hours yet
        self.assertEqual(y["video"]["views"], 5_200_000)
        self.assertEqual((y["premiere"]["status"], y["premiere"]["peak"]), ("over", 123_456))
        self.db.set_setting("upcoming", {"title": "SUPERCAR", "release_at": self.iso(t - 14 * 86400), "yt_id": vid})
        self.assertEqual(self.app.new_song({}, {})["state"], "live")
        self.db.set_setting("upcoming", {"title": "SUPERCAR", "release_at": self.iso(t - 16 * 86400), "yt_id": vid})
        self.assertEqual(self.app.new_song({}, {})["state"], "none")  # the campaign lasts 15 days

    def test_kworb_and_youtube_chart_checks(self):
        from unittest import mock
        from tracker import engine as eng, kworb, social
        from tracker.util import now

        daily = {"pos": 5, "views": 9_000_000, "size": 500, "at": 1000}  # SUPERCAR on the 24-hour chart
        world = {"pos": 4, "countries": 13, "top": "#1 Japan", "size": 200, "at": 900}  # trending worldwide

        apple = {"vn": 3, "jp": 5}  # where SUPERCAR stands on each country's Apple Music chart

        def apple_chart(cc):
            rows = [{"pos": i, "change": "=", "artist": "Someone", "title": "Song %d" % i} for i in range(1, 7)]
            if cc in apple:
                rows[apple[cc] - 1] = {"pos": apple[cc], "change": "NEW", "artist": "Sơn Tùng M-TP",
                                       "title": "SUPERCAR"}
            return {"updated": "03:44 EST", "rows": rows}

        s = dict(DEFAULT_SETTINGS, upcoming={"title": "SUPERCAR", "release_at": self.iso(now() + 3600),
                                             "yt_id": "SUPERCAR_01", "track_id": "T" * 22})
        engine = Engine(self.db, sp=None, notifier=None, settings=lambda: s, yt=None)
        with mock.patch.object(kworb, "fetch_video_trending", return_value={"overall": [], "music": []}), \
                mock.patch.object(kworb, "fetch_video_stats", return_value={"chart_peak": 7}), \
                mock.patch.object(kworb, "fetch_daily_chart", side_effect=lambda vid: dict(daily)), \
                mock.patch.object(kworb, "fetch_world_trending", side_effect=lambda vid: dict(world)), \
                mock.patch.object(kworb, "fetch_track_countries", return_value={"date": None, "countries": []}), \
                mock.patch.object(social, "fetch_apple_chart", side_effect=apple_chart), \
                mock.patch.object(eng, "APPLE_PAUSE", 0):
            engine._check_new_song(False)
            self.assertEqual(self.db.get_setting("new_song_data", {}), {})  # nothing before the release
            s["upcoming"]["release_at"] = self.iso(now() - 3600)
            engine._check_new_song(False)
            data = self.db.get_setting("new_song_data")
            self.assertEqual(set(data), {"yt_trending", "yt_stats", "yt_world", "yt_daily", "sp_charts", "am_charts"})
            self.assertEqual(data["yt_world"]["data"], dict(world, best=4, best_at=900, most=13))
            self.assertEqual(data["yt_daily"]["data"], dict(daily, best=5, best_at=1000))
            am = data["am_charts"]["data"]
            self.assertEqual([(r["code"], r["pos"], r["best"]) for r in am["countries"]], [("vn", 3, 3), ("jp", 5, 5)])
            self.assertEqual((am["checked"], am["of"], am["updated"]), (18, 18, "03:44 EST"))
            daily.update(pos=8, views=7_000_000, at=2000)  # dropped to #8 the next time: the best stays #5
            world.update(pos=None, countries=None, top=None, at=1900)  # off the worldwide list: the best stays
            apple.clear()
            apple["vn"] = 4  # down to #4 in Vietnam, out of Japan's chart: the best positions stay
            engine._check_new_song(True)
            data = self.db.get_setting("new_song_data")
            self.assertEqual(data["yt_daily"]["data"], dict(daily, best=5, best_at=1000))
            self.assertEqual(data["yt_world"]["data"], dict(world, best=4, best_at=900, most=13))
            self.assertEqual([(r["code"], r["pos"], r["best"]) for r in data["am_charts"]["data"]["countries"]],
                             [("vn", 4, 3), ("jp", None, 5)])
            self.assertEqual(list(data["am_charts"]["data"]["vn_days"].values()), [4])  # the day's latest check
            self.db.set_setting("upcoming", s["upcoming"])
            self.assertEqual(self.app.new_song({}, {})["apple"]["charts"]["countries"][0]["best"], 3)

    def test_watch_release_counts_every_minute(self):
        from unittest import mock
        from tracker import engine as eng
        rel = 1_800_000_000
        clock = [rel + 30 * 60.0]

        class Yt:
            views = 500_000

            def video(self, vid):
                self.views += 300_000
                return {"id": vid, "views": self.views, "likes": self.views // 20, "comments": 9, "comments_exact": True,
                        "upcoming": False}

        class Notes:
            alerts = []

            def alert(self, kind, level, title, body, **k):
                self.alerts.append((kind, title, body))

        notes = Notes()
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME,
                 upcoming={"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": "SUPERCAR_01"})
        self.db.upsert_yt_video("SUPERCAR_01", title="SUPERCAR MV", song="SUPERCAR", kind="mv", tab="videos", pinned=1)
        engine = Engine(self.db, sp=None, notifier=notes, settings=lambda: s, yt=Yt())
        with mock.patch.object(eng, "now", lambda: int(clock[0])), \
                mock.patch.object(eng.time, "time", lambda: clock[0]), \
                mock.patch.object(eng.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec)), \
                mock.patch.object(eng.Engine, "_kworb_now", lambda *a, **k: 0):
            taken = engine.watch_release(until=clock[0] + 5 * 60)
        self.assertEqual(taken, 5)
        self.assertEqual([v for _, v, _ in self.db.points("y:SUPERCAR_01", "views")],
                         [800_000, 1_100_000, 1_400_000, 1_700_000, 2_000_000])
        self.assertEqual(self.db.yt_video("SUPERCAR_01")["views"], 2_000_000)
        ms = [(t, b) for k, t, b in notes.alerts if k == "yt_milestone"]
        self.assertEqual(len(ms), 1)                               # 1M — 2M is not a mark of the new MV
        self.assertIn("1.000.000", ms[0][0])
        self.assertIn("31 phút sau khi ra mắt", ms[0][1])

    def test_kworb_every_5_minutes_in_the_first_day(self):
        """The release's first 24 hours: kworb's trending ranks and 24-hour chart every 5 minutes — within the
        views loop of the first 6 hours, then in each run's idle time — and the website published as soon as
        they change, unless the run's own update follows within 3 minutes. Then hourly again."""
        from unittest import mock
        from tracker import engine as eng, kworb
        rel = 1_800_000_000
        clock, asked, shown = [rel + 30 * 60.0], [], []

        def trending(vid):
            t = int(clock[0] - rel)
            asked.append(t)
            return {"overall": [{"code": "vn", "country": "Vietnam", "pos": 1 if t < 2200 else 2 if t < 25500 else 3}],
                    "music": [], "at": None}

        def publish():
            shown.append(int(clock[0] - rel))
            return True

        class Yt:
            def video(self, vid):
                return {"id": vid, "views": 1_000_000, "upcoming": False}

        s = dict(DEFAULT_SETTINGS, main_artist_id=ME,
                 upcoming={"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": "SUPERCAR_01"})
        self.db.upsert_yt_video("SUPERCAR_01", title="SUPERCAR MV", song="SUPERCAR", kind="mv", tab="videos", pinned=1)
        engine = Engine(self.db, sp=None, notifier=None, settings=lambda: s, yt=Yt())
        with mock.patch.object(eng, "now", lambda: int(clock[0])), \
                mock.patch.object(eng.time, "time", lambda: clock[0]), \
                mock.patch.object(eng.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec)), \
                mock.patch.object(kworb, "fetch_video_trending", side_effect=trending), \
                mock.patch.object(kworb, "fetch_daily_chart", return_value={"pos": 3, "views": 5, "size": 500, "at": 1}), \
                mock.patch.object(kworb, "fetch_world_trending", return_value={"pos": 5, "size": 200, "at": 1}):
            engine.watch_release(until=clock[0] + 12 * 60, publish=publish)
            self.assertEqual(asked, [1800, 2100, 2400])  # 30 minutes after the release, then every 5 minutes
            self.assertEqual(shown, [1800])              # #1 → #2 at 2400: 2 minutes before the run's own update
            clock[0] = rel + 7 * 3600.0                  # a run after the first 6 hours: kworb in its idle time
            self.assertEqual(engine.watch_kworb(until=clock[0] + 12 * 60, publish=publish), 3)
            self.assertEqual(asked[3:], [25200, 25500, 25800])
            self.assertEqual(shown[1:], [25200, 25500])  # the change left over, then #2 → #3
            self.assertEqual(self.db.get_setting("new_song_data")["yt_trending"]["data"]["overall"][0]["pos"], 3)
            clock[0] = rel + 24 * 3600 + 60.0            # after the first 24 hours: no more 5-minute checks
            self.assertEqual(engine.watch_kworb(until=clock[0] + 12 * 60, publish=publish), 0)
            engine._check_new_song(False, only=eng.KWORB_FAST)
            clock[0] += 10 * 60
            engine._check_new_song(False, only=eng.KWORB_FAST)
            self.assertEqual(asked[6:], [86460])         # hourly again

    def test_premiere_peak_every_5_seconds(self):
        import http.client
        from unittest import mock
        from tracker import engine as eng
        rel = 1_800_000_000
        clock = [rel - 480.0]

        class Yt:
            calls = 0

            def video(self, vid):
                self.calls += 1
                t = clock[0] - rel
                if t == 60:  # a response cut off half-way in the middle of the premiere
                    raise http.client.IncompleteRead(b"")
                if t < 0:
                    return {"id": vid, "views": None, "upcoming": True, "live": False, "waiting": int(5000 + t)}
                if t < 300:  # premiere running: most people watching 2 minutes in
                    return {"id": vid, "views": None, "upcoming": False, "live": True,
                            "watching": int(50_000 - abs(t - 120) * 10)}
                return {"id": vid, "views": 2_000_000, "upcoming": False, "live": False, "premiere": True}

        class Notes:
            alerts = []

            def alert(self, kind, level, title, body, **k):
                self.alerts.append((kind, title, body))

        notes, yt = Notes(), Yt()
        up = {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": "SUPERCAR_01"}
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming=up)
        self.assertIsNone(eng.premiere_until(up, rel - 26 * 60))    # too early: the next run follows it
        self.assertEqual(eng.premiere_until(up, rel - 25 * 60), rel + 20 * 60)
        self.assertIsNone(eng.premiere_until(up, rel + 20 * 60))
        # The workflow books the run that follows it for 25 minutes before (right away once that has passed).
        self.assertEqual(eng.premiere_run_at(up, {}, rel - 86400), rel - 25 * 60)
        self.assertEqual(eng.premiere_run_at(up, {"vid": "SUPERCAR_01", "status": "scheduled"}, rel - 60), rel - 25 * 60)
        self.assertIsNone(eng.premiere_run_at(up, {"vid": "SUPERCAR_01", "status": "over"}, rel + 60))
        self.assertIsNone(eng.premiere_run_at(up, {}, rel + 20 * 60))
        engine = Engine(self.db, sp=None, notifier=notes, settings=lambda: s, yt=yt)
        shown = []
        with mock.patch.object(eng, "now", lambda: int(clock[0])), \
                mock.patch.object(eng.time, "time", lambda: clock[0]), \
                mock.patch.object(eng.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec)):
            rec = engine.watch_premiere(until=rel + 20 * 60, publish=lambda r: shown.append(r["status"]))
            self.assertEqual((rec["status"], rec["peak"], rec["peak_at"]), ("over", 50_000, rel + 120))
            self.assertEqual(rec["live_from"], rel)
            self.assertEqual(clock[0], rel + 300)                   # stopped as soon as it was over
            self.assertEqual(sorted(set(shown)), ["live", "over", "scheduled"])  # every count went to the website too
            calls = yt.calls
            engine.watch_premiere(until=rel + 20 * 60)              # the next run: nothing left to follow
            self.assertEqual(yt.calls, calls)
        self.assertEqual(self.db.get_setting("premiere")["waiting"], 4995)  # last count before the start
        pa = [(t, b) for k, t, b in notes.alerts if k == "yt_premiere"]
        self.assertEqual(len(pa), 1)
        self.assertIn("peak 50.000 người xem cùng lúc", pa[0][0])
        # Caught only after it was over / released without a premiere.
        self.db.set_setting("premiere", {})
        done = {"id": "SUPERCAR_01", "views": 10, "upcoming": False, "live": False}
        with mock.patch.object(eng, "now", lambda: rel + 600):
            self.assertEqual(engine._premiere_sample("SUPERCAR_01", dict(done, premiere=True), rel + 600, s)["status"], "missed")
            self.db.set_setting("premiere", {})
            self.assertEqual(engine._premiere_sample("SUPERCAR_01", dict(done, premiere=False), rel + 600, s)["status"], "none")

    def test_live_site_while_following_the_premiere(self):
        """The run that follows the premiere puts its counts on the website every 6 minutes while people wait,
        right away when it starts, then every 3 minutes — at most 8 site builds."""
        from unittest import mock
        from tracker import publish as pub
        clock, built = [0.0], []
        with mock.patch.object(pub.time, "time", lambda: clock[0]), \
                mock.patch.object(pub, "export_site", lambda *a: built.append(int(clock[0]))), \
                mock.patch.object(pub, "push_site", lambda out: True):
            live = pub.LiveSite(None, "site", None, None)

            def count(t, status):
                clock[0] = t
                live({"status": status})
                live.wait()
            for t in range(0, 1500, 60):        # waiting, counted every minute; the premiere starts at 1500
                count(t, "scheduled")
            for t in range(1500, 3000, 10):     # running, counted every 10 seconds
                count(t, "live")
        self.assertEqual(built, [360, 720, 1080, 1440, 1560, 1740, 1920, 2100])

    def test_live_site_when_kworb_ranks_change(self):
        """New kworb ranks go on the website at once, one extra build per run at most (Pages: ~10 builds/hour)."""
        from unittest import mock
        from tracker import publish as pub
        built = []
        with mock.patch.object(pub, "export_site", lambda *a: built.append(1)), \
                mock.patch.object(pub, "push_site", lambda out: True):
            site = pub.LiveSite(None, "site", None, None)
            self.assertTrue(site.changed())
            site.wait()
            self.assertFalse(site.changed())  # the next change: in the run's own update at its end
        self.assertEqual(built, [1])

    def test_premiere_live_counts_at_youtubes_pace(self):
        """With YouTube's small update: people waiting every 30 seconds, every 5 seconds from 1 minute before the
        start and while it runs; each count goes to the live feed at once; a stray "waiting" once it runs keeps
        the record; the watch page confirms the end."""
        from unittest import mock
        from tracker import engine as eng
        rel = 1_800_000_000
        clock, looks, sent = [rel - 600.0], [], []

        class Yt:
            api_key = None

            def live_count(self, vid):
                t = clock[0] - rel
                looks.append(t)
                if t < 0:
                    return {"kind": "waiting", "n": int(3000 + t), "every": 30.0}
                if t == 20:  # YouTube's servers disagree for a moment
                    return {"kind": "waiting", "n": 2999, "every": 30.0}
                if t < 200:
                    return {"kind": "watching", "n": int(40_000 - abs(t - 90) * 10), "every": 30.0}  # as on 3/12
                return {"kind": "views", "n": 1_500_000, "every": 5.0}

            def video(self, vid):
                return {"id": vid, "available": True, "views": 1_500_000, "upcoming": False, "live": False,
                        "premiere": True}

        up = {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": "SUPERCAR_01"}
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming=up)
        engine = Engine(self.db, sp=None, notifier=mock.Mock(), settings=lambda: s, yt=Yt())
        with mock.patch.object(eng, "now", lambda: int(clock[0])), \
                mock.patch.object(eng.time, "time", lambda: clock[0]), \
                mock.patch.object(eng.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec)):
            rec = engine.watch_premiere(until=rel + 20 * 60, relay=lambda vid, r: sent.append(r["status"]))
        self.assertEqual(looks[:3], [-600, -570, -540])                       # YouTube's own 30 seconds
        at = looks.index(-60)
        self.assertEqual(looks[at:at + 3], [-60, -55, -50])                    # 5 seconds from 1 minute before
        self.assertEqual(looks[looks.index(0):looks.index(0) + 4], [0, 5, 10, 15])  # and while it runs, whatever
        # YouTube's page asks for (30 seconds for a premiere: on 3/12 that missed the last half minute)
        self.assertEqual((rec["status"], rec["peak"], rec["peak_at"], rec["live_from"]), ("over", 40_000, rel + 90, rel))
        self.assertNotIn("scheduled", sent[sent.index("live"):])              # the stray "waiting" changed nothing
        self.assertEqual(sent[-1], "over")

    def test_live_feed_signed_and_within_ntfy_limits(self):
        """Each new count is signed; unchanged ones go again only after 30 seconds; at most LIVE_FEED_MAX;
        ntfy.sh's daily limit stops the feed without stopping the run."""
        import json
        from unittest import mock
        from tracker import ed25519, publish as pub
        seed, clock = bytes(range(32)), [1000.0]
        feed = pub.LiveFeed(seed, start=False)
        rec = {"status": "scheduled", "waiting": 300, "checked_at": 1000}
        with mock.patch.object(pub.time, "time", lambda: clock[0]):
            feed("SUPERCAR_01", rec)
            feed("SUPERCAR_01", rec)                       # unchanged: not sent again…
            clock[0] += 31
            feed("SUPERCAR_01", rec)                       # …until 30 seconds later
            feed("SUPERCAR_01", dict(rec, status="live", now=5000, peak=5000, peak_at=1031, checked_at=1031))
            feed.sent = pub.LIVE_FEED_MAX
            feed("SUPERCAR_01", dict(rec, status="live", now=6000, peak=6000, peak_at=1036, checked_at=1036))
        msgs = [json.loads(feed.queue.get_nowait()) for _ in range(feed.queue.qsize())]
        self.assertEqual([json.loads(m["m"])["n"] for m in msgs], [300, 300, 5000])
        self.assertEqual(json.loads(msgs[-1]["m"]), {"v": "SUPERCAR_01", "s": "live", "n": 5000, "p": 5000,
                                                     "pt": 1031, "t": 1031})
        self.assertEqual(pub._b64(ed25519.sign(seed, msgs[-1]["m"].encode())), msgs[-1]["s"])
        self.assertTrue(pub.live_config(seed)["topic"].startswith("sontung-tracking-live-"))
        limit = pub.urllib.error.HTTPError(pub.NTFY, 429, "Too Many Requests", None, None)
        with mock.patch.object(pub.urllib.request, "urlopen", side_effect=limit):
            feed._post(b"{}")
        self.assertTrue(feed.off)

    def test_ed25519_matches_rfc8032(self):
        from tracker import ed25519
        for sk, pk, msg, sig in (
                ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
                 "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
                 "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
                ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
                 "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
                 "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")):
            seed = bytes.fromhex(sk)
            self.assertEqual(ed25519.public_key(seed).hex(), pk)
            self.assertEqual(ed25519.sign(seed, bytes.fromhex(msg)).hex(), sig)

    def test_waiting_room_read_as_released_is_repaired(self):
        """Before the release a waiting room was once taken for a running premiere and, with the official API's
        few views, for a release: the record, the alert and the views are undone; the release is announced once,
        at the real start."""
        from unittest import mock
        from tracker import engine as eng
        from tracker.util import now
        t = now()
        rel, vid = t + 22 * 3600, "SUPERCAR_01"
        up = {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": vid, "yt_fixed": True}
        self.db.set_setting("upcoming", up)
        s = self.app.settings()

        class Notes:
            alerts = []

            def alert(self, kind, level, title, body="", dedupe=None, **k):
                self.alerts.append(kind)
                self_db.add_alert(kind, level, title, body, dedupe)
        self_db = self.db
        engine = Engine(self.db, sp=None, notifier=Notes(), settings=self.app.settings)
        self.db.upsert_yt_video(vid, channel_id="UC", title="SUPERCAR | OFFICIAL MUSIC VIDEO", song="SUPERCAR",
                                kind="mv", tab="videos", active=1, upcoming=0, views=31, pinned=1)
        self.db.record("y:" + vid, "views", 31, t - 3600)
        self.db.add_alert("yt_release", "success", "🚗 SUPERCAR đã lên YouTube!", "", "yt:release:" + vid)
        self.db.set_setting("premiere", {"vid": vid, "status": "live", "peak": 380, "live_from": t - 7200, "count": 6})

        page = {"id": vid, "available": True, "title": "SUPERCAR", "channel_id": "UC", "published": "2026-12-03",
                "views": None, "likes": 3994, "comments": None, "comments_exact": False, "live": False,
                "upcoming": True, "watching": None, "waiting": 321, "premiere": True}
        engine._yt_store(dict(self.db.yt_video(vid)), page, {}, s, t, dict(up), [], [], fresh=False)
        rec = self.db.get_setting("premiere")
        self.assertEqual((rec["status"], rec["waiting"], rec.get("peak"), rec.get("live_from")), ("scheduled", 321, None, None))
        engine._check_new_song(False)
        self.assertEqual(self.db.q("SELECT COUNT(*) AS n FROM alerts")[0]["n"], 0)
        self.assertEqual(self.db.points("y:" + vid, "views"), [])
        self.assertEqual((self.db.yt_video(vid)["views"], self.db.yt_video(vid)["upcoming"]), (None, 1))
        self.assertEqual([p[1] for p in self.db.points("y:" + vid, "waiting")], [321])

        # The watch page failed and the official API alone says 31 views, nothing about a premiere: no release yet.
        api = {"id": vid, "available": True, "title": "SUPERCAR", "channel_id": "UC", "published": "2026-12-03",
               "views": 31, "likes": 3994, "comments": None, "comments_exact": False, "live": False,
               "upcoming": False, "source": "api"}
        engine._yt_store(dict(self.db.yt_video(vid)), api, {}, s, t, dict(up), [], [], fresh=False)
        self.assertNotIn("yt_release", Notes.alerts)
        with mock.patch.object(eng, "now", return_value=rel + 300):  # the real release, read on the watch page
            engine._yt_store(dict(self.db.yt_video(vid)), dict(page, views=1_234, upcoming=False, waiting=None),
                             {}, s, rel + 300, dict(up), [], [], fresh=False)
        self.assertEqual(Notes.alerts.count("yt_release"), 1)

    def test_video_page_of_a_premiere(self):
        import http.client
        import json
        from unittest import mock
        from tracker import youtube as yt

        def page(view_count, date_text):
            return json.dumps({"contents": {"videoPrimaryInfoRenderer": {
                "title": {"runs": [{"text": "SUPERCAR"}]}, "dateText": {"simpleText": date_text},
                "viewCount": {"videoViewCountRenderer": view_count}}}})

        client = yt.YouTubeClient(min_interval=0)
        cut = http.client.IncompleteRead(b"")  # a response cut off half-way: retried, not a crash
        with mock.patch.object(yt, "_request", side_effect=[cut, (200, page(  # YouTube marks the waiting room live
                {"viewCount": {"runs": [{"text": "4.321"}, {"text": "\xa0warten"}]}, "isLive": True,
                 "originalViewCount": "4321"}, "Premiere am 03.12.2026"))]), \
                mock.patch.object(yt.time, "sleep"):
            v = client.video("SUPERCAR_01")
        self.assertEqual((v["upcoming"], v["live"], v["waiting"], v["watching"], v["views"]), (True, False, 4321, None, None))
        with mock.patch.object(yt, "_request", return_value=(200, page(
                {"viewCount": {"runs": [{"text": "Aktuell "}, {"text": "123.456"}, {"text": " Zuschauer"}]},
                 "isLive": True, "originalViewCount": "123457"}, "Premiere läuft"))):
            v = client.video("SUPERCAR_01")
        self.assertEqual((v["upcoming"], v["live"], v["watching"], v["views"]), (False, True, 123457, None))
        with mock.patch.object(yt, "_request", return_value=(200, page(
                {"viewCount": {"simpleText": "2.000.000 Aufrufe"}, "originalViewCount": "0"}, "Premiere am 03.12.2026"))):
            v = client.video("SUPERCAR_01")
        self.assertEqual((v["live"], v["watching"], v["views"], v["premiere"], v["published"]),
                         (False, None, 2_000_000, True, "2026-12-03"))

    def test_live_count_from_youtubes_small_update(self):
        """The count YouTube's own watch page keeps refreshing — people waiting, watching, or the views — and
        how long YouTube's page waits before asking again."""
        import json
        from unittest import mock
        from tracker import youtube as yt

        def update(view_count, ms):
            return 200, json.dumps({"continuation": {"timedContinuationData": {"timeoutMs": ms}}, "actions": [
                {"updateViewershipAction": {"viewCount": {"videoViewCountRenderer": view_count}}}]})
        client = yt.YouTubeClient(min_interval=0)
        for vc, ms, want in (
                ({"viewCount": {"simpleText": "259 warten"}, "isLive": True, "originalViewCount": "259"}, 30000,
                 ("waiting", 259, 30.0)),
                ({"viewCount": {"simpleText": "259 waiting"}, "isLive": True, "originalViewCount": "259"}, 30000,
                 ("waiting", 259, 30.0)),  # never taken for a running premiere, whatever the language
                ({"viewCount": {"runs": [{"text": "Aktuell "}, {"text": "10.019"}, {"text": " Zuschauer"}]},
                  "isLive": True, "originalViewCount": "10019"}, 5000, ("watching", 10019, 5.0)),
                ({"viewCount": {"simpleText": "1.500.000 Aufrufe"}, "originalViewCount": "1500000"}, 5000,
                 ("views", 1_500_000, 5.0))):
            with mock.patch.object(yt, "_request", return_value=update(vc, ms)):
                r = client.live_count("SUPERCAR_01")
            self.assertEqual((r["kind"], r["n"], r["every"]), want)
        with mock.patch.object(yt, "_request", return_value=(200, json.dumps({"actions": []}))):
            self.assertIsNone(client.live_count("SUPERCAR_01"))  # nothing to read: the watch page takes over

    def test_recap_kept_when_the_campaign_ends(self):
        """The first 15 days stay on the New Songs tab for good, also once the next release overwrites the charts."""
        from unittest import mock
        from tracker import kworb, recap
        from tracker.util import now
        t, vid, tid = now(), "SUPERCAR_01", "T" * 22
        rel = t - 15 * 86400 - 3600
        up = {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": vid, "track_id": tid}
        self.db.set_setting("upcoming", up)
        self.db.upsert_yt_video(vid, title="SUPERCAR MV", song="SUPERCAR", kind="mv", tab="videos")
        self.db.upsert_track(tid, name="SUPERCAR", artists=[], playcount=2_000_000)
        for ts, v in ((rel + 600, 100_000), (rel + 86400, 4_000_000), (rel + 15 * 86400 - 1800, 11_000_000),
                      (rel + 15 * 86400 + 1800, 11_002_000)):
            self.db.record("y:" + vid, "views", v, ts)
        self.db.record("t:" + tid, "plays", 1_600_000, rel + 15 * 86400 + 900)
        dates = recap.chart_dates(rel)
        self.db.set_setting("premiere", {"vid": vid, "status": "over", "peak": 148_919})
        self.db.set_setting("new_song_data", {
            "yt_trending": {"ref": vid, "data": {"overall": [], "music": [], "best": {"overall": {"vn": 1}, "music": {}}}},
            "yt_world": {"ref": "ANOTHER_MV0", "data": {"best": 1}},  # another video's: never mixed in
            "sp_charts": {"ref": tid, "data": {"vn_days": [[dates[0], 44, 55_800], [dates[1], 5, 139_993]]}},
            "am_charts": {"ref": "SUPERCAR", "data": {"countries": [{"code": "vn", "pos": 25, "best": 2}], "of": 18,
                                                      "vn_days": {dates[0]: None, dates[2]: 2, dates[3]: 2}}}})
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming=up)
        engine = Engine(self.db, sp=None, notifier=None, settings=lambda: s, yt=None)
        with mock.patch.object(kworb, "fetch_track_countries", side_effect=[
                {"vn_days": [[dates[2], 21, 79_362]]}, {"vn_days": [[dates[14], 90, 40_000], ["2099-01-01", 1, 9]]}]) as fetch:
            engine._check_new_song(False)
            engine._check_new_song(False)  # asked again only after 3 hours, until day 15's chart is out
            self.assertEqual(fetch.call_count, 1)
            self.assertTrue(recap.build(self.db)[0]["spotify"]["pending"])
            with mock.patch.object(recap, "SETTLE_EVERY", 0):
                engine._check_new_song(False)
                engine._check_new_song(False)
            self.assertEqual(fetch.call_count, 2)
        # The owner announces the next song: its numbers take the place of SUPERCAR's, the recap does not change.
        before = self.app.new_song({}, {})["recaps"]
        self.app.save_settings({}, {"upcoming": {"title": "Next", "release_at": self.iso(t + 86400)}})
        self.db.set_setting("new_song_data", {})
        self.db.set_setting("premiere", {})
        d = self.app.new_song({}, {})
        self.assertEqual((d["state"], d["recaps"]), ("countdown", before))
        r = before[0]
        y, sp, am = r["youtube"], r["spotify"], r["apple"]
        self.assertEqual((r["title"], len(before), y["views"], y["first24h"]), ("SUPERCAR", 1, 11_001_000, 4_000_000))
        self.assertEqual((y["premiere"]["peak"], y["trending"]["overall"], y["world_best"]), (148_919, {"vn": 1}, None))
        self.assertEqual((sum(y["days"]), y["likes"]), (11_001_000, None))
        self.assertEqual([m["mark"] for m in y["milestones"]], [1_000_000, 5_000_000, 10_000_000])
        self.assertEqual((sp["plays"]["plays"], sp["pending"], sp["vn"]["days"], sp["vn"]["best"]["pos"]),
                         (1_600_000, False, 4, 5))
        self.assertEqual((am["vn"]["days"], am["vn"]["best_days"], am["vn"]["best"]), (2, 2, {"date": dates[2], "pos": 2}))

    def test_recap_of_a_song_replaced_early(self):
        """The next song is announced before the 15 days are over: the charts read so far are kept, the recap waits."""
        from tracker import recap
        from tracker.util import now
        rel = now() - 10 * 86400
        up = {"title": "One", "release_at": self.iso(rel), "yt_id": "ONE_MV_0001"}
        self.db.set_setting("upcoming", up)
        self.app.save_settings({}, {"upcoming": {"title": "Two", "release_at": self.iso(now() + 86400)}})
        self.assertEqual([r["title"] for r in self.db.get_setting("recaps").values()], ["One"])
        self.assertEqual(recap.build(self.db), [])

    def test_release_marks_first_week_and_campaign_end(self):
        from unittest import mock
        from tracker import kworb
        from tracker.util import now

        class Notes:
            alerts = []

            def alert(self, kind, level, title, body, **k):
                self.alerts.append((kind, title, body))

        t = now()
        rel, vid, tid = t - 8 * 86400, "SUPERCAR_01", "T" * 22
        up = {"title": "SUPERCAR", "release_at": self.iso(rel), "yt_id": vid, "track_id": tid}
        s = dict(DEFAULT_SETTINGS, main_artist_id=ME, upcoming=up)
        notes = Notes()
        engine = Engine(self.db, sp=None, notifier=notes, settings=lambda: s, yt=None)
        engine._yt_milestones({"id": vid, "song": "SUPERCAR", "pinned": 1, "published": None}, 900_000, 2_100_000, s)
        engine._yt_milestones({"id": "OLD_MV_0001", "song": "Old", "pinned": 1, "published": None}, 900_000, 2_100_000, s)
        engine._song_milestones(tid, "SUPERCAR", 900_000, 2_100_000, s, True, None)
        titles = [x[1] for x in notes.alerts]
        self.assertEqual(titles, ["🎬 SUPERCAR chạm 1.000.000 view YouTube",  # new MV: 1M, 5M, 10M…
                                  "🎬 Old chạm 2.000.000 view YouTube",       # others: unchanged (+1M under 10M)
                                  "🎶 SUPERCAR chạm 2.000.000 stream"])       # Spotify: every +1M
        self.assertIn("8 ngày sau khi ra mắt", notes.alerts[2][2])
        # Spotify's first 7 days: streams Spotify showed right after them, Peak 24h and best rank in Vietnam.
        self.db.set_setting("upcoming", up)
        self.db.upsert_track(tid, name="SUPERCAR", artists=[], playcount=4_000_000, pinned=1)
        for ts, v in ((rel + 86400, 900_000), (rel + 6 * 86400 + 3600, 3_000_000), (rel + 7 * 86400 + 1800, 3_400_000)):
            self.db.record("t:" + tid, "plays", v, ts)
        day = lambda k: self.iso(rel + k * 86400)[:10]
        self.db.set_setting("new_song_data", {"sp_charts": {"ref": tid, "checked_at": t, "data": {
            "date": day(7), "countries": [{"code": "vn", "pos": 2, "streams": 500_000}],
            "vn_days": [[day(0), 5, 150_000], [day(1), 1, 650_000], [day(2), 1, 640_000], [day(7), 2, 500_000]]}}})
        sp = self.app.new_song({}, {})["spotify"]
        self.assertEqual(sp["plays_7d"], {"plays": 3_400_000, "at": rel + 7 * 86400 + 1800})
        self.assertEqual((sp["week"]["days"], sp["week"]["streams"]), (3, 1_440_000))  # day 8 is not in the week
        self.assertEqual(sp["week"]["peak"], {"date": day(1), "pos": 1, "streams": 650_000})
        self.assertEqual(sp["week"]["best"]["date"], day(1))  # first day at #1
        # Day 16: the campaign is over — unpinned once, no more countdown cards, tracked like any other song.
        self.db.upsert_yt_video(vid, title="SUPERCAR MV", song="SUPERCAR", kind="mv", tab="videos", pinned=1)
        up["release_at"] = self.iso(t - 16 * 86400)
        self.db.set_setting("upcoming", up)
        with mock.patch.object(kworb, "fetch_track_countries", side_effect=kworb.KworbError("offline")):
            engine._check_new_song(False)
        self.assertEqual((self.db.track(tid)["pinned"], self.db.yt_video(vid)["pinned"]), (0, 0))
        self.assertIsNone(self.app._upcoming(self.app.settings()))

    def test_playlist_ids_in_chart_order(self):
        import json
        from unittest import mock
        from tracker import youtube as yt
        body = json.dumps({"contents": [{"lockupViewModel": {"contentId": "aaaaaaaaaaa", "contentType": "LOCKUP_CONTENT_TYPE_VIDEO"}},
                                        {"lockupViewModel": {"contentId": "PLx", "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST"}},
                                        {"lockupViewModel": {"contentId": "bbbbbbbbbbb", "contentType": "LOCKUP_CONTENT_TYPE_VIDEO"}}]})
        with mock.patch.object(yt, "_request", return_value=(200, body)):
            self.assertEqual(yt.YouTubeClient(min_interval=0).playlist_ids("PL1"), ["aaaaaaaaaaa", "bbbbbbbbbbb"])


class SocialTest(unittest.TestCase):
    """Social tab: followers and the latest posts on Facebook, Instagram, TikTok and X; Apple Music charts."""

    def setUp(self):
        from tracker.app import App
        self.tmp = tempfile.TemporaryDirectory()
        self.app = App(self.tmp.name)
        self.db = self.app.db

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_facebook_page_and_plugin(self):
        from tracker import social
        page = ('<meta name="description" content="M-TP. 14,494,903 followers &#xb7; 660,739 talking about this.">'
                '..."reaction_count":{"count":71460},"share_count":{"count":1039},"comments":{"total_count":3234}')
        self.assertEqual(social.parse_fb_page(page), {"followers": 14_494_903, "talking": 660_739, "latest": {
            "reactions": 71_460, "comments": 3_234, "shares": 1_039}})
        ts = 1_796_000_000
        dom = ("<div>M-TP</div><svg><path/></svg><span>2d</span><div>Official Teaser | SUPERCAR</div>"
               "<span>71.4K</span><span>3.2K</span><span>1K</span><div>See more on Facebook</div>"
               "<div>M-TP</div><span>3d</span><span>117.9K</span><span>4.4K</span><span>587</span>")
        posts = social.parse_fb_plugin(dom, "M-TP", ts)
        self.assertEqual([(p["at"], p["text"], p["reactions"], p["comments"], p["shares"]) for p in posts],
                         [(ts - 2 * 86400, "Official Teaser | SUPERCAR", 71_400, 3_200, 1_000),
                          (ts - 3 * 86400, "", 117_900, 4_400, 587)])
        latest = {"reactions": 71_460, "comments": 3_234, "shares": 1_039}
        self.assertTrue(social.merge_fb_latest(posts, latest))  # the newest post gets the page's exact numbers
        self.assertEqual((posts[0]["reactions"], posts[0]["shares"], posts[0]["rounded"]), (71_460, 1_039, False))
        self.assertFalse(social.merge_fb_latest(posts, {"reactions": 120, "comments": 4, "shares": 0}))  # a new post

    def test_new_facebook_post_listed_at_the_next_run(self):
        """3/12: a new post (22.2K reactions) waited for the hourly list while the newest listed one had 67.5K.
        Page numbers that fit no listed post now mean a new post: the list is read again right away."""
        from unittest import mock
        from tracker import engine as eng, social
        newest = {"id": "p1", "at": 1, "text": "Cảm xúc", "reactions": 67_507, "comments": 3_130, "shares": 544,
                  "rounded": False}
        engine = Engine(self.db, sp=None, notifier=None, settings=lambda: dict(DEFAULT_SETTINGS))
        reads = []

        def plugin(handle, name, latest):
            reads.append(latest)
            return [dict(newest, id="p2", text="Còn 3 tiếng nữa thôi", reactions=22_200, rounded=True), newest]

        for page_latest, expect_read in (({"reactions": 67_600, "comments": 3_131, "shares": 545}, False),  # same post
                                         ({"reactions": 22_210, "comments": 900, "shares": 283}, True)):   # a new one
            s = {"latest": [dict(newest)], "posts_at": eng.now() - 20 * 60}  # listed 20 minutes ago
            page = {"name": "M-TP", "followers": 14_494_903, "talking": 660_000, "latest": page_latest}
            reads.clear()
            with mock.patch.object(social, "fetch_facebook", return_value=page), \
                    mock.patch.object(social, "fetch_facebook_posts", side_effect=plugin):
                out = engine._social_facebook("MTP.Fan", s, False)
            self.assertEqual(bool(reads), expect_read)
            self.assertEqual(out["latest"][0]["text"], "Còn 3 tiếng nữa thôi" if expect_read else "Cảm xúc")

    def test_tiktok_pages(self):
        from tracker import social
        data = {"__DEFAULT_SCOPE__": {"webapp.user-detail": {"userInfo": {
            "user": {"nickname": "Son Tung M-TP"},
            "statsV2": {"followerCount": "6946791", "heartCount": "86760244", "videoCount": "143"}}}}}
        dom = ('<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">%s</script>'
               '<a href="/@capyboiii_7/video/7000000000000000001">pinned</a>'
               '<a href="/@capyboiii_7/video/7711978536692632853">new</a>' % json.dumps(data))
        prof = social.parse_tt_profile(dom)
        self.assertEqual((prof["followers"], prof["likes"], prof["posts"]), (6_946_791, 86_760_244, 143))
        self.assertEqual(prof["video_ids"], ["7711978536692632853", "7000000000000000001"])  # newest first
        self.assertAlmostEqual(social.tt_video_time("7711978536692632853"), 1_795_584_933, delta=60)  # posted at

    def test_tiktok_plain_request_first_chrome_only_for_the_bot_check(self):
        from unittest import mock
        from tracker import social
        page = '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">{}</script>'
        with mock.patch.object(social, "http_get", return_value=(200, page)), \
                mock.patch.object(social, "render") as chrome:
            self.assertEqual(social._tt_page("https://www.tiktok.com/@x"), page)
        chrome.assert_not_called()
        with mock.patch.object(social, "http_get", return_value=(200, "<html>bot check</html>")), \
                mock.patch.object(social, "render", return_value=page) as chrome:
            self.assertEqual(social._tt_page("https://www.tiktok.com/@x"), page)
        chrome.assert_called_once()
        with mock.patch.object(social, "http_get", side_effect=social.Blocked("429")), \
                mock.patch.object(social, "render") as chrome, self.assertRaises(social.Blocked):
            social._tt_page("https://www.tiktok.com/@x")
        chrome.assert_not_called()  # told "too many requests": no second try

    def test_social_network_rests_when_told_too_many_requests(self):
        from unittest import mock
        from tracker import engine as eng, social
        engine = Engine(self.db, sp=None, notifier=None, settings=lambda: {"social": {"threads": "x"}})
        engine._status = lambda **kw: None
        engine._apple_vn = lambda s, force: {}
        self.db.set_setting("social_state", {"threads": {"handle": "x", "followers": 5}})
        t0 = t = eng.now()
        with mock.patch.object(engine, "_social_threads", side_effect=social.Blocked("429")) as read, \
                mock.patch.object(eng, "now", side_effect=lambda: t):
            for after, calls, rest in ((0, 1, 3600), (3599, 1, None), (3601, 2, 7200), (3601 + 7199, 2, None)):
                t = t0 + after
                engine._check_social(False)
                self.assertEqual(read.call_count, calls)
                s = self.db.get_setting("social_state", {})["threads"]
                self.assertEqual(s["followers"], 5)  # the last number stays
                if rest:
                    self.assertEqual(s["rest"]["until"], t + rest)

    def test_instagram_signed_in_queries(self):
        from tracker import social

        def node(code, at, likes, owner="252970043", user="sontungmtp", pinned=False):
            return {"node": {"code": code, "taken_at": at, "like_count": likes, "comment_count": 10, "media_type": 2,
                             "product_type": "clips", "caption": {"text": "Hi"}, "user": {"pk": owner, "username": user},
                             "timeline_pinned_user_ids": ["252970043"] if pinned else []}}
        posts = {"data": {"xdt_api__v1__feed__user_timeline_graphql_connection": {"edges": [
            node("OLD", 100, 5, pinned=True), node("NEW", 300, 7), node("BRAND", 200, 9, owner="1", user="brand")]}}}
        owner, latest = social.parse_ig_posts(posts, "sontungmtp")
        self.assertEqual(owner, "252970043")
        self.assertEqual([(p["id"], p["pinned"], p["collab"], p["reel"]) for p in latest],
                         [("NEW", False, False, True), ("BRAND", False, True, True), ("OLD", True, False, True)])
        user = {"data": {"user": {"follower_count": 8_189_485, "following_count": 0, "media_count": 40,
                                  "full_name": "Sơn Tùng M-TP"}}}
        self.assertEqual(social.parse_ig_user(user)["followers"], 8_189_485)
        self.assertEqual(social.ig_code_time("DgJup_rB_tQ") // 60, 1_795_582_800 // 60)

    def test_instagram_keeps_exact_numbers_when_the_login_is_refused(self):
        from unittest import mock
        from tracker import engine as eng, social
        alerts = []

        class Notifier:
            def alert(self, *args, **kw):
                alerts.append(args[2])

        engine = Engine(self.db, sp=None, notifier=Notifier(), settings=self.app.settings)
        old = {"handle": "sontungmtp", "followers": 8_189_485, "exact": True, "checked_at": 1, "latest": [{"id": "A"}]}
        with mock.patch.object(social, "ig_session", return_value={"cookie": "sessionid=1"}), \
                mock.patch.object(social, "fetch_instagram", side_effect=social.IgLoginError("bị từ chối")), \
                mock.patch.object(social, "fetch_instagram_embed") as embed:
            s = engine._social_instagram("sontungmtp", dict(old), False)
        embed.assert_not_called()
        self.assertEqual((s["followers"], s["latest"]), (8_189_485, [{"id": "A"}]))
        self.assertGreater(s["retry_at"], eng.now() + eng.IG_RETRY_SECONDS - 60)
        self.assertEqual(len(alerts), 1)
        # The same login within 3 hours: left alone. A new login (IG_SESSION replaced): tried at once.
        fresh = {"name": "Sơn Tùng M-TP", "followers": 8_190_000, "following": 0, "posts": 41, "latest": [{"id": "B"}]}
        with mock.patch.object(social, "ig_session", return_value={"cookie": "sessionid=1"}), \
                mock.patch.object(social, "fetch_instagram", return_value=fresh) as fetch:
            s = engine._social_instagram("sontungmtp", s, False)
        fetch.assert_not_called()
        with mock.patch.object(social, "ig_session", return_value={"cookie": "sessionid=2"}), \
                mock.patch.object(social, "fetch_instagram", return_value=fresh) as fetch:
            s = engine._social_instagram("sontungmtp", s, False)
        fetch.assert_called_once()
        self.assertEqual((s["followers"], s["retry_at"], s["login_error"], s["login_key"]), (8_190_000, None, None, None))

    def test_x_timeline_and_login(self):
        from unittest import mock
        from tracker import social

        def tweet(tid, at, likes, user="42", reply=None, repost=False):
            lg = {"user_id_str": user, "created_at": at, "full_text": "Hi https://t.co/abc", "favorite_count": likes,
                  "retweet_count": 2, "reply_count": 3, "quote_count": 4, "bookmark_count": 5}
            if reply:
                lg["in_reply_to_status_id_str"] = reply
            if repost:
                lg["retweeted_status_result"] = {"result": {}}
            return {"tweet_results": {"result": {"rest_id": tid, "legacy": lg, "views": {"count": "1000"}}}}
        data = {"data": {"user": {"result": {"timeline": {"timeline": {"instructions": [
            {"type": "TimelinePinEntry", "entry": {"content": {"itemContent": tweet("1", "Mon Jan 05 10:00:00 +0000 2026", 9)}}},
            {"type": "TimelineAddEntries", "entries": [
                {"content": {"items": [{"item": {"itemContent": tweet("3", "Fri Nov 27 13:10:00 +0000 2026", 672)}},
                                       {"item": {"itemContent": tweet("4", "Fri Nov 27 13:12:00 +0000 2026", 65, reply="3")}}]}},
                {"content": {"itemContent": tweet("2", "Thu Nov 26 05:06:00 +0000 2026", 788)}},
                {"content": {"itemContent": tweet("5", "Thu Nov 26 06:00:00 +0000 2026", 1, repost=True)}},
                {"content": {"itemContent": tweet("6", "Thu Nov 26 07:00:00 +0000 2026", 1, user="99")}}]}]}}}}}}
        posts = social.parse_x_timeline(data, "42", "sontungmtp777")
        self.assertEqual([(p["id"], p["pinned"]) for p in posts], [("3", False), ("2", False), ("1", True)])
        self.assertEqual((posts[0]["text"], posts[0]["likes"], posts[0]["views"]), ("Hi", 672, 1000))
        self.assertEqual(posts[0]["url"], "https://x.com/sontungmtp777/status/3")
        login = '{"cookie": "auth_token=a; ct0=b; cf_clearance=c; twid=d", "ua": "UA", "bearer": "Bearer k"}'
        with mock.patch.dict(os.environ, {"X_SESSION": login}):
            sess = social.x_session()
        self.assertEqual((sess["cookie"], sess["ct0"]), ("auth_token=a; ct0=b; twid=d", "b"))  # never Cloudflare's
        with mock.patch.dict(os.environ, {"X_SESSION": '{"cookie": "ct0=b"}'}):
            self.assertIsNone(social.x_session())  # not signed in

    def test_tiktok_older_cached_count_and_x_follower_hiccup(self):
        from unittest import mock
        from tracker import engine as eng, social
        engine = Engine(self.db, sp=None, notifier=None, settings=self.app.settings)
        t = eng.now()
        prof = lambda n: {"followers": n, "likes": 1, "posts": 143, "name": "Son Tung M-TP", "video_ids": []}
        s = {"handle": "capyboiii_7", "followers": 6_946_794, "followers_at": t - 600, "checked_at": t - 600,
             "posts": 143, "posts_at": t, "latest": [{"id": "1"}]}
        with mock.patch.object(social, "fetch_tiktok", return_value=prof(6_945_197)):
            s = engine._social_tiktok("capyboiii_7", s, False)
        self.assertEqual(s["followers"], 6_946_794)  # an older cached (lower) count from TikTok: ignored
        with mock.patch.object(social, "fetch_tiktok", return_value=prof(6_946_900)):
            s = engine._social_tiktok("capyboiii_7", s, False)
        self.assertEqual(s["followers"], 6_946_900)  # higher: always taken
        s["followers_at"] = t - eng.TT_STALE_SECONDS - 1
        with mock.patch.object(social, "fetch_tiktok", return_value=prof(6_946_000)):
            s = engine._social_tiktok("capyboiii_7", s, False)
        self.assertEqual(s["followers"], 6_946_000)  # lower for more than 2 hours: a real drop

        x = {"handle": "sontungmtp777", "followers": 184_514, "user_id": "42", "checked_at": t - 900, "posts_at": 0}
        with mock.patch.object(social, "fetch_x", side_effect=social.SocialError("FxTwitter trả lỗi HTTP 404")), \
                mock.patch.object(social, "x_session", return_value={"cookie": "x"}), \
                mock.patch.object(social, "fetch_x_posts", return_value=[{"id": "9", "likes": 5}]):
            x = engine._social_x("sontungmtp777", x, False)
        self.assertEqual((x["followers"], x["checked_at"], x["latest"]), (184_514, t - 900, [{"id": "9", "likes": 5}]))
        self.assertIn("404", x["_error"])  # shown on the page; the last count stays

    def test_threads_profile_page(self):
        from tracker import social

        def thread(code, at, likes, user="sontungmtp"):
            post = {"code": code, "taken_at": at, "like_count": likes, "caption": {"text": "Hi"}, "user": {"username": user},
                    "text_post_app_info": {"direct_reply_count": 247, "repost_count": 373, "quote_count": 33,
                                           "reshare_count": 69, "pinned_post_info": {"is_pinned_to_profile": False}}}
            follow_up = {"post": dict(post, code=code + "x", like_count=1)}  # the author's own follow-up: not a post
            return {"thread_items": [{"post": post}, follow_up]}
        data = {"user": {"username": "sontungmtp", "full_name": "Sơn Tùng M-TP", "follower_count": 821_238},
                "edges": [thread("NEW", 200, 2923), thread("REPOST", 150, 9, user="someone"), thread("OLD", 100, 6135)]}
        page = ('<meta content="821.2K Followers &#x2022; 21 Threads. See the latest conversations." name="description">'
                '<script type="application/json" data-sjs>%s</script>' % json.dumps(data))
        d = social.parse_threads(page, "sontungmtp")
        self.assertEqual((d["followers"], d["posts"], d["name"]), (821_238, 21, "Sơn Tùng M-TP"))
        self.assertEqual([p["id"] for p in d["latest"]], ["NEW", "OLD"])
        self.assertEqual((d["latest"][0]["likes"], d["latest"][0]["replies"], d["latest"][0]["shares"]), (2923, 247, 69))
        self.assertEqual(d["latest"][0]["url"], "https://www.threads.com/@sontungmtp/post/NEW")
        rounded = social.parse_threads('<meta name="description" content="821.2K Followers • 21 Threads.">', "sontungmtp")
        self.assertEqual((rounded["followers"], rounded["followers_text"], rounded["latest"]), (None, "821.2K", []))

    def test_apple_chart_page(self):
        from tracker import social
        page = ('<span class="pagetitle">Vietnam Apple Music Top Songs | 03:44 EST | <a href="/charts/">All charts</a>'
                '</span><table><tbody>\n<tr><td>1</td><td>=</td><td class="mp text"><div>OSAD &amp; Hà An Huy - Như Một '
                'Người Rưng</div></td></tr>\n<tr><td>141</td><td>+16</td><td class="mp text"><div>Sơn Tùng M-TP &amp; '
                'Tyga - Come My Way</div></td></tr></tbody></table>')
        chart = social.parse_apple_chart(page)
        self.assertEqual(chart["updated"], "03:44 EST")
        self.assertEqual(chart["rows"][1], {"pos": 141, "change": "+16", "artist": "Sơn Tùng M-TP & Tyga",
                                            "title": "Come My Way"})

    def test_posts_keep_their_numbers_after_leaving_the_latest_five(self):
        from tracker import posts
        day = 1_798_441_200  # 2026-12-28 14:00 in Vietnam
        a = {"id": "A", "at": day - 9000, "text": "Một", "likes": 100, "comments": 5, "rounded": False}
        self.assertEqual(posts.keep(self.db, "instagram", [a], day, 1000), 1)
        posts.keep(self.db, "instagram", [dict(a, likes=150, comments=None)], day + 3600, 1000)   # same day
        posts.keep(self.db, "instagram", [dict(a, likes=200)], day + 86400, 2000)
        posts.keep(self.db, "instagram", [dict(a, likes=1)], day, 1000)                            # an older reading
        posts.keep(self.db, "instagram", [{"id": "B", "at": day + 90000, "likes": 7}], day + 2 * 86400, 2000)
        v = self.app.social_posts({}, {}, "instagram")
        self.assertEqual([p["id"] for p in v["posts"]], ["B", "A"])
        old = v["posts"][1]
        self.assertEqual((old["likes"], old["seen"], old["interactions"]), (200, day + 86400, 205))
        self.assertAlmostEqual(old["er"], 205 / 2000)
        self.assertEqual(old["days"], [["2026-12-28", 150, 5], ["2026-12-29", 200, 5]])

    def test_facebook_posts_without_an_id_are_recognised(self):
        from tracker import posts
        day = 1_798_441_200
        p = lambda text, at, n: {"text": text, "at": at, "reactions": n, "comments": 1, "shares": 1, "rounded": True}
        posts.keep(self.db, "facebook", [p("Xin chào", day - 7200, 10), p("", day - 9000, 3)], day, 100)
        posts.keep(self.db, "facebook", [p("Xin chào", day - 20000, 20), p("", day - 5 * 86400, 4)], day + 86400, 100)
        posts.keep(self.db, "facebook", [p("Xin chào", day + 20 * 86400, 1)], day + 20 * 86400, 100)  # reused words
        rows = self.app.social_posts({}, {}, "facebook")["posts"]
        self.assertEqual(sorted(r["reactions"] for r in rows), [1, 3, 4, 20])
        self.assertEqual(next(r for r in rows if r["reactions"] == 20)["at"], day - 7200)  # its first, closest date

    def test_the_update_keeps_every_post_a_network_lists(self):
        from unittest import mock
        from tracker import social
        listed = [{"id": "P%d" % i, "at": 1_798_000_000 - i, "text": "t", "likes": i, "replies": 0, "rounded": False}
                  for i in range(8)]
        s = dict(DEFAULT_SETTINGS, social={"threads": "sontungmtp"})
        engine = Engine(self.db, sp=mock.Mock(request_count=0), notifier=mock.Mock(), settings=lambda: s)
        page = {"name": "x", "followers": 100, "followers_text": None, "posts": 8, "latest": listed}
        with mock.patch.object(social, "fetch_threads", return_value=page), \
                mock.patch.object(social, "fetch_apple_chart", return_value={"updated": None, "rows": []}):
            engine._check_social(True)
        state = self.db.get_setting("social_state")["threads"]
        self.assertEqual((len(state["latest"]), "_posts" in state, state["error"]), (5, False, None))
        self.assertEqual(len(self.app.social_posts({}, {}, "threads")["posts"]), 8)

    def test_social_growth_is_unknown_when_not_read_for_long(self):
        from tracker.util import now
        t = now()
        for ago, v in ((25, 8_185_000), (17, 8_186_374)):
            self.db.record("so:instagram", "followers", v, t - ago * 86400)
        for age, stale in ((17 * 86400, True), (5 * 3600, False)):
            self.db.set_setting("social_state", {"instagram": {"handle": "sontungmtp", "followers": 8_186_374, "exact": True,
                                                               "checked_at": t - age, "latest": []}})
            n = next(x for x in self.app.social({}, {})["networks"] if x["key"] == "instagram")
            self.assertEqual((n["stale"], n["gain_24h"] is None, n["gain_7d"] is None), (stale, stale, stale))
            self.assertEqual(n["followers"], 8_186_374)

    def test_social_view_growth_and_engagement_rate(self):
        from tracker.util import now
        t = now()
        for ts, v in ((t - 8 * 86400, 1_000_000), (t - 86400, 1_007_000), (t, 1_010_000)):
            self.db.record("so:instagram", "followers", v, ts)
        self.db.set_setting("social_state", {"instagram": {
            "handle": "sontungmtp", "followers": 1_010_000, "exact": True, "checked_at": t,
            "latest": [{"id": "A", "likes": 9_000, "comments": 1_100}, {"id": "B", "likes": 4_900, "comments": 150}]}})
        nets = {x["key"]: x for x in self.app.social({}, {})["networks"]}
        self.assertEqual(list(nets), ["facebook", "instagram", "tiktok", "x", "threads"])  # every account, N/A until read
        n = nets["instagram"]
        self.assertEqual((n["key"], n["gain_24h"], n["gain_7d"]), ("instagram", 3_000, 9_000))  # 7 days ago: 1.001.000 (interpolated)
        self.assertEqual([p["interactions"] for p in n["latest"]], [10_100, 5_050])
        self.assertAlmostEqual(n["latest"][0]["er"], 0.01)
        self.assertAlmostEqual(n["er"], 0.0075)
        self.db.record("so:x", "followers", 184_514, t - 3600)  # read again an hour later, unchanged: +0, not N/A
        st = self.db.get_setting("social_state")
        st["x"] = {"handle": "sontungmtp777", "followers": 184_514, "exact": True, "checked_at": t, "latest": []}
        self.db.set_setting("social_state", st)
        x = {n["key"]: n for n in self.app.social({}, {})["networks"]}["x"]
        self.assertEqual((x["gain_24h"], x["span_24h"]), (0, 3600))

    def test_config_accepts_links_or_names(self):
        from tracker.config import _social
        self.assertEqual(_social({"facebook": "https://www.facebook.com/MTP.Fan", "instagram": "@sontungmtp",
                                  "tiktok": "https://www.tiktok.com/@capyboiii_7?lang=vi", "x": "https://x.com/sontungmtp777",
                                  "threads": "https://www.threads.com/@sontungmtp"}),
                         {"facebook": "MTP.Fan", "instagram": "sontungmtp", "tiktok": "capyboiii_7", "x": "sontungmtp777",
                          "threads": "sontungmtp"})


class PublishTest(unittest.TestCase):
    def test_assets_linked_with_their_version(self):
        """A deploy that changes app.css/app.js links them under a new name, so phones that kept the old
        files load the new ones (GitHub Pages lets browsers keep them for 10 minutes)."""
        import re
        import shutil
        from tracker import publish
        from tracker.web import WEB_ROOT

        def build(out, css_extra=""):
            shutil.copytree(WEB_ROOT, out)
            open(os.path.join(out, "config.js"), "w").write("window.ST_CONFIG = {};\n")
            if css_extra:
                open(os.path.join(out, "css", "app.css"), "a").write(css_extra)
            publish._version_assets(out)
            publish._write_private_page(out)
            pages = [open(os.path.join(out, p), encoding="utf-8").read() for p in ("index.html", "rieng.html")]
            return [re.findall(r'(?:href|src)="((?:css/app\.css|js/app\.js|config\.js)\?v=[0-9a-f]{10})"', p) for p in pages]

        with tempfile.TemporaryDirectory() as tmp:
            first = build(os.path.join(tmp, "a"))
            again = build(os.path.join(tmp, "b"))
            changed = build(os.path.join(tmp, "c"), "\n/* new */\n")
        self.assertEqual(len(first[0]), 3)
        self.assertEqual(first[0], first[1])                       # rieng.html links the same files
        self.assertEqual(first, again)                             # same files: same names (still cached)
        self.assertNotEqual(first[0][0], changed[0][0])            # new stylesheet: new name
        self.assertEqual(first[0][1:], changed[0][1:])


if __name__ == "__main__":
    unittest.main()
