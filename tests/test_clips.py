import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracker import clips, social, tiktok  # noqa: E402
from tracker.db import DB  # noqa: E402

TS = 1798650000
HOUR = 3600


def vid(at, n=0):
    return str((at << 32) + n)


def record(v, handle, text, views=100, at=None):
    return {"id": v, "desc": text, "createTime": at or int(v) >> 32, "author": {"uniqueId": handle},
            "stats": {"playCount": views, "diggCount": 10, "commentCount": 3, "shareCount": 1, "collectCount": 0}}


CFG = {"clips_key": "countdown_clips", "until": TS + 90 * HOUR, "news": ["news"], "shows": [], "artists": [
    {"tag": "ana", "name_match": "ana", "own": "ana.real", "main": True},
    {"tag": "bob", "name_match": "bob", "unless": "txt", "own": "", "fans": ["bobfan"]}]}


class ClipsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = DB(os.path.join(self.dir.name, "t.db"))
        self.a, self.both = vid(TS - HOUR), vid(TS - 2 * HOUR, 1)
        for p in (mock.patch.object(clips.time, "sleep"), mock.patch("builtins.print"),
                  mock.patch.object(tiktok, "fetch_video", side_effect=lambda h, v: record(v, h, "", 9000))):
            p.start()
            self.addCleanup(p.stop)

    def round(self, ts=TS, cfg=CFG, tab=None, **posts):
        w = clips.Watch(self.db, [cfg], ts)
        for handle, items in posts.items():
            w.posts(handle.replace("_real", ".real"), items)
        if tab is not None:
            self.db.set_setting("tt_listen", tab)
        w.finish()
        return w

    def see(self, tag, ts=TS, cfg=CFG):
        return clips.view(self.db, cfg, tag, ts)

    def test_clips_of_each_artist(self):
        w = self.round(news=[record(self.both, "news", "Ana và Bob", 5000), record(vid(TS - HOUR, 9), "news", "mưa"), record(vid(TS - 60 * HOUR), "news", "ana")],
                       fan=[record(self.a, "fan", "Ana hát", 700)], ana_real=[record(vid(TS - HOUR, 5), "ana.real", "Ana đây")],
                       kpop=[record(vid(TS - HOUR, 7), "kpop", "bob TXT")])
        self.assertEqual(w.accounts, ["news", "bobfan"])
        a, b = self.see("ana"), self.see("bob")
        self.assertEqual([(c["handle"], c["views"]) for c in a["top"]], [("news", 5000), ("fan", 700)])  # fan pages count, his own channel does not
        self.assertEqual((a["count"], a["views"], a["comments"], a["channels"], a["at"]), (2, 5700, 6, 2, TS))
        self.assertEqual(([c["id"] for c in b["top"]], b["channels"]), ([self.both], 1))  # the same clip counts for both; TXT's is not his
        self.assertEqual(clips.tiktok.fetch_video.call_count, 0)  # nothing is asked twice
        self.assertEqual(self.see("ana", TS + 50 * HOUR)["count"], 0)

    def test_the_covers_of_the_listed_clips_are_kept(self):
        jpg, b = b"\xff\xd8jpg", vid(TS - HOUR, 3)
        item = lambda v, text: dict(record(v, "news", text), video={"cover": "https://p16.example/%s" % v})
        self.db.set_setting("events_config", [{"battle": CFG}])
        self.db.save_picture("tt:" + self.a, b"\xff\xd8tab")
        with mock.patch.object(social, "http_bytes", side_effect=lambda url, t: jpg if url.endswith(self.both) else b"expired") as got:
            self.round(news=[item(self.a, "Ana"), item(self.both, "Ana và Bob"), item(b, "Bob")])
            self.assertEqual({p["id"]: p["data"] for p in self.db.pictures("cd:")}, {"cd:" + self.a: b"\xff\xd8tab", "cd:" + self.both: jpg})
            self.assertEqual(got.call_count, 2)  # the TikTok tab's copy is not fetched again
            self.assertEqual({c["id"]: c.get("cover") for c in self.see("bob")["top"]}, {self.both: "data/cd/%s.jpg" % self.both, b: None})
            self.round()
            self.assertEqual(got.call_count, 2)  # a dead link is not tried again before a new reading
        self.round(TS + 49 * HOUR)
        self.assertEqual(self.db.pictures("cd:"), [])

    def test_the_tabs_own_clips_are_taken_over(self):
        self.round(fan=[record(self.a, "fan", "Ana hát", 700)], tab={"mentions": {
            self.a: {"id": self.a, "at": TS - HOUR, "handle": "fan", "text": "Ana hát", "views": 900, "likes": 1, "checked": TS + 60},
            self.both: {"id": self.both, "at": TS - 2 * HOUR, "handle": "other", "text": "sếp ấy và Bob", "views": 50, "likes": 1, "checked": TS}},
            "accounts": {"other": {"read": TS - 9}}})
        self.assertEqual((self.see("ana")["views"], self.see("ana")["channels"], self.see("bob")["views"]), (950, 2, 50))

    def test_clips_met_under_a_hashtag_get_their_counts_and_their_author_is_read(self):
        w = clips.Watch(self.db, [CFG], TS)
        w.listed([{"id": self.both, "authorUniqueId": "new", "desc": "Bob hát", "playCount": 40}])
        w.finish()
        self.assertEqual((self.see("bob")["views"], self.see("bob")["likes"], self.see("bob")["channels"]), (9000, 10, 0))
        self.assertIn("new", clips.Watch(self.db, [CFG], TS + HOUR).accounts)

    def test_a_newer_count_from_a_hashtag_page_stays_and_the_most_viewed_are_read_again_first(self):
        rows = [record(vid(TS - HOUR, n), "news", "bob", 1000 - n) for n in range(8)]
        self.round(news=rows)
        with mock.patch.object(tiktok, "fetch_video", return_value=None) as page:
            w = clips.Watch(self.db, [CFG], TS + 900)
            w.listed([{"id": rows[7]["id"], "authorUniqueId": "news", "desc": "bob", "playCount": 5000}])
            w.finish()
            self.assertEqual(page.call_count, 0)
            self.round(TS + 1800, news=rows[7:])  # an older answer
            self.assertEqual(self.see("bob", TS + 1800)["top"][0]["views"], 5000)
            for n in range(3):
                self.round(TS + HOUR + 900 * n)
            read = [c.args[1] for c in page.call_args_list]
            self.assertEqual(set(read), {rows[n]["id"] for n in (7, 0, 1, 2, 3)})

    def test_a_refusal_stops_the_second_look(self):
        rows = [record(vid(TS - HOUR, n), "news", "bob") for n in range(5)]
        self.round(news=rows)
        with mock.patch.object(tiktok, "fetch_video", side_effect=social.Blocked("429")) as page:
            self.round(TS + 4 * HOUR)
            self.assertEqual(page.call_count, 1)
        self.round(TS + 4 * HOUR + 900)
        self.assertEqual(tiktok.fetch_video.call_count, clips.DETAILS)
        self.assertEqual(self.see("bob", TS + 5 * HOUR)["at"], TS)  # when the accounts were last read

    def test_a_stricter_rule_cleans_what_was_kept(self):
        self.round(news=[record(self.both, "news", "Ana và Bob", 5000)])
        stricter = dict(CFG, artists=[CFG["artists"][0], dict(CFG["artists"][1], needs="singer")])
        self.round(TS + 60, stricter)
        self.assertEqual([self.see(t, TS + 60, stricter)["count"] for t in ("ana", "bob")], [1, 0])
        self.assertEqual(self.see("bob", TS + 60, stricter)["unclear"], 1)  # left out, and said so


if __name__ == "__main__":
    unittest.main()
