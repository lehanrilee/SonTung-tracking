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
