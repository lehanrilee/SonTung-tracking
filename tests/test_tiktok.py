import json
import unittest
from unittest.mock import Mock, patch
from tracker import tiktok as tt


class TikTok(unittest.TestCase):
    def setUp(self):
        self.ts = 1798000000
        self.item = dict(id=str(self.ts << 32), author={"uniqueId": "sky"}, desc="#sơntùngmtp",
                         statsV2=dict(diggCount="50", commentCount="2", shareCount="3", playCount="600"))
        self.music = dict(id="7712345678901234567", authorName="Son Tung M-TP", original=False, title="Supercar")

    def test_filter(self):
        self.assertEqual(tt.clip(self.item, self.ts+48*3600)["likes"], 50)
        self.assertIsNone(tt.clip(self.item, self.ts+48*3600+1))
        self.assertIsNone(tt.clip(dict(self.item, desc="#mtp"), self.ts))
        self.assertIsNone(tt.clip(dict(self.item, statsV2={}), self.ts))

    def test_credit(self):
        catalog = {"supercar": "SUPERCAR"}
        self.assertEqual(tt.official(self.music, catalog), "SUPERCAR")
        for m in [dict(original=True), dict(authorName="fan"), dict(title="Supercar remix")]:
            self.assertIsNone(tt.official(dict(self.music, **m), catalog))

    @patch("tracker.tiktok.read")
    def test_sample(self, read):
        db = Mock()
        db.get_setting.return_value = {}
        db.tracks_of.return_value = []
        data = [self.item, self.item, dict(challengeInfo=dict(challenge={"title":"sontungmtp"},
                stats={"videoCount":32})), dict(musicInfo=dict(music=self.music, stats={"videoCount":8814}))]
        read.return_value = '<script id="SIGI_STATE">' + json.dumps(data) + '</script>'
        tt.refresh(db, "s", self.ts)
        db.get_setting.return_value = db.set_setting.call_args.args[1]
        read.return_value = ""
        tt.refresh(db, "s", self.ts+97*3600)
        snap = tt.snapshot(db, "s", self.ts)
        self.assertEqual(len(snap["videos"]), 1)
        self.assertNotIn("viewCount", snap["tags"]["sontungmtp"])
        self.assertEqual(snap["sounds"][self.music["id"]]["count"], 8814)
        self.assertEqual(tt.snapshot(db, "s", self.ts+97*3600)["videos"], [])
        self.assertEqual(db.set_setting.call_args.args[1]["sounds"][self.music["id"]]["at"], self.ts)

    def test_rendered_card_and_older_details(self):
        dom = ('<a href="/@author/video/7724027631758249217"><img alt="#sontungmtp #yfest created by Sky" '
               'src="https://example.org/"><strong data-e2e="video-views">12.4M</strong></a>')
        name, vid, text, cover, views = next(tt.cards(dom))
        self.assertEqual((name, text, views), ("author", "#sontungmtp #yfest", 12400000))
        rows = {vid:dict(views=views,checked=110)}
        tt.merge(rows, dict(id=vid,likes=200,views=300,checked=90))
        self.assertEqual((rows[vid]["views"],rows[vid]["views_at"]), (views,110))
        self.assertEqual((rows[vid]["likes"],rows[vid]["checked"]), (200,90))

    @patch("tracker.tiktok.read", return_value="")
    def test_first_run_without_new_results(self, read):
        db = Mock()
        db.get_setting.return_value = {}
        db.tracks_of.return_value = []
        tt.refresh(db, "s", tt.OBSERVED+100)
        db.get_setting.return_value = db.set_setting.call_args.args[1]
        snap = tt.snapshot(db, "s", tt.OBSERVED+101)
        self.assertTrue(snap["channel"])
        self.assertTrue(all(v["handle"] == tt.CHANNEL for v in snap["channel"]))
        self.assertTrue(all(v["handle"] != tt.CHANNEL for v in snap["videos"]))
        self.assertTrue(all(v["checked"] == tt.OBSERVED for v in snap["channel"]))
        self.assertFalse(tt.snapshot(db, "s", tt.OBSERVED+97*tt.HOUR)["videos"])
