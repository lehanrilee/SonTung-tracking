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


CFG = {"until": TS + 90 * HOUR, "news": ["news"], "shows": [], "artists": [
    {"tag": "ana", "name_match": "ana", "own": "ana.real", "seeds": ["ana"]},
    {"tag": "bob", "name_match": "bob", "unless": "txt", "own": "", "seeds": ["bob"]}]}


class ClipsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = DB(os.path.join(self.dir.name, "t.db"))
        self.db.set_setting("countdown_config", CFG)
        self.a, self.both, self.old = vid(TS - HOUR), vid(TS - 2 * HOUR, 1), vid(TS - 60 * HOUR)
        self.tags = {"ana": [{"id": self.a, "authorUniqueId": "fan", "desc": "Ana hát"},
                             {"id": vid(TS - HOUR, 5), "authorUniqueId": "Ana.Real", "desc": "Ana đây"},
                             {"id": self.old, "authorUniqueId": "slow", "desc": "ana"}],
                     "bob": [{"id": vid(TS - HOUR, 7), "authorUniqueId": "kpop", "desc": "bob TXT"}]}
        self.feeds = {"news": [record(self.both, "news", "Ana và Bob", 5000), record(vid(TS - HOUR, 9), "news", "mưa")],
                      "fan": [record(self.a, "fan", "Ana hát", 700)], "slow": []}
        for p in (mock.patch.object(clips.time, "sleep"), mock.patch("builtins.print"),
                  mock.patch.object(tiktok, "fetch_embed", side_effect=lambda p: {"videos": self.tags.get(p.split("/")[-1], [])}),
                  mock.patch.object(tiktok, "fetch_sec_uid", side_effect=lambda h: h),
                  mock.patch.object(tiktok, "fetch_video", side_effect=lambda h, v: record(v, h, "Ana hát", 900)),
                  mock.patch.object(social, "tiktok_feed", side_effect=lambda sec, c: (self.feeds[sec], False))):
            p.start()
            self.addCleanup(p.stop)

    def test_clips_of_each_artist(self):
        clips.refresh(self.db, TS)
        a, b = clips.view(self.db, "ana", TS), clips.view(self.db, "bob", TS)
        self.assertEqual([(c["handle"], c["views"]) for c in a["top"]], [("news", 5000), ("fan", 700)])
        self.assertEqual((a["count"], a["views"], a["comments"]), (2, 5700, 6))
        self.assertEqual([c["id"] for c in b["top"]], [self.both])  # the same clip counts for both; TXT's is not his

    def test_counts_are_read_again_and_old_clips_leave(self):
        clips.refresh(self.db, TS)
        clips.refresh(self.db, TS + HOUR)  # accounts wait two hours: the clip's own page is read
        self.assertEqual({c["views"] for c in clips.view(self.db, "ana", TS + HOUR)["top"]}, {900})
        self.feeds = {k: [] for k in self.feeds}
        clips.refresh(self.db, TS + 50 * HOUR)
        self.assertEqual(clips.view(self.db, "ana", TS + 50 * HOUR)["count"], 0)

    def test_a_refusal_stops_and_rests(self):
        with mock.patch.object(tiktok, "fetch_embed", side_effect=social.Blocked("429")) as embed:
            clips.refresh(self.db, TS)
            clips.refresh(self.db, TS + 900)
        self.assertEqual(embed.call_count, 1)
        self.assertEqual(clips.view(self.db, "ana", TS)["count"], 1)  # the other parts of TikTok still answered

    def test_a_stricter_rule_cleans_what_was_kept(self):
        clips.refresh(self.db, TS)
        self.db.set_setting("countdown_config", dict(CFG, artists=[CFG["artists"][0], dict(CFG["artists"][1], needs="singer")]))
        clips.refresh(self.db, TS + 60)
        self.assertEqual(clips.view(self.db, "bob", TS + 60)["count"], 0)
        self.assertEqual(clips.view(self.db, "ana", TS + 60)["count"], 2)
        self.assertEqual(clips.view(self.db, "bob", TS + 60)["unclear"], 1)  # left out, and said so
        self.assertNotIn("bob", str(self.db.get_setting("countdown_clips")["accounts"]))

    def test_never_more_than_the_limit(self):
        with mock.patch.object(clips, "ASK", 3), mock.patch.object(clips, "TAGS", 0):
            clips.refresh(self.db, TS)
        self.assertEqual(tiktok.fetch_embed.call_count + tiktok.fetch_sec_uid.call_count + social.tiktok_feed.call_count, 3)


if __name__ == "__main__":
    unittest.main()
