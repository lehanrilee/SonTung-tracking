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
    {"tag": "ana", "name_match": "ana", "own": "ana.real", "seeds": ["ana"]},
    {"tag": "bob", "name_match": "bob", "unless": "txt", "own": "", "seeds": ["bob"]}]}


class ClipsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = DB(os.path.join(self.dir.name, "t.db"))
        self.a, self.both, self.old = vid(TS - HOUR), vid(TS - 2 * HOUR, 1), vid(TS - 60 * HOUR)
        self.tags = {"ana": [{"id": self.a, "authorUniqueId": "fan", "desc": "Ana hát"},
                             {"id": vid(TS - HOUR, 5), "authorUniqueId": "Ana.Real", "desc": "Ana đây"},
                             {"id": self.old, "authorUniqueId": "slow", "desc": "ana"}],
                     "bob": [{"id": vid(TS - HOUR, 7), "authorUniqueId": "kpop", "desc": "bob TXT"}]}
        self.tags.update({"@news": [{"id": self.both, "authorUniqueId": "news", "desc": "Ana và Bob"},
                                    {"id": vid(TS - HOUR, 9), "authorUniqueId": "news", "desc": "mưa"}],
                          "@fan": [{"id": self.a, "authorUniqueId": "fan", "desc": "Ana hát"}]})
        self.pages = {self.both: ("Ana và Bob", 5000), self.a: ("Ana hát", 700)}
        for p in (mock.patch.object(clips.time, "sleep"), mock.patch("builtins.print"),
                  mock.patch.object(tiktok, "fetch_embed", side_effect=lambda p: {"videos": self.tags.get(p.split("/")[-1], [])}),
                  mock.patch.object(tiktok, "fetch_video", side_effect=lambda h, v: record(v, h, *self.pages[v]))):
            p.start()
            self.addCleanup(p.stop)

    def test_clips_of_each_artist(self):
        clips.refresh(self.db, CFG, TS)
        a, b = clips.view(self.db, CFG, "ana", TS), clips.view(self.db, CFG, "bob", TS)
        self.assertEqual([(c["handle"], c["views"]) for c in a["top"]], [("news", 5000), ("fan", 700)])
        self.assertEqual((a["count"], a["views"], a["comments"]), (2, 5700, 6))
        self.assertEqual([c["id"] for c in b["top"]], [self.both])  # the same clip counts for both; TXT's is not his

    def test_counts_are_read_again_and_old_clips_leave(self):
        clips.refresh(self.db, CFG, TS)
        self.pages = {v: (text, 9000) for v, (text, _) in self.pages.items()}
        clips.refresh(self.db, CFG, TS + HOUR)
        self.assertEqual({c["views"] for c in clips.view(self.db, CFG, "ana", TS + HOUR)["top"]}, {9000})
        clips.refresh(self.db, CFG, TS + 50 * HOUR)
        self.assertEqual(clips.view(self.db, CFG, "ana", TS + 50 * HOUR)["count"], 0)

    def test_a_refusal_stops_and_rests(self):
        with mock.patch.object(tiktok, "fetch_embed", side_effect=social.Blocked("429")) as embed:
            clips.refresh(self.db, CFG, TS)
            clips.refresh(self.db, CFG, TS + 900)
        self.assertEqual(embed.call_count, 1)
        self.assertIsNone(clips.view(self.db, CFG, "ana", TS)["at"])

    def test_a_stricter_rule_cleans_what_was_kept(self):
        clips.refresh(self.db, CFG, TS)
        clips.refresh(self.db, dict(CFG, artists=[CFG["artists"][0], dict(CFG["artists"][1], needs="singer")]), TS + 60)
        self.assertEqual(clips.view(self.db, CFG, "bob", TS + 60)["count"], 0)
        self.assertEqual(clips.view(self.db, CFG, "ana", TS + 60)["count"], 2)
        self.assertEqual(clips.view(self.db, CFG, "bob", TS + 60)["unclear"], 1)  # left out, and said so
        self.assertNotIn("bob", str(self.db.get_setting("countdown_clips")["accounts"]))

    def test_never_more_than_the_limit(self):
        with mock.patch.object(clips, "ASK", 3), mock.patch.object(clips, "TAGS", 0):
            clips.refresh(self.db, CFG, TS)
        self.assertEqual(tiktok.fetch_embed.call_count + tiktok.fetch_video.call_count, 3)


if __name__ == "__main__":
    unittest.main()
