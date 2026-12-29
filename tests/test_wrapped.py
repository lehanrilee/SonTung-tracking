import json
import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import publish, social, wrapped, youtube  # noqa: E402
from tracker.app import App  # noqa: E402
from tracker.weekly import DAY, HOUR, VN  # noqa: E402

ME = "5dfZ5uSmzR7VQK0udbAVpf"
SONG, OLD = "S" * 22, "O" * 22


def at(text):
    return int(datetime.strptime(text, "%d/%m/%Y %H:%M").replace(tzinfo=VN).timestamp())


NEW_YEAR = at("01/01/2027 00:00")


class Notes:
    def __init__(self):
        self.sent = []

    def alert(self, kind, level, title, body="", **kw):
        self.sent.append((title, body, kw.get("dedupe")))


class WrappedTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.dir.name)
        self.db, self.notes = self.app.db, Notes()
        real = social.http_bytes
        social.http_bytes = lambda url, timeout=20: b"\xff\xd8" + url.encode()
        self.addCleanup(setattr, social, "http_bytes", real)
        self.db.upsert_artist(ME, name="Sơn Tùng M-TP", role="main")
        for tid, name, day in ((SONG, "SUPERCAR", "2026-12-03"), (OLD, "Lạc Trôi", "2017-01-01")):
            self.db.upsert_track(tid, name=name, artists=[{"id": ME}], release_date=day, cover="https://i.scdn.co/image/" + name[0])
            self.db.link_track(ME, tid, "solo")
        self.db.upsert_yt_video("v" * 11, title="SUPERCAR", song="SUPERCAR", kind="mv", published_at=at("03/12/2026 20:00"))
        self.db.upsert_yt_video("w" * 11, title="Lạc Trôi", song="Lạc Trôi", kind="mv", published_at=at("01/01/2017 00:00"))

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def series(self, entity, metric, pts):
        for i, (ts, v) in enumerate(pts):
            self.db.x("INSERT INTO series VALUES(?,?,?,?,?)", (entity, metric, ts, v, "change" if i else "initial"))

    def fill(self, until, first="29/11/2026"):
        """Spotify's count every morning at 04:00 (+100 a day, the song +10 from its release), views every 6 hours (+25)."""
        start = at(first + " 00:00")
        days = range((until - start) // DAY + 1)
        self.series("a:" + ME, "total", [(start + HOUR, 9_900)] + [(start + d * DAY + 4 * HOUR, 10_000 + 100 * d) for d in days
                                                                  if start + d * DAY + 4 * HOUR <= until])
        born = at("03/12/2026 20:00")
        self.series("t:" + SONG, "plays", [(t, 7 + 10 * i) for i, t in enumerate(range(born + 8 * HOUR, until, DAY))])
        self.series("t:" + OLD, "plays", [(start + d * DAY + 4 * HOUR, 500 + d) for d in days if start + d * DAY + 4 * HOUR <= until])
        self.series("yc:UC", "views", [(t, 5_000 + 25 * i) for i, t in enumerate(range(start - 60, until, 6 * HOUR))])
        self.series("y:" + "v" * 11, "views", [(t, 40 + i) for i, t in enumerate(range(born + HOUR, until, DAY))])

    def run_at(self, ts):
        done = wrapped.run(self.db, self.notes, ME, "UC", ts)
        return done, self.db.get_setting("wrapped_reports", {})

    def test_preview_in_the_last_week_only(self):
        self.fill(at("20/12/2026 12:00"))
        self.assertEqual(self.run_at(at("20/12/2026 12:00"))[1], {})
        self.fill_more = self.run_at(at("25/12/2026 12:00"))[1]
        self.assertEqual(set(self.fill_more), {"2026", "2026-12"})  # November was counted for two days: no edition
        self.assertFalse(any(r["final"] for r in self.fill_more.values()))
        self.assertEqual(self.notes.sent, [])

    def test_a_month_is_whole_and_the_first_year_is_partial(self):
        self.fill(NEW_YEAR + 14 * HOUR)
        done, reports = self.run_at(NEW_YEAR + 13 * HOUR + 60)
        self.assertEqual([r["id"] for r in done], ["2026", "2026-12"])
        month, year = reports["2026-12"], reports["2026"]
        self.assertEqual((month["from"], month["to"], month["partial"], month["streams"]["gain"], month["streams"]["days"]),
                         ("2026-12-01", "2026-12-31", False, 3_100, 31))
        self.assertEqual((year["from"], year["to"], year["partial"], year["streams"]["gain"], year["streams"]["days"]),
                         ("2026-11-29", "2026-12-31", True, 3_300, 33))
        self.assertEqual((month["views"]["gain"], year["views"]["gain"]), (3_100, 3_300))
        self.assertEqual([r["title"] for r in year["releases"]], ["SUPERCAR"])
        # Everything a song or MV of the month has was earned in it, also before its first reading.
        self.assertEqual((month["songs"][0]["name"], month["songs"][0]["gain"]), ("SUPERCAR", month["songs"][0]["value"]))
        self.assertEqual(month["mvs"][0]["gain"], month["mvs"][0]["value"])
        self.assertEqual(month["songs"][1]["gain"], 31)
        self.assertEqual(len(self.notes.sent), 1)
        self.assertIn("năm 2026 và tháng 12/2026", self.notes.sent[0][0])
        self.assertIn("tính từ 29/11", self.notes.sent[0][1])

    def test_final_only_after_one_o_clock_and_then_kept(self):
        self.fill(NEW_YEAR + 5 * HOUR)
        done, reports = self.run_at(NEW_YEAR + 9 * HOUR)
        self.assertEqual((done, reports["2026"]["final"], reports["2026"]["waiting"]), ([], False, False))
        self.db.record("a:" + ME, "total", 13_340, NEW_YEAR + 10 * HOUR)  # the rest of 31/12
        done, reports = self.run_at(NEW_YEAR + 13 * HOUR + 60)
        self.assertEqual((len(done), reports["2026-12"]["streams"]["gain"]), (2, 3_140))
        self.db.record("a:" + ME, "total", 13_500, NEW_YEAR + DAY + 4 * HOUR)
        done, later = self.run_at(NEW_YEAR + DAY + 5 * HOUR)
        self.assertEqual((done, later["2026-12"]["streams"], len(self.notes.sent)), ([], reports["2026-12"]["streams"], 1))

    def test_a_late_count_is_waited_for(self):
        self.fill(NEW_YEAR - HOUR)
        done, reports = self.run_at(NEW_YEAR + 14 * HOUR)
        self.assertEqual((done, reports["2026-12"]["waiting"], reports["2026-12"]["streams"]["gain"]), ([], True, 3_000))
        self.db.record("a:" + ME, "total", 13_300, NEW_YEAR + 16 * HOUR)
        self.assertEqual(self.run_at(NEW_YEAR + 16 * HOUR + 60)[0], [])  # the songs follow within minutes
        done, reports = self.run_at(NEW_YEAR + 16 * HOUR + 16 * 60)
        self.assertEqual((len(done), reports["2026-12"]["streams"]["gain"], reports["2026-12"]["missing_end"]), (2, 3_100, False))

    def test_no_count_at_all_is_said(self):
        self.fill(NEW_YEAR - HOUR)
        done, reports = self.run_at(NEW_YEAR + DAY + 2 * HOUR)
        self.assertEqual((len(done), reports["2026"]["missing_end"]), (2, True))

    def test_the_next_month_and_a_whole_year_follow_by_themselves(self):
        self.fill(at("01/01/2028 14:00"))
        self.run_at(NEW_YEAR + 14 * HOUR)
        done, _ = self.run_at(at("01/02/2027 14:00"))
        self.assertEqual([(r["id"], r["streams"]["gain"]) for r in done], [("2027-01", 3_100)])
        done, reports = self.run_at(at("01/01/2028 13:30"))
        self.assertEqual((reports["2027"]["partial"], reports["2027"]["streams"]["gain"], reports["2027"]["final"]), (False, 36_500, True))
        self.assertEqual([r["id"] for r in wrapped.view(self.db)["reports"]][:3], ["2027", "2027-12", "2027-11"])

    def test_best_listeners_of_the_year_from_the_owners_list(self):
        self.fill(NEW_YEAR + 14 * HOUR)
        self.series("a:" + ME, "ml", [(at("30/11/2026 02:00"), 100), (at("20/12/2026 02:00"), 300), (at("30/12/2026 02:00"), 200)])
        self.db.set_setting("ml_peaks", {ME: {"value": 900, "date": None, "when": "cuối 06/2026", "source": "kworb.net"}})
        reports = self.run_at(NEW_YEAR + 14 * HOUR)[1]
        self.assertEqual(reports["2026"]["ml"]["peak"]["n"], 900)
        self.assertEqual(reports["2026-12"]["ml"]["peak"], {"n": 300, "date": "2026-12-20"})

    def test_chart_of_the_last_day_is_added_later(self):
        self.fill(NEW_YEAR + 14 * HOUR)
        self.db.set_setting("vn_chart", {"days": {SONG: {"2026-12-29": [9, 1], "2026-11-30": [1, 1]}}})
        self.assertEqual(self.run_at(NEW_YEAR + 14 * HOUR)[1]["2026-12"]["chart"]["pos"], 9)
        self.db.set_setting("vn_chart", {"days": {SONG: {"2026-12-29": [9, 1], "2026-12-31": [4, 1], "2027-01-01": [2, 1]}}})
        report = self.run_at(NEW_YEAR + 2 * DAY)[1]["2026-12"]
        self.assertEqual((report["chart"]["pos"], report["chart_done"]), (4, True))

    def test_posts_on_each_network(self):
        self.fill(NEW_YEAR + 14 * HOUR)
        ig = {k: {"id": k, "at": at(t), "days": {}} for k, t in (("a", "31/12/2026 23:59"), ("b", "01/01/2027 00:00"), ("c", "10/02/2026 09:00"))}
        # The same Facebook post as in posts_before.json, its date read a little later: counted once.
        fb = {"fb1": {"id": "fb1", "at": at("28/12/2026 12:26"), "text": "Nhiễu điều phủ lấy giá gương.\nBan ngày thì nắng, hồi chiều"}}
        self.db.set_setting("posts_instagram", ig)
        self.db.set_setting("posts_facebook", fb)
        self.db.set_setting("tt_listen", {"channel": {"1": {"at": at("05/03/2026 10:00")}, "2": {"at": at("02/12/2026 10:00")}}})
        self.db.upsert_yt_video("v" * 11, channel_id="UC", tab="videos", active=1)
        reports = self.run_at(NEW_YEAR + 14 * HOUR)[1]
        month, year = ({r["key"]: r for r in reports[k]["posts"]["rows"]} for k in ("2026-12", "2026"))
        self.assertEqual({k: r["n"] for k, r in month.items()}, {"facebook": 23, "instagram": 20, "x": 17, "threads": 9, "tiktok": 1, "youtube": 1})
        self.assertEqual((year["facebook"]["n"], year["tiktok"]["n"], year["tiktok"]["all"]), (24, 1, 2))
        self.assertNotIn("all", month["tiktok"])
        self.assertEqual((reports["2026-12"]["posts"]["total"], reports["2026-12"]["posts"]["best"]["date"]), (71, "2026-12-03"))
        # Everything on the channel, Shorts too, once its list is there; a video that is not music only has a date.
        self.db.upsert_yt_video("b" * 11, channel_id="UC", tab="videos", active=1, published="2026-12-16")
        self.db.set_setting("wrapped_reports", {})
        count = lambda: {r["key"]: r["n"] for r in self.run_at(NEW_YEAR + 14 * HOUR)[1]["2026-12"]["posts"]["rows"]}["youtube"]
        self.assertEqual(count(), 2)
        self.db.set_setting("yt_posted", {"v" * 11: at("30/11/2026 09:00"), "b" * 11: at("16/12/2026 20:00"),
                                          "s" * 11: at("20/12/2026 12:00"), "o" * 11: at("20/11/2026 12:00")})
        self.db.set_setting("wrapped_reports", {})
        self.assertEqual(count(), 3)
        # Instagram's list stopped being read on 20/12, its own count went on.
        self.db.set_setting("wrapped_reports", {})
        self.db.set_setting("social_state", {"instagram": {"posts_at": at("20/12/2026 10:00")}})
        self.series("so:instagram", "posts", [(at("30/11/2026 20:00"), 40), (at("31/12/2026 20:00"), 65)])
        rows = {r["key"]: r for r in self.run_at(NEW_YEAR + 14 * HOUR)[1]["2026-12"]["posts"]["rows"]}
        self.assertEqual((rows["instagram"]["n"], "read_to" in rows["instagram"], "read_to" in rows["x"]), (25, True, False))

    def test_the_channels_uploads_are_read_page_by_page(self):
        asked = []

        def fake(url, *a, **k):
            asked.append(url)
            more = "pageToken" not in url
            return 200, json.dumps({"items": [{"contentDetails": {"videoId": "a" if more else "b", "videoPublishedAt": "2026-12-16T13:00:00Z"}},
                                              {"contentDetails": {"videoId": "private"}}], **({"nextPageToken": "n"} if more else {})})

        real, youtube._request = youtube._request, fake
        self.addCleanup(setattr, youtube, "_request", real)
        self.assertEqual(youtube.YouTubeClient(api_key="k").posted("UCabc"), {"a": at("16/12/2026 20:00"), "b": at("16/12/2026 20:00")})
        self.assertEqual(len(asked), 2)
        self.assertIn("/youtube/v3/playlistItems?", asked[0])
        self.assertIn("playlistId=UUabc", asked[0])

    def test_only_the_private_view_has_it(self):
        self.fill(NEW_YEAR + 14 * HOUR)
        wrapped.run(self.db, self.app.notifier, ME, "UC", NEW_YEAR + 14 * HOUR)
        out = os.path.join(self.dir.name, "site")
        publish.export_site(self.app, out)
        self.assertFalse(os.path.exists(os.path.join(out, "data", "wr")))
        for folder, _, files in os.walk(os.path.join(out, "data")):
            for f in files:
                if f.endswith(".json"):
                    with open(os.path.join(folder, f), encoding="utf-8") as h:
                        self.assertNotIn("Wrapped", h.read(), f)
        bundle = publish.private_bundle(self.app, NEW_YEAR + 14 * HOUR)
        self.assertEqual([r["id"] for r in bundle["wrapped"]["reports"]], ["2026", "2026-12"])
        self.assertTrue(bundle["wrapped"]["reports"][0]["songs"][0]["pic"].startswith("data/wr/"))
        json.dumps(bundle)


if __name__ == "__main__":
    unittest.main()
