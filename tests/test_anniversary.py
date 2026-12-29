import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import anniversary  # noqa: E402
from tracker.db import DB  # noqa: E402
from tracker.publish import PUBLIC_ALERT_KINDS  # noqa: E402

ME = "A" * 22
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def vn(*a):
    return int(datetime(*a, tzinfo=anniversary.VN).timestamp())


class Notes:
    def __init__(self, db):
        self.db, self.sent = db, []

    def alert(self, kind, level, title, body="", dedupe=None, **kw):
        row = self.db.add_alert(kind, level, title, body, dedupe)
        if row:
            self.sent.append(title)
        return row


class AnniversaryTest(unittest.TestCase):
    CONF = {"list": [{"title": "Lạc Trôi", "what": "MV", "date": "2017-01-01", "track": "t1", "video": "v1"}],
            "old_uploads": ["old"], "unsure": []}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(os.path.join(self.tmp.name, "t.db"))
        self.db.x("INSERT INTO tracks(id, name, playcount, added_at, last_checked_at) VALUES('t1', 'Lạc Trôi', 20, 1, 5)")
        self.db.x("INSERT INTO artist_tracks(artist_id, track_id, role) VALUES(?, 't1', 'solo')", (ME,))
        # Midnight on 1/1 in Vietnam is still 31/12 on YouTube's page.
        self.video("v1", "Lạc Trôi", "mv", vn(2017, 1, 1), 300)

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def video(self, vid, song, kind, at, views):
        self.db.upsert_yt_video(vid, title=song, song=song, kind=kind, tab="videos", published_at=at, views=views,
                                last_checked_at=6)

    def rows(self, ts):
        return anniversary.upcoming(self.db, ME, ts, self.CONF)

    def test_next_anniversary_with_todays_numbers(self):
        a, = self.rows(vn(2026, 12, 29, 12))
        self.assertEqual((a["next"], a["days"], a["years"], a["views"], a["streams"]), ("2027-01-01", 3, 10, 300, 20))
        self.assertEqual(a["next_at"], vn(2027, 1, 1))
        self.assertEqual(self.rows(vn(2027, 1, 1, 23, 59))[0]["days"], 0)  # still there on the day itself
        self.assertEqual(self.rows(vn(2027, 1, 2))[0]["years"], 11)

    def test_new_mvs_come_in_by_themselves_in_vietnam_time(self):
        self.video("v2", "SUPERCAR", "mv", vn(2026, 12, 3, 20), 9)
        self.video("v3", "Chưa rõ giờ", "mv", None, 9)
        self.video("v4", "Lạc Trôi (Karaoke Version)", "version", vn(2017, 1, 3), 9)
        self.video("v5", "Lạc Trôi (Triple D Remix)", "remix", vn(2017, 9, 8), 9)
        self.video("v6", "Nơi Này Có Anh (Remix)", "visualizer", vn(2023, 9, 20), 9)
        self.video("old", "Nắng Ấm Xa Dần", "mv", vn(2016, 7, 25), 9)
        self.assertEqual([(a["what"], a["title"], a["next"], a["years"]) for a in self.rows(vn(2026, 12, 29))],
                         [("MV", "Lạc Trôi", "2027-01-01", 10), ("Bản remix", "Lạc Trôi (Triple D Remix)", "2027-09-08", 10),
                          ("Bản remix", "Nơi Này Có Anh (Remix)", "2027-09-20", 4), ("MV", "SUPERCAR", "2027-12-03", 1)])

    def test_special_days_and_works_without_figures(self):
        from unittest import mock
        conf = {"list": [{"title": "Album", "what": "Album", "date": "2017-10-07"}],
                "special": [{"title": "Sinh nhật", "day": "07-05"}, {"title": "Ngày debut", "day": "10-07", "since": 2012}]}
        rows = anniversary.upcoming(self.db, ME, vn(2027, 7, 4, 9), conf)
        self.assertEqual([(a["title"], a["next"], a["years"], a["released"]) for a in rows if a["title"] != "Lạc Trôi"],
                         [("Sinh nhật", "2027-07-05", 0, None), ("Ngày debut", "2027-10-07", 15, "2012-10-07"),
                          ("Album", "2027-10-07", 10, "2017-10-07")])
        notes = Notes(self.db)
        with mock.patch.object(anniversary, "load", return_value=conf):
            anniversary.remind(self.db, notes, ME, vn(2027, 7, 4, 9))
            anniversary.remind(self.db, notes, ME, vn(2027, 9, 30, 9))
        self.assertEqual(notes.sent, ["🎂 Ngày mai: Sinh nhật (05/07/2027)", "🎂 Còn 7 ngày: Ngày debut tròn 15 năm (07/10/2027)",
                                      "🎂 Còn 7 ngày: Album Album tròn 10 năm (07/10/2027)"])

    def test_released_on_29_february(self):
        self.assertEqual(anniversary._in_year(date(2028, 2, 29), 2029), date(2029, 2, 28))

    def test_reminds_a_week_and_a_day_before_never_at_night(self):
        from unittest import mock
        notes = Notes(self.db)
        with mock.patch.object(anniversary, "load", return_value=self.CONF):
            run = lambda *a: anniversary.remind(self.db, notes, ME, vn(*a))
            self.assertEqual(run(2026, 12, 24, 12), 0)       # 8 days before
            self.assertEqual(run(2026, 12, 25, 3), 0)        # 7 days before, at night
            self.assertEqual(run(2026, 12, 25, 8), 1)
            self.assertEqual(run(2026, 12, 29, 9), 0)        # already told
            self.assertEqual(run(2026, 12, 31, 9), 1)
            self.assertEqual(run(2026, 12, 31, 10) + run(2027, 1, 1, 9), 0)
        self.assertEqual(notes.sent, ["🎂 Còn 7 ngày: MV Lạc Trôi tròn 10 năm (01/01/2027)",
                                      "🎂 Ngày mai: MV Lạc Trôi tròn 10 năm (01/01/2027)"])
        self.assertNotIn("anniversary", PUBLIC_ALERT_KINDS)

    def test_config_is_complete(self):
        conf = anniversary.load()
        for e in conf["list"]:
            date.fromisoformat(e["date"])
            self.assertIn(e["what"], ("MV", "Bài hát", "Lyrics video", "Bản remix", "Album", "EP", "Phim và album"))
            self.assertTrue(e["source"], e["title"])
            if e.get("cover", "").startswith("assets/"):
                self.assertTrue(os.path.exists(os.path.join(WEB, e["cover"])), e["cover"])
        for e in conf["special"]:
            date.fromisoformat("%d-%s" % (e.get("since", 2000), e["day"]))
            self.assertTrue(e["title"] and e["source"])
            self.assertTrue(not e.get("photo") or os.path.exists(os.path.join(WEB, "assets", e["photo"])))
        ids = [(e.get("video") or e.get("track") or e["title"], e["date"]) for e in conf["list"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_exact_moment_from_the_official_api(self):
        from unittest import mock
        from tracker import youtube as yt
        body = json.dumps({"items": [
            {"id": "a", "snippet": {"publishedAt": "2016-12-31T17:00:01Z"}, "statistics": {}},
            {"id": "b", "snippet": {"publishedAt": "2026-11-28T03:00:00Z"}, "statistics": {},
             "liveStreamingDetails": {"actualStartTime": "2026-12-03T13:00:05Z", "actualEndTime": "2026-12-03T13:10:00Z"}}]})
        with mock.patch.object(yt, "_request", return_value=(200, body)):
            out = yt.YouTubeClient(api_key="k").api_stats(["a", "b"])
        self.assertEqual(out["a"]["published_at"], vn(2017, 1, 1, 0, 0, 1))
        self.assertEqual(out["b"]["published_at"], vn(2026, 12, 3, 20, 0, 5))


if __name__ == "__main__":
    unittest.main()
