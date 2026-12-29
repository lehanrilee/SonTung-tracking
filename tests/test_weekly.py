import json
import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import publish, social, tiktok, weekly  # noqa: E402
from tracker.app import App  # noqa: E402
from tracker.weekly import DAY, HOUR, VN, WEEK  # noqa: E402

ME = "5dfZ5uSmzR7VQK0udbAVpf"
SONG = "S" * 22


def at(text):
    return int(datetime.strptime(text, "%d/%m/%Y %H:%M").replace(tzinfo=VN).timestamp())


MONDAY = at("28/12/2026 00:00")


class Notes:
    def __init__(self):
        self.sent = []

    def alert(self, kind, level, title, body="", **kw):
        self.sent.append((kind, title, body, kw.get("dedupe")))


class WeeklyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.dir.name)
        self.db = self.app.db
        self.asked, real = [], social.http_bytes
        social.http_bytes = lambda url, timeout=20: self.asked.append(url) or b"\xff\xd8" + url.encode()
        self.addCleanup(setattr, social, "http_bytes", real)
        self.db.upsert_artist(ME, name="Sơn Tùng M-TP", role="main")
        self.db.upsert_track(SONG, name="SUPERCAR", artists=[{"id": ME}])
        self.db.link_track(ME, SONG, "solo")

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def series(self, entity, metric, pts):
        for i, (ts, v) in enumerate(pts):
            self.db.x("INSERT INTO series VALUES(?,?,?,?,?)", (entity, metric, ts, v, "change" if i else "initial"))

    def daily(self, last=MONDAY, hour=4):
        """Spotify's count every morning at 04:00, +100 a day for the total and +10 for the song."""
        days = range(-21, 1)
        self.series("a:" + ME, "total", [(last + d * DAY + hour * HOUR, 10_000 + 100 * d) for d in days])
        self.series("t:" + SONG, "plays", [(last + d * DAY + hour * HOUR, 1_000 + 10 * d) for d in days])

    def test_week_starts_on_monday_in_vietnam(self):
        self.assertEqual(weekly.monday(at("28/12/2026 00:00")), MONDAY)
        self.assertEqual(weekly.monday(at("27/12/2026 23:59")), MONDAY - WEEK)
        self.assertEqual(weekly.monday(at("03/01/2027 12:00")), MONDAY)

    def test_written_once_after_eight_on_monday(self):
        self.daily()
        n = Notes()
        run = lambda t: weekly.run(self.db, n, ME, "UC", t)
        run(MONDAY - DAY)  # the week before: its own bulletin
        self.assertEqual([s[3] for s in n.sent], ["weekly:2026-12-14"])
        self.assertIsNone(run(MONDAY + weekly.OPEN - 60))
        r = run(MONDAY + weekly.OPEN + 60)
        self.assertEqual((r["from"], r["to"]), ("2026-12-21", "2026-12-27"))
        self.assertEqual((r["spotify"]["total"]["gain"], r["spotify"]["total"]["prev"]), (700, 700))
        self.assertEqual([(s["name"], s["gain"]) for s in r["songs"]], [("SUPERCAR", 70)])
        self.assertIsNone(run(MONDAY + 2 * DAY))
        self.assertEqual(len(n.sent), 2)
        self.assertIn("Tuần 21/12 – 27/12/2026", r["text"])
        self.assertEqual([x["id"] for x in weekly.view(self.db)["reports"]], ["2026-12-21", "2026-12-14"])

    def test_ready_before_nine_then_completed_when_spotify_is_late(self):
        self.daily(MONDAY - DAY)  # nothing on Monday morning yet
        n = Notes()
        run = lambda t: weekly.run(self.db, n, ME, "UC", t)
        r = run(MONDAY + weekly.OPEN + 60)
        self.assertEqual((r["spotify"]["total"]["gain"], r["spotify_missing"], r["days"]), (600, ["end"], None))
        self.assertTrue(any("thiếu một ngày" in x for x in r["notes"]))
        self.assertIn("chưa có số Chủ nhật", n.sent[0][2])
        run(MONDAY + 9 * HOUR)
        self.assertEqual((len(n.sent), self.db.get_setting("weekly_reports")), (1, [r]))  # still nothing: left alone
        self.db.record("a:" + ME, "total", 10_100, MONDAY + 11 * HOUR)
        self.db.record("t:" + SONG, "plays", 1_010, MONDAY + 11 * HOUR + 300)  # the song follows in the next update
        run(MONDAY + 11 * HOUR + 60)
        run(MONDAY + 11 * HOUR + 16 * 60)
        full = self.db.get_setting("weekly_reports")[0]
        self.assertEqual((full["spotify"]["total"]["gain"], full["spotify_missing"], full["days"]), (700, [], [100] * 7))
        self.assertEqual((full["songs"][0]["gain"], full["completed_at"]), (70, MONDAY + 11 * HOUR + 60))
        self.assertFalse(any("thiếu một ngày" in x for x in full["notes"]))
        self.assertIn("+700", full["text"])
        self.assertEqual((full["made_at"], full["youtube"], full["tiktok"]), (r["made_at"], r["youtube"], r["tiktok"]))
        self.assertEqual([s[3] for s in n.sent], ["weekly:2026-12-21", "weekly-full:2026-12-21"])

    def test_a_count_in_two_steps_ends_in_the_week_it_belongs_to(self):
        self.daily()  # 10.000 on Monday 04:00 …
        n = Notes()
        run = lambda t: weekly.run(self.db, n, ME, "UC", t)
        self.assertEqual(run(MONDAY + weekly.OPEN + 60)["spotify"]["total"]["gain"], 700)
        self.db.record("a:" + ME, "total", 10_040, MONDAY + 10 * HOUR)  # … and the rest of Sunday at 10:00
        run(MONDAY + 10 * HOUR + 60)
        self.assertEqual(self.db.get_setting("weekly_reports")[0]["spotify"]["total"]["gain"], 740)
        for d in range(1, 8):
            self.db.record("a:" + ME, "total", 10_040 + 100 * d, MONDAY + d * DAY + 4 * HOUR)
        r = run(MONDAY + WEEK + weekly.OPEN + 60)
        self.assertEqual((r["spotify"]["total"]["gain"], r["spotify"]["total"]["prev"], r["days"]), (700, 740, [100] * 7))

    def test_a_bulletin_from_before_this_rule_is_completed(self):
        self.daily()
        n = Notes()
        r = weekly.run(self.db, n, ME, "UC", MONDAY + 9 * HOUR)
        self.db.record("a:" + ME, "total", 10_040, MONDAY + 10 * HOUR)
        self.db.set_setting("weekly_reports", [{k: v for k, v in r.items() if k not in ("spotify_cut", "spotify_read")}])
        for t in (DAY, DAY + HOUR):
            weekly.run(self.db, n, ME, "UC", MONDAY + t)
        self.assertEqual(self.db.get_setting("weekly_reports")[0]["spotify"]["total"]["gain"], 740)
        self.assertEqual(len(n.sent), 2)

    def test_a_week_is_whole_days(self):
        self.daily()
        self.series("yc:UC", "views", [(MONDAY - 15 * DAY + i * 6 * HOUR - 60, 5_000 + 25 * i) for i in range(66)])
        song = lambda ts, title: self.db.x("INSERT INTO alerts(ts,kind,level,title,body,artist_id,track_id) VALUES(?,?,?,?,?,?,?)",
                                           (ts, "song_milestone", "success", title, "", ME, SONG))
        view = lambda ts, title: self.db.x("INSERT INTO alerts(ts,kind,level,title,body,artist_id,track_id) VALUES(?,?,?,?,?,?,?)",
                                           (ts, "yt_milestone", "success", title, "", ME, None))
        song(MONDAY - WEEK + 4 * HOUR, "🎶 last week's Sunday"); song(MONDAY + 4 * HOUR, "🎶 this Sunday")
        view(MONDAY - WEEK + HOUR, "🎬 this week"); view(MONDAY + HOUR, "🎬 next week")
        n = Notes()
        r = weekly.run(self.db, n, ME, "UC", MONDAY + weekly.OPEN + 60)
        self.assertEqual((r["t0"], r["t1"], r["youtube"]["gain"], r["youtube"]["prev"]), (MONDAY - WEEK, MONDAY, 700, 700))
        self.assertEqual([m["title"] for m in r["milestones"]], ["🎬 this week", "🎶 this Sunday"])
        self.assertEqual(r["milestones"][1]["ts"], MONDAY - 1)
        self.assertIn("0:00 thứ Hai 21/12 đến hết Chủ nhật 27/12", r["text"])
        # A bulletin counted from 08:00 to 08:00 is made again, once.
        self.db.set_setting("weekly_reports", [dict({k: v for k, v in r.items() if k != "rules"}, youtube=None, made_at=5)])
        for t in (DAY, DAY + HOUR):
            weekly.run(self.db, n, ME, "UC", MONDAY + t)
        again = self.db.get_setting("weekly_reports")[0]
        self.assertEqual((again["youtube"], again["made_at"], again["completed_at"]), (r["youtube"], 5, MONDAY + DAY))
        self.assertEqual([s[3] for s in n.sent], ["weekly:2026-12-21", "weekly-rules2:2026-12-21"])

    def test_growth_across_a_hole_is_an_estimate(self):
        t0, t1 = MONDAY + 8 * HOUR, MONDAY + 8 * HOUR + WEEK
        pts = [(t0 - 10 * DAY, 0, "initial"), (t0 + 2 * DAY, 1200, "change"), (t1 - HOUR, 1700, "change")]
        g = weekly.growth(pts, t0, t1)
        self.assertEqual((g["gain"], g["est"], g["est_value"], g["prev"]), (700, True, False, None))
        self.assertEqual(g["measured"], [t0 + 2 * DAY, t1 - HOUR, 500])
        # the same number on both sides of the hole: it did not move, nothing to estimate
        flat = [(t0 - HOUR, 5, "initial"), (t0 + DAY, 9, "change"), (t1 + DAY, 9, "change")]
        self.assertNotIn("est", weekly.growth(flat, t0, t1))
        # readings stopped inside the week
        self.assertEqual(weekly.growth([(t0, 5, "initial"), (t0 + DAY, 9, "change")], t0, t1)["to"], t0 + DAY)
        self.assertIsNone(weekly.growth([(t0 - 5 * DAY, 5, "initial")], t0, t1))

    def test_network_without_numbers_is_na(self):
        self.daily()
        r = weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        self.assertIn("- Instagram: N/A", r["text"])
        self.assertIn("Instagram: chưa đọc được số trong tuần này.", r["notes"])

    def test_chart_moves(self):
        self.daily()
        for i, name in enumerate(("Xuống", "Mới", "Rời", "Giữ")):
            self.db.upsert_track("%022d" % i, name=name, artists=[{"id": ME}])
            self.db.link_track(ME, "%022d" % i, "solo")
        days = {SONG: {"2026-12-20": [50, 9], "2026-12-23": [10, 9], "2026-12-27": [30, 9], "2026-12-28": [1, 9]},
                "%022d" % 0: {"2026-12-20": [20, 9], "2026-12-27": [25, 9]}, "%022d" % 1: {"2026-12-27": [190, 9]},
                "%022d" % 2: {"2026-12-20": [180, 9]}, "%022d" % 3: {"2026-12-20": [7, 9], "2026-12-27": [7, 9]}}
        self.db.set_setting("vn_chart", {"days": days})
        r = weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        up, down, same = ([s["name"] for s in x] for x in weekly.moves(r["chart"]))
        self.assertEqual((up, down, same, [s["name"] for s in r["chart"]["left"]]),
                         (["SUPERCAR", "Mới"], ["Xuống"], ["Giữ"], ["Rời"]))
        self.assertEqual(next(s for s in r["chart"]["rows"] if s["id"] == SONG)["best"], 10)
        self.assertIn("SUPERCAR: #50 → #30; Mới: vào Top 200, #190", r["text"])

    def test_clips_outlive_the_tiktok_tab(self):
        self.daily()
        clip = lambda i, day, views: {"id": str(i), "handle": "fan", "at": MONDAY - day * DAY, "views": views, "text": "a\nb"}
        self.db.set_setting("tt_listen", {"version": tiktok.VERSION, "mentions": {"1": clip(1, 6, 500), "2": clip(2, 5, 900),
                                                                                  "3": clip(3, 5, None)}})
        weekly.collect(self.db, MONDAY - 4 * DAY)
        self.db.set_setting("tt_listen", {"version": tiktok.VERSION, "mentions": {}})
        self.db.set_setting("tt_tags", {"1": {"is": "negative", "at": 1}})
        r = weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        self.assertEqual([(c["id"], c["stance"]) for c in r["tiktok"]["clips"]][1], ("1", "negative"))
        self.assertEqual(set(weekly.pictures(self.db)), {"1", "2"})
        weekly.collect(self.db, MONDAY + 30 * DAY)
        self.assertEqual(self.db.get_setting("weekly_clips"), {})
        self.assertEqual(set(weekly.pictures(self.db)), {"1", "2"})  # still in a bulletin on the page

    def test_days_add_up_to_the_week(self):
        self.daily()
        # Sunday's count came in two steps: the late part still belongs to Saturday
        self.db.x("UPDATE series SET value=value-40 WHERE entity=? AND metric='total' AND ts=?", ("a:" + ME, MONDAY - 20 * HOUR))
        self.db.x("INSERT INTO series VALUES(?,?,?,?,'change')", ("a:" + ME, "total", MONDAY - 14 * HOUR, 9_900))
        r = weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        self.assertEqual(r["days"], [100] * 7)
        self.db.x("DELETE FROM series WHERE metric='total' AND ts BETWEEN ? AND ?", (MONDAY - 5 * DAY, MONDAY - 4 * DAY))
        self.assertIsNone(weekly.daily(self.db.points("a:" + ME, "total"), MONDAY, 700))

    def test_covers_are_downloaded_once_and_given_up_after_three_failures(self):
        self.daily()
        self.db.upsert_track(SONG, cover="https://i.scdn.co/image/a")
        run = lambda: weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        ok, social.http_bytes = social.http_bytes, lambda url, timeout=20: self.asked.append(url) or b"<html>"
        run()
        self.assertNotIn("pic", weekly.view(self.db)["reports"][0]["songs"][0])
        social.http_bytes = ok
        run(), run()
        self.assertEqual(self.asked, ["https://i.scdn.co/image/a"] * 2)
        self.assertTrue(weekly.view(self.db)["reports"][0]["songs"][0]["pic"].startswith("data/wk/"))
        self.assertNotIn("pic", self.db.get_setting("weekly_reports")[0]["songs"][0])
        self.db.keep_pictures("wk:", [])
        social.http_bytes = lambda url, timeout=20: self.asked.append(url) or b""
        for _ in range(6):
            run()
        self.assertEqual(len(self.asked), 5)

    def test_older_bulletins_get_their_daily_chart(self):
        self.daily()
        run = lambda: weekly.run(self.db, Notes(), ME, "UC", MONDAY + 9 * HOUR)
        report = run()
        self.db.set_setting("weekly_reports", [{k: v for k, v in report.items() if k != "days"}])
        run()
        self.assertEqual(self.db.get_setting("weekly_reports"), [report])

    def test_only_the_private_view_has_it(self):
        self.daily()
        weekly.run(self.db, self.app.notifier, ME, "UC", MONDAY + 9 * HOUR)
        out = os.path.join(self.dir.name, "site")
        publish.export_site(self.app, out)
        for folder, _, files in os.walk(os.path.join(out, "data")):
            for f in files:
                if f.endswith(".json"):
                    with open(os.path.join(folder, f), encoding="utf-8") as h:
                        self.assertNotIn("Bản tin tuần", h.read(), f)
        bundle = publish.private_bundle(self.app, MONDAY + 9 * HOUR)
        self.assertEqual(len(bundle["weekly"]["reports"]), 1)
        self.assertIn("Bản tin tuần", json.dumps(bundle["alerts"], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
