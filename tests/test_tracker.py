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


if __name__ == "__main__":
    unittest.main()
