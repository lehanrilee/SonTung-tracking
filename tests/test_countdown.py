import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import clips, config, countdown as cd, publish, social, tiktok  # noqa: E402
from tracker.app import App  # noqa: E402
from tracker.youtube import YouTubeClient  # noqa: E402

CONFIG = {"until": "2027-01-02T12:00:00+07:00", "night": "2026-12-31T18:00:00+07:00",
          "shows": [{"tag": "#A2027", "name": "A", "search": "a", "match": "heinekencountdown"},
                    {"tag": "b2027", "name": "B", "search": "b", "match": "hanoicountdown", "not": "heineken(hanoi)?countdown(2027)?(hanoi)?"}],
          "baseline": [{"at": "2026-12-30T23:00:00+07:00", "a2027": [100, 9000], "b2027": [50, 10]}]}


def wrap(battle):
    return {"events": [{"id": "countdown-2027", "name": "C", "date": "2026-12-31", "battle": battle}]}


T0 = cd.moment("2026-12-30T23:00:00+07:00")
HOUR = 3600


class CountdownTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.dir.name)
        self.db = self.app.db
        config.apply(self.app, wrap(CONFIG))
        for p in (mock.patch.object(cd.time, "sleep"), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.app.db.conn.close()
        self.dir.cleanup()

    def battle(self):
        return cd.view(self.db)["events"][0]["battle"]

    def test_events_with_and_without_rivals(self):
        config.apply(self.app, {"events": [dict(wrap(CONFIG)["events"][0]), {"id": "le-hoi", "name": "Lễ hội", "date": "2027-02-01", "place": "Huế"},
                                           {"id": "show-b", "name": "B", "date": "2027-01-01", "battle": CONFIG}]})
        self.assertEqual([(e["id"], bool(e["battle"])) for e in cd.view(self.db)["events"]],
                         [("le-hoi", False), ("show-b", True), ("countdown-2027", True)])
        self.assertEqual([b["key"] for b in cd.battles(self.db, T0)], ["event:show-b", "countdown"])  # readings kept apart
        config.apply(self.app, {"events": [{"id": "x"}]})  # a mistake in the config: the last good one stays
        self.assertEqual(len(cd.view(self.db)["events"]), 3)

    def test_the_recap_is_on_both_pages(self):
        config.apply(self.app, {"events": [dict(wrap(CONFIG)["events"][0], recap="Thắng lớn")]})
        self.assertEqual(cd.view(self.db)["events"][0]["recap"], "Thắng lớn")
        self.assertEqual(cd.public_view(self.db)["events"][0]["recap"], "Thắng lớn")

    def read(self, ts, **counts):
        def embed(path):
            n = counts[path.rsplit("/", 1)[1]]
            if isinstance(n, Exception):
                raise n
            return {"info": {"videoCount": n[0], "viewCount": n[1]}, "videos": [], "found": True}
        with mock.patch.object(tiktok, "fetch_embed", side_effect=embed) as asked:
            [cd.refresh(self.db, b, ts) for b in cd.battles(self.db, ts)]
        return asked.call_count

    def test_growth_decides_not_totals(self):
        self.assertEqual(self.read(T0 + HOUR, a2027=(103, 99999), b2027=(60, 20)), 2)
        d = self.battle()
        self.assertEqual([(s["name"], s["all"]["videos"], s["videos"]) for s in d["shows"]], [("B", 10, 60), ("A", 3, 103)])
        self.assertEqual(d["shows"][0]["points"], [[T0, 0], [T0 + HOUR, 10]])
        self.assertIsNone(d["shows"][0]["night"])

    def test_the_clips_on_the_hashtags_pages_are_handed_on(self):
        page = {"info": {"videoCount": 103, "viewCount": 9}, "videos": [{"id": "1"}], "found": True}
        with mock.patch.object(tiktok, "fetch_embed", return_value=page):
            b = cd.battles(self.db, T0 + HOUR)[0]
            self.assertEqual(cd.refresh(self.db, b, T0 + HOUR), [{"id": "1"}] * 2)
            self.assertEqual(cd.refresh(self.db, b, T0 + HOUR + 60), [])  # too soon: nothing asked

    def test_night_and_last_hour(self):
        night = cd.moment(CONFIG["night"])
        for ts, n in ((night - 300, 70), (night + HOUR, 90), (night + 2 * HOUR, 95)):
            self.read(ts, a2027=(100, 1), b2027=(n, 1))
        b = self.battle()["shows"][0]
        self.assertEqual((b["all"]["videos"], b["night"]["videos"], b["hour"]["videos"]), (45, 25, 5))

    def test_a_round_cut_short_is_dropped_and_rests(self):
        self.assertEqual(self.read(T0 + HOUR, a2027=(103, 1), b2027=social.Blocked("x")), 2)
        self.assertEqual(len(self.battle()["shows"][0]["points"]), 1)
        self.assertEqual(self.read(T0 + HOUR + 900, a2027=(103, 1), b2027=(1, 1)), 0)
        self.assertEqual(self.read(T0 + HOUR + 1800, a2027=(103, 1), b2027=(51, 1)), 2)

    def test_one_failure_is_only_a_missed_reading(self):
        self.read(T0 + HOUR, a2027=(103, 1), b2027=social.SocialError("x"))
        self.assertEqual(self.read(T0 + HOUR + 900, a2027=(103, 1), b2027=(None, None)), 3)  # no numbers: asked once more
        self.assertEqual(self.read(T0 + HOUR + 1800, a2027=(103, 1), b2027=(60, 1)), 0)  # failed twice in a row: rests

    def test_not_too_often_nor_after_the_end(self):
        self.read(T0 + HOUR, a2027=(103, 1), b2027=(60, 1))
        self.assertEqual(self.read(T0 + HOUR + 300, a2027=(103, 1), b2027=(60, 1)), 0)
        self.assertEqual(self.read(cd.moment(CONFIG["until"]) + 1, a2027=(103, 1), b2027=(60, 1)), 0)

    def test_the_last_figures_stay_for_good(self):
        tags = [s["tag"] for s in cd.battles(self.db, T0)[0]["shows"] + cd.battles(self.db, T0)[0]["artists"]]
        self.read(T0, **{t: (10, 100) for t in tags})
        self.read(T0 + HOUR, **{t: (15, 200) for t in tags})
        last, end = self.battle(), cd.moment(CONFIG["until"])
        self.assertEqual(cd.battles(self.db, end + 400 * 86400), [])
        with mock.patch.object(cd, "now", return_value=end + 400 * 86400):  # a year later, for Wrapped
            self.assertEqual(dict(self.battle(), verdict=0), dict(last, verdict=0))
            self.assertEqual(self.battle()["verdict"][0]["text"], "Ngang nhau (mới có 1 mục đủ số)")

    def test_names_said_without_the_hashtag(self):
        class YT:
            api_key, asked = "k", 0

            def search(self, words, after):
                YT.asked += 1
                return [{"id": "1", "at": T0 + 9, "text": "Heineken Countdown Hà Nội 2027"},
                        {"id": "2", "at": T0 + 9, "text": "Đi Hà Nội Countdown nè"}, {"id": "3", "at": T0 + 9, "text": "Mèo"},
                        {"id": "4", "at": T0 - 9, "text": "hanoi countdown"}]
        self.assertIsNone(self.battle()["shows"][0]["said"])
        for ts in (T0 + 60, T0 + 900, T0 + 60 + 1920):  # the second is too soon; the third finds the same videos
            cd.search(self.db, YT(), cd.battles(self.db, ts)[0], ts)
        self.assertEqual(YT.asked, 4)
        self.assertEqual({s["name"]: s["said"] for s in self.battle()["shows"]}, {"A": 1, "B": 1})

    def test_artists_are_compared_from_their_own_start(self):
        config.apply(self.app, wrap(dict(CONFIG, artists=[{"tag": "me", "name": "Me"}, {"tag": "you", "name": "You"}],
                                                  baseline=CONFIG["baseline"] + [
            {"at": "2026-12-30T23:20:00+07:00", "me": [900, 5]},
            {"at": "2026-12-30T23:30:00+07:00", "me": [1000, 5], "you": [10, 1]}])))
        n = dict(a2027=(103, 1), b2027=(60, 1), me=(1500, 9))
        self.assertEqual(self.read(T0 + HOUR, you=(910, 9), **n), 4)
        d = self.battle()
        self.assertEqual((len(d["shows"]), d["from"], d["artists_from"]), (2, T0, T0 + 1800))
        self.assertEqual([(s["name"], s["all"]["videos"]) for s in d["artists"]], [("You", 900), ("Me", 500)])
        self.read(T0 + 2 * HOUR, you=social.SocialError("x"), **n)  # the shows were read: they stay, the artists wait
        d = self.battle()
        self.assertEqual((len(d["shows"][0]["points"]), len(d["artists"][0]["points"])), (3, 2))

    def test_a_hashtag_shared_with_someone_else_is_not_compared(self):
        artists = [{"tag": "me", "name": "Me"}, {"tag": "both", "name": "Both", "mixed": True}, {"tag": "you", "name": "You"}]
        config.apply(self.app, wrap(dict(CONFIG, artists=artists, baseline=CONFIG["baseline"] + [
            {"at": "2026-12-30T23:20:00+07:00", "me": [1000, 5], "you": [10, 1]}, {"at": "2026-12-30T23:50:00+07:00", "both": [5000, 1]}])))
        self.read(T0 + HOUR, a2027=(103, 1), b2027=(60, 1), me=(1500, 9), you=(12, 9), both=(9000, 9))
        d = self.battle()
        self.assertEqual(d["artists_from"], T0 + 1200)  # the late start of the shared one moves nobody else's
        self.assertEqual([(s["name"], s["all"]["videos"], s["points"][0][0] - T0) for s in d["artists"]],
                         [("Me", 500, 1200), ("Both", 4000, 3000), ("You", 2, 1200)])  # its 4000 do not put it first

    def test_the_verdict(self):
        show = lambda name, videos, said: {"name": name, "tag": name.lower(), "all": {"videos": videos}, "said": said}
        artist = lambda name, videos, said, views, **k: dict(show(name, videos, said), clips={"at": T0, "count": 3, "views": views}, **k)
        said = lambda *shows, artists=(): [v["text"] for v in cd.verdict({"shows": list(shows), "artists": list(artists)})]
        self.assertEqual(said(show("A", 21, 1), show("B", 3, 0)), ["A đang nhỉnh hơn (mới có 1 mục đủ số)"])
        self.assertEqual(said(show("A", 4, 1), show("B", 0, 0)), ["Chưa đủ số để nói ai nhỉnh hơn"])
        self.assertEqual(said(show("A", 100, 5), show("B", 95, 20)), ["B đang nhỉnh hơn (dẫn 1 trên 2 mục đủ số)"])  # 100 and 95 are level
        self.assertEqual(said(show("A", 100, 5), show("B", 50, 20)), ["Đang ngang nhau (xét 2 mục đủ số)"])
        three = [artist("A", 900, 5, 10), artist("S", 90000, 30, 9000, mixed=True), artist("Q", 1, 9, 20)]
        v = cd.verdict({"shows": [], "artists": three})[0]
        self.assertEqual(v["text"], "S đang nhỉnh hơn (dẫn 2 trên 2 mục đủ số)")  # A's hashtag lead does not count: S has no figure there
        self.assertIn("A dẫn với +900 video mới, nhiều hơn 899 so với Q. Không tính", v["lines"][2]["text"])
        three[1]["clips"]["channels"], three[2]["clips"]["channels"] = 40, 10
        v = cd.verdict({"shows": [], "artists": three})[0]
        self.assertEqual(v["text"], "S đang nhỉnh hơn (mới có 1 mục đủ số)")  # found among far more accounts: not counted
        self.assertIn("đang đọc được 40 kênh về S", v["lines"][0]["text"])
        rows = [[0, 10, 1], [10, 15, 1], [20, 40, 1], [30, 90, 1]]
        self.assertEqual([(cd.since(rows, 10, e) or {}).get("videos") for e in (20, 25, 10, None)], [25, 25, None, 75])
        self.assertEqual(cd.lead("x", [("A", 5), ("B", None)], "video")["text"], "chưa có số")
        self.assertEqual(cd.lead("x", [("A", 5), ("B", 50)], "video")["values"], [["B", 50], ["A", 5]])  # for the bars

    def test_youtube_search_answer(self):
        yt = YouTubeClient(api_key="k")
        answer = {"items": [{"id": {"videoId": "x"}, "snippet": {"publishedAt": "2026-12-30T16:00:00Z", "title": "A &amp; B",
                                                                  "description": "c"}}, {"id": {}, "snippet": {}}]}
        with mock.patch.object(yt, "_data_api", return_value=answer) as api:
            self.assertEqual(yt.search("a", T0), [{"id": "x", "at": T0, "text": "A & B c"}])
        self.assertEqual(api.call_args.kwargs["publishedAfter"], "2026-12-30T16:00:00Z")

    def test_the_public_page_has_only_his_own(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "config", "tracking.json"), encoding="utf-8") as f:
            config.apply(self.app, {"events": json.load(f)["events"]})
        cfg = [b for b in cd.battles(self.db, T0) if b["key"] == "countdown"][0]
        at = max(b[0] for rows in cfg["baseline"].values() for b in rows)
        clip = lambda i, views, text, handle="fan": {"id": str(i), "at": at, "text": text, "handle": handle, "views": views, "likes": 1,
                                                     "about": ["sontungmtp"]}
        self.db.set_setting(cfg["clips_key"], {"at": at, "clips": {str(c["id"]): c for c in (
            clip(1, 90, "Sơn Tùng với SOOBIN"), clip(2, 80, "Sơn Tùng", "fan.quanghungmasterd"), clip(3, 70, "Sơn Tùng ở Tiger Remix"),
            clip(4, 60, "Sơn Tùng cháy quá"))}})
        out = os.path.join(self.dir.name, "site")
        with mock.patch.object(cd, "now", return_value=at + HOUR):
            publish.export_site(self.app, out)
            private = publish.private_bundle(self.app, T0)["events"]["events"][-1]["battle"]
        with open(os.path.join(out, "data", "events.json"), encoding="utf-8") as f:
            text = f.read()
        own = json.loads(text)["events"][-1]["own"]
        self.assertEqual(([s["tag"] for s in own["shows"]], [a["tag"] for a in own["artists"]]), (["heinekencountdown2027"], ["sontungmtp"]))
        mine = own["artists"][0]["clips"]
        self.assertEqual((mine["count"], mine["views"], [c["id"] for c in mine["top"]]), (4, 300, ["4"]))  # counted, not listed
        for word in ("soobin", "quanghung", "tiger", "hanoicountdown", "battle", "notes", "verdict", "nhinhhon"):
            self.assertNotIn(word, tiktok.fold(text))
        for f in ("js/app.js", "index.html"):
            with open(os.path.join(out, f), encoding="utf-8") as x:
                self.assertFalse([w for w in ("soobin", "quanghung", "tigerremix", "hanoicountdown") if w in tiktok.fold(x.read())], f)
        self.assertEqual((len(private["shows"]), len(private["artists"]), len(private["notes"])), (3, 3, 4))

    def test_the_real_config(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "tracking.json"), encoding="utf-8") as f:
            e = cd.events(json.load(f)["events"])[-1]
        c = e["battle"]
        for name in [e["photo"]] + [s[k] for s in cd.tracked(c) for k in ("photo", "face") if s.get(k)]:
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "assets", name)), name)
        self.assertTrue(all(c["baseline"][s["tag"]] for s in cd.tracked(c)))
        self.assertEqual(len({c["baseline"][t][-1][0] for t in [a["tag"] for a in c["artists"] if not a.get("mixed")]}), 1)
        self.assertEqual([(a["tag"], len(a.get("fans") or [])) for a in c["artists"]],
                         [("sontungmtp", 0), ("soobin", 7), ("quanghungmasterd", 7)])  # his are the TikTok tab's own list
        vn = c["artists"][1]
        for text, his in (("SOOBIN Hoàng Sơn cháy quá", "yes"), ("SOOBIN x TIGER REMIX", "yes"), ("SOOBIN với Trúc Nhân nè", "yes"),
                          ("Soobin dễ thương quá", "unclear"), ("Soobin TXT nghe nhạc Vpop", "no"), ("Soobin #moa ở #tigerremix", "no"),
                          ("수빈 soobin vpop", "no"), ("SOOBIN mở áo ở #tigerremix2027", "yes"), ("trời mưa", "no")):
            self.assertEqual(clips.judge(vn, text), his, text)
            self.assertEqual(cd.says(vn, text), his, text)
        said = lambda text: [s["tag"][:3] for s in c["shows"] if cd.names(s, text)]
        self.assertEqual(said("Heineken Countdown Hà Nội 2027"), ["hei"])
        self.assertEqual(said("Hà Nội Countdown 2027 ở Hồ Gươm"), ["han"])
        self.assertEqual(said("đi countdown ở phố đi bộ Nguyễn Huệ"), ["tig"])
        self.assertEqual(said("Hà Nội countdown tại Mỹ Đình"), ["hei", "han"])
        self.assertEqual(said("Heineken Countdown 2027 ở Nha Trang"), [])  # only the night of 31/12 in this city
        self.assertEqual(said("Heineken Countdown Hà Nội và Nha Trang"), ["hei"])
        self.assertEqual((said("Tiger Remix Buôn Ma Thuột 26/12"), said("Tiger Remix 31/12")), ([], ["tig"]))
        both = lambda text: [a["tag"][:3] for a in c["artists"] if clips.judge(a, text) == "yes" and clips.on_stage(c, a, text)]
        for text, who in (("Sơn Tùng tổng duyệt Heineken", ["son"]), ("Sơn Tùng hát Buông Đôi Tay Nhau Ra", []), ("Sơn Tùng countdown nha", ["son"]),
                          ("SOOBIN với Sơn Tùng ở Tiger Remix", ["soo"]), ("Quang Hùng MasterD ở Hà Nội Countdown", ["qua"]),
                          ("Quang Hùng MasterD xem Heineken Hà Nội Countdown", []), ("Sơn Tùng Heineken Hà Nội Countdown", ["son"])):
            self.assertEqual(both(text), who, text)
        self.assertTrue(clips.away(c["shows"], "SOOBIN ở Tiger Remix Đắk Lắk"))
        self.assertFalse(clips.away(c["shows"], "Sơn Tùng ở Nha Trang"))


if __name__ == "__main__":
    unittest.main()
