import base64
import json
import os
import tempfile
import unittest
from unittest import mock

from tracker import posts, social, talk, words
from tracker.db import DB
from tracker.youtube import CommentsOff, YouTubeClient

DAY = 86400


class TalkTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = DB(os.path.join(self.dir.name, "t.db"))
        self.ts = 1_798_600_000
        p = mock.patch.object(talk.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def read(self, items, reader, ts=None, most=9):
        return talk.refresh(self.db, "youtube", items, reader, ts or self.ts, most)

    def test_words_only_and_schedule(self):
        asked = []

        def reader(key):
            asked.append(key)
            return [("u%d" % i, "@ban.a Lạc Trôi đỉnh quá") for i in range(5)], 4321
        items = [("new", self.ts - DAY), ("old", self.ts - 400 * DAY)]
        self.read(items, reader)
        row = talk.view(self.db, "youtube")["old"]
        self.assertEqual((row["read"], row["total"], row["at"]), (5, 4321, self.ts))
        self.assertIn(["lạc trôi đỉnh", 5], row["words"])
        self.assertNotIn("ban", json.dumps(self.db.get_setting("talk", {})))  # nobody's name is kept
        self.read(items, reader, self.ts + DAY)
        self.read(items, reader, self.ts + 31 * DAY)
        self.assertEqual(asked, ["new", "old", "new", "old", "new"])

    def test_refusal_rests_one_post_does_not(self):
        def refuse(key):
            raise social.SocialError("HTTP 403")

        def off(key):
            raise CommentsOff("commentsDisabled")
        items = [("a", self.ts), ("b", self.ts)]
        self.assertIn("0/2", self.read(items, off))
        self.assertNotIn("youtube", self.db.get_setting("talk")["rests"])
        self.read(items, refuse, self.ts + 2 * DAY)
        self.assertEqual(self.read(items, off, self.ts + 2 * DAY + 60), "youtube nghỉ")
        self.read(items, refuse, self.ts + 3 * DAY)
        rest = self.db.get_setting("talk")["rests"]["youtube"]
        self.assertEqual((rest["n"], rest["until"]), (2, self.ts + 3 * DAY + 7200))

    def test_spellings_of_one_word(self):
        said = ["Son Tùng", "son tung", "sơn tùng", "comment", "bình luận", "cmt", "chill", "chil", "chilll"]
        self.assertEqual(dict(map(tuple, words.top(enumerate(said)))), {"sơn tùng": 3, "bình luận": 3, "chill": 3})

    def test_youtube_pages(self):
        item = lambda i: {"snippet": {"topLevelComment": {"id": "c%d" % i, "snippet": {
            "authorChannelId": {"value": "U%d" % i}, "textDisplay": "hay"}}}}
        pages = [{"items": [item(1)], "nextPageToken": "p2"}, {"items": [item(2)]}]
        yt = YouTubeClient(api_key="k")
        with mock.patch.object(yt, "_data_api", side_effect=pages) as api:
            self.assertEqual(yt.comments("v", 5), [("U1", "hay"), ("U2", "hay")])
        self.assertEqual(api.call_args.kwargs["pageToken"], "p2")

    def test_x_replies(self):
        reply = lambda i, who: {"id": str(i), "text": "@sontungmtp777 đỉnh", "author": {"screen_name": who}}
        pages = [{"status": {"replies": 9}, "replies": [reply(1, "fan"), reply(2, "sontungmtp777")], "cursor": {"bottom": "a+b"}},
                 {"status": {"replies": 9}, "replies": [reply(1, "fan")], "cursor": {"bottom": "c"}}]
        with mock.patch.object(social, "http_get", side_effect=[(200, json.dumps(p)) for p in pages]) as get, \
                mock.patch.object(social.time, "sleep"):
            self.assertEqual(social.fetch_x_replies("7", "SonTungMTP777", 3), ([("fan", "@sontungmtp777 đỉnh")], 9))
        self.assertTrue(get.call_args.args[0].endswith("/7?cursor=a%2Bb"))
        with mock.patch.object(social, "http_get", return_value=(500, "")):
            self.assertRaises(social.SocialError, social.fetch_x_replies, "7", "x", 1)

    def test_facebook_link_and_comments(self):
        page = ('<meta name="description" content="M-TP. 14,000,000 likes · 5 talking about this">"reaction_count":{"count":70}'
                '"permalink_url":"https:\\/\\/www.facebook.com\\/MTP.Fan\\/posts\\/pfbid1"')
        latest = social.parse_fb_page(page)["latest"]
        self.assertEqual(latest["url"], "https://www.facebook.com/MTP.Fan/posts/pfbid1")
        rows = [{"reactions": 71, "rounded": True}]
        self.assertTrue(social.merge_fb_latest(rows, latest))
        self.assertEqual(rows[0]["url"], latest["url"])
        c = lambda post, n, text: {"__typename": "Comment", "id": base64.b64encode(("comment:%s_%s" % (post, n)).encode()).decode(),
                                   "body": {"text": text}, "author": {"id": n}}
        found = social.parse_fb_comments('"post_id":"77" <script type="application/json" data-x>%s</script>' % json.dumps(
            {"a": [c("77", "1", "đỉnh"), c("77", "1", "đỉnh"), c("88", "2", "của bài khác")]}))
        self.assertEqual(found, [("1", "đỉnh")])

    def test_facebook_links_are_kept(self):
        p = lambda text, at, **kw: dict({"text": text, "at": at, "reactions": 9, "rounded": True}, **kw)
        posts.keep(self.db, "facebook", [p("Bài mới", self.ts, url="U1"), p("Trời mưa bong bóng\nLúc", self.ts - 9 * DAY)], self.ts, 1)
        self.assertEqual(posts.link(self.db, [["Trời mưa", "U2"], ["không có", "U3"]]), 1)
        self.assertEqual(posts.link(self.db, [["Trời mưa", "U2"]]), 0)
        self.assertEqual(posts.fb_url(self.db, p("Trời mưa bong bóng\nLúc", self.ts - 9 * DAY)), "U2")
        posts.keep(self.db, "facebook", [p("Bài mới", self.ts)], self.ts + DAY, 1)  # no longer the newest
        self.assertEqual(posts.fb_url(self.db, p("Bài mới", self.ts)), "U1")

    def test_post_view_has_its_words(self):
        posts.keep(self.db, "x", [{"id": "A", "at": self.ts, "text": "x", "likes": 1}], self.ts, 100)
        self.db.set_setting("talk", {"x": {"A": {"tried": 1, "at": 1, "read": 9, "total": 9, "words": [["đỉnh", 4]]}}})
        self.assertEqual(posts.view(self.db, "x", ("likes",))["posts"][0]["talk"]["words"], [["đỉnh", 4]])


if __name__ == "__main__":
    unittest.main()
