import json
import os
import tempfile
import unittest
from unittest import mock

from tracker import social, tags, tiktok as tt, vault, words
from tracker.db import DB
from tracker.publish import PUBLIC_ALERT_KINDS
from tracker.stance import judge

ARTIST = "5dfZ5uSmzR7VQK0udbAVpf"


def video(vid, at, text="", handle="capyboiii_7", views=1000, **kw):
    return dict({"id": str(vid), "createTime": at, "desc": text, "author": {"uniqueId": handle, "secUid": "S" + handle},
                 "statsV2": {"diggCount": "50", "commentCount": "2", "shareCount": "3", "playCount": str(views),
                             "collectCount": "4"},
                 "video": {"duration": 15, "zoomCover": {"480": "https://img/%s" % vid}}}, **kw)


def embed(info, videos=()):
    return '<script id="__FRONTITY_CONNECT_STATE__" type="application/json">%s</script>' % json.dumps(
        {"source": {"data": {"/embed/x": {"embedInfo": info, "videoList": list(videos)}}}})


class TikTokTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = DB(os.path.join(self.dir.name, "t.db"))
        self.ts = 1_798_000_000
        self.db.upsert_track("s1", name="SUPERCAR", cover="c.jpg", playcount=1)
        self.db.link_track(ARTIST, "s1", "solo")
        self.db.set_setting("social_state", {"tiktok": {"handle": "capyboiii_7", "sec_uid": "OWN", "posts": 3}})
        self.own = [video(1, self.ts - 100, isAd=True), video(2, self.ts - 90 * tt.DAY)]
        self.fan = video((self.ts - 3600) << 32, self.ts - 3600, "Sơn Tùng M-TP #yfesthanoi", "fan", 700)
        self.asked = []

    def run_once(self, ts, feed=None, get=None, pictures=b"\xff\xd8x", accounts=()):
        def tiktok_feed(sec, cursor):
            self.asked.append("feed:" + sec)
            return (self.own, False) if sec == "OWN" else ([self.fan], False)

        def http_get(url, headers=None, timeout=0):
            self.asked.append(url)
            if "/api/comment/list/" in url:
                return 200, json.dumps({"status_code": 0, "total": 9, "has_more": 0, "comments": [
                    {"cid": i, "user": {"uid": i}, "text": "Đẹp trai quá @ban.a ơiii ❤️",
                     "text_extra": [{"user_unique_id": "ban.a"}]} for i in range(4)]})
            if "/embed/music/" in url:
                return 200, embed({"videoCount": 8512})
            if "/embed/tag/" in url:
                return 200, embed({"videoCount": 10, "viewCount": 99}, [
                    {"id": self.fan["id"], "authorUniqueId": "fan", "desc": self.fan["desc"]}])
            if "/video/" not in url:
                return 200, '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">%s</script>' % json.dumps(
                    {"__DEFAULT_SCOPE__": {"webapp.user-detail": {"userInfo": {
                        "user": {"secUid": "S" + url.split("@")[1]}, "statsV2": {"followerCount": "9"}}}}})
            item = self.fan if "@fan" in url else None
            return 200, '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">%s</script>' % json.dumps(
                {"__DEFAULT_SCOPE__": {"webapp.video-detail": {"itemInfo": {"itemStruct": item}}}})
        with mock.patch.object(social, "tiktok_feed", side_effect=feed or tiktok_feed), \
                mock.patch.object(social, "http_get", side_effect=get or http_get), \
                mock.patch.object(social, "http_bytes", return_value=pictures), \
                mock.patch.object(tt.time, "sleep"), mock.patch("builtins.print"):
            tt.refresh(self.db, ARTIST, ts, ["yfesthanoi"], accounts)
        return tt.snapshot(self.db, ARTIST, ts)

    def test_whole_refresh(self):
        d = self.run_once(self.ts)
        own = {v["id"]: v for v in d["channel"]}
        self.assertEqual((own["1"]["views"], own["1"]["ad"], own["1"]["cover"]), (1000, True, "data/tt/1.jpg"))
        self.assertEqual(sum(bool(v.get("only_vn")) for v in d["channel"]), len(tt.VIETNAM_ONLY))
        self.assertEqual([v["id"] for v in d["channel"] if v.get("login")], list(tt.LOGIN_ONLY))
        self.assertEqual([(v["handle"], v["views"]) for v in d["videos"]], [("fan", 700)])
        self.assertEqual({(t["videos"], t["views"]) for t in d["tags"]}, {(10, 99)})
        supercar = next(s for s in d["sounds"] if s["title"] == "SUPERCAR")
        self.assertEqual((supercar["count"], supercar["cover"]), (8512, "c.jpg"))
        self.assertEqual(len(self.db.pictures("tt:")), 3)
        latest = self.db.get_setting("social_state")["tiktok"]["latest"]  # the Social tab's list, same reading
        self.assertEqual([p["id"] for p in latest], ["1", "2"])

    def test_gains_and_deleted_videos(self):
        self.run_once(self.ts)
        self.own = [video(1, self.ts - 100, views=1500)]
        d = self.run_once(self.ts + 7 * tt.HOUR)
        own = {v["id"]: v for v in d["channel"] if v.get("views") is not None}
        self.assertEqual((own["1"]["gain"]["views"], own["1"]["span"]), (500, 7 * tt.HOUR))
        self.assertEqual(list(own), ["1"])  # video 2 is gone from the channel

    def test_numbers_typed_in_for_a_signed_in_only_video(self):
        vid = tt.LOGIN_ONLY[0]
        rows, wrong = tt.by_hand({vid: {"views": "3,2M", "likes": "251.4K", "read": "2026-12-30 23:10"},
                                  "7652742614004845845": {"views": "3.200", "read": "2026-12-30 23:10"}, "x": None})
        self.assertEqual((rows, wrong), ({vid: {"at": 1798647000, "views": 3_200_000, "likes": 251_400}},
                                         ["7652742614004845845", "x"]))
        self.db.set_setting("tiktok", {"by_hand": rows})
        row = lambda d: next(v for v in d["channel"] if v["id"] == vid)
        self.run_once(self.ts)
        self.run_once(self.ts + 1800)
        v = row(self.run_once(self.ts + 3600))
        self.assertEqual((v["views"], v["likes"], v["checked"], v["by_hand"], v["comments"]),
                         (3_200_000, 251_400, 1798647000, True, 9))
        self.assertFalse(self.db.points("tt:v:" + vid, "views"))  # not a reading
        self.own.append(video(vid, self.ts - 90 * tt.DAY, views=5000))
        v = row(self.run_once(self.ts + tt.DAY))
        self.assertEqual((v["views"], v.get("by_hand")), (5000, None))  # a real reading takes its place

    def test_words_of_the_comments(self):
        d = self.run_once(self.ts)
        v = next(v for v in d["channel"] if v["id"] == "1")
        self.assertEqual(v["talk"], {"at": self.ts, "read": 4, "total": 9, "words": [["đẹp trai", 4]]})
        self.assertEqual(sum("/comment/" in a for a in self.asked), tt.TALK_RUN)  # a few videos per refresh
        self.assertNotIn("ban.a", json.dumps(self.db.get_setting("tt_listen")))   # nobody's name is kept
        self.run_once(self.ts + 1800)
        self.asked.clear()
        self.run_once(self.ts + 3600)
        self.assertFalse([a for a in self.asked if "/comment/" in a])  # all read: nothing until tomorrow
        self.run_once(self.ts + tt.DAY + 1)
        self.assertEqual([a.split("aweme_id=")[1].split("&")[0] for a in self.asked if "/comment/" in a][:1], ["1"])

    def test_words_count_people_and_join_phrases(self):
        said = [("a", "thanh xuân của tôi"), ("a", "Thanh xuân!!!"), ("b", "Thanh  xuânnn đó"), ("c", "ôi thanh xuân"),
                ("d", "sếp Tùng"), ("e", "SƠN TÙNG"), ("f", "tùng ơi là tùng"), ("g", "ngu"), ("h", "ngu"), ("i", "ngu")]
        self.assertEqual(words.top(said), [["thanh xuân", 3], ["sơn tùng", 3]])
        self.assertEqual(words.top([(str(i), t + "tôn hoa sen") for i, t in enumerate(["mong ", "", "hoa sen, ", ""])]),
                         [["tôn hoa sen", 4]])
        self.assertEqual(words.top([(str(i), t) for i, t in enumerate(["Chúc mừng sinh nhật"] * 4 + ["sinh nhật, vui"] * 2)])[:2],
                         [["sinh nhật", 6], ["chúc mừng", 4]])
        self.assertEqual(words.top([]), [])

    def test_gentle(self):
        self.run_once(self.ts)
        self.asked.clear()
        self.run_once(self.ts + 900)
        self.assertEqual(self.asked, [])  # not due yet
        self.run_once(self.ts + 1800)
        self.assertEqual([a for a in self.asked if "/comment/" not in a], ["feed:OWN"])  # only the newest page
        self.asked.clear()

        def stop(*a, **kw):
            self.asked.append("x")
            raise social.Blocked("429")
        t = self.ts + 24 * tt.HOUR
        d = self.run_once(t, stop, stop)
        self.assertEqual(len(self.asked), 4)  # each part of the site asked once, then left alone
        self.assertEqual(next(v for v in d["channel"] if v["id"] == "1")["views"], 1000)  # the last numbers stay
        rests = self.db.get_setting("tt_listen")["rests"]
        self.assertEqual({r["until"] for r in rests.values()}, {t + tt.HOUR})
        self.run_once(t + 1800, stop, stop)
        self.assertEqual(len(self.asked), 4)
        self.run_once(t + 3700, stop, stop)
        self.assertEqual(self.db.get_setting("tt_listen")["rests"]["feed"]["until"], t + 3700 + 2 * tt.HOUR)

    def test_followed_channel_and_caption_words(self):
        pages = [[video(50 + i, self.ts - (i + 1) * 3600, t, "news", 900) for i, t in enumerate(
                     ("Sếp Tùng hát live", "M-TP đáng yêu", "ca sĩ khác #vpop"))],
                 [video(60, self.ts - 30 * tt.HOUR, "sơn tùng", "news", 900), video(61, self.ts - 5 * tt.DAY, "sơn tùng", "news")],
                 [video(62, self.ts - 6 * tt.DAY, "sơn tùng", "news")]]

        def feed(sec, cursor):
            if sec == "Snews":
                self.asked.append(cursor)
                return pages[len([a for a in self.asked if isinstance(a, int)]) - 1], True
            return (self.own, False) if sec == "OWN" else ([self.fan], False)
        d = self.run_once(self.ts, feed, accounts=["news"])
        self.assertEqual({v["id"] for v in d["videos"] if v["handle"] == "news"}, {"50", "51", "60"})
        self.assertEqual(len([a for a in self.asked if isinstance(a, int)]), 2)  # back 48 hours, no further
        acc = self.db.get_setting("tt_listen")["accounts"]
        self.assertEqual(set(acc), {"news", "fan"})  # the author met under a hashtag is followed too
        self.run_once(self.ts + 60, lambda *a: ([], False), accounts=["news", "new"])  # just added: read at once
        self.assertTrue(self.db.get_setting("tt_listen")["accounts"]["new"]["read"])
        r = tt.Refresh(self.db, ARTIST, self.ts)
        old = (self.ts - 400 * tt.DAY) << 32
        r.found([{"id": old, "authorUniqueId": "big", "desc": "#sontungmtp", "playCount": 5_000_000},
                 {"id": old, "authorUniqueId": "small", "desc": "#sontungmtp", "playCount": 5_000}])
        self.assertIn("big", r.d["accounts"])  # had a viral post about him once
        self.assertNotIn("small", r.d["accounts"])

    def test_who_posts_about_him_now_is_read_before_who_rarely_does(self):
        acc = {"rare": {"sec": "R", "at": self.ts - 30 * tt.DAY, "tried": self.ts - 25 * tt.HOUR}, "busy": {"sec": "B", "at": self.ts - tt.HOUR, "tried": self.ts - 6 * tt.HOUR}}
        self.db.set_setting("tt_listen", {"version": tt.VERSION, "accounts": acc})
        with mock.patch.object(tt, "ACCOUNTS_RUN", 2):  # the first is "fan", never read yet
            self.run_once(self.ts)
        self.assertEqual([a for a in self.asked if a in ("feed:R", "feed:B")], ["feed:B"])

    def test_old_sample_with_copied_numbers_is_dropped(self):
        self.db.set_setting("tt_listen", {"version": 2, "tags": {"mtp": {"videoCount": 5}},
                                          "videos": [{"id": "9", "handle": "a", "likes": None, "at": self.ts}]})
        d = self.run_once(self.ts, pictures=b"<html>")
        self.assertEqual([v["handle"] for v in d["videos"]], ["fan"])
        self.assertFalse(any(v.get("cover") for v in d["channel"]))  # not a picture: not stored

    def test_videos_read_in_vietnam(self):
        vid = tt.VIETNAM_ONLY[0]
        row = dict(id=vid, at=self.ts - 50, text="vn", views=10_300_000, likes=5, comments=6, shares=7, saves=8,
                   duration=9, ad=False, rounded=True, cover_url="https://img/vn")
        sent = json.dumps({"at": self.ts - 600, "items": [row, dict(row, id="1", views=1), dict(row, id="../x")]})
        with mock.patch.dict(os.environ, {"TT_VN": sent}):
            own = {v["id"]: v for v in self.run_once(self.ts)["channel"]}
            self.assertEqual((own[vid]["views"], own[vid]["checked"], own[vid]["cover"]),
                             (10_300_000, self.ts - 600, "data/tt/%s.jpg" % vid))
            self.assertFalse(own[vid].get("only_vn"))
            self.assertEqual(own["1"]["views"], 1000)  # this machine's own reading stays
            self.assertNotIn("../x", own)
            self.assertEqual(self.db.get_setting("social_state")["tiktok"]["latest"][0]["id"], vid)
            own = {v["id"]: v for v in self.run_once(self.ts + 7 * tt.HOUR)["channel"]}
            self.assertEqual(own[vid]["views"], 10_300_000)
        with mock.patch.dict(os.environ, {"TT_VN": "{broken"}):
            self.assertEqual(tt.from_vietnam()["items"], [])

    def test_script_in_vietnam_reads_little_and_rests(self):
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "tiktok-vn.py")
        spec = importlib.util.spec_from_file_location("tiktok_vn", path)
        vn = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vn)
        vn.HOME, vn.STATE = self.dir.name, os.path.join(self.dir.name, "state.json")
        vn.save({"sec_uid": "OWN"})
        rows = [video(v, social.tt_video_time(v)) for v in tt.VIETNAM_ONLY]
        with mock.patch.object(vn, "gh", return_value="gh"), mock.patch.object(vn.time, "sleep"), \
                mock.patch("builtins.print"), \
                mock.patch.object(social, "tiktok_feed", side_effect=[(rows[:-1], True)]) as page, \
                mock.patch.object(tt, "fetch_video") as one, \
                mock.patch.object(vn.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            sent = lambda: {r["id"] for r in json.loads(run.call_args.kwargs["input"])["items"]}
            self.assertTrue(vn.once())
            self.assertEqual((page.call_count, one.call_count), (1, 0))  # the newest page
            self.assertEqual(sent(), set(tt.VIETNAM_ONLY[:-1]))
            vn.once()
            self.assertEqual(page.call_count, 1)  # not twice within 10 hours
            vn.save(dict(vn.state(), last=vn.state()["last"] - vn.GAP))
            page.side_effect = [(rows[-1:], True)]
            self.assertTrue(vn.once())  # next time: the older pages it hides abroad
            self.assertEqual([c.args[1] for c in page.call_args_list[1:]], [c * 1000 for c in vn.OLDER])
            self.assertGreater(vn.OLDER[0], social.tt_video_time(tt.VIETNAM_ONLY[-1]) + 30)  # posted after the upload began
            self.assertEqual(sent(), {tt.VIETNAM_ONLY[-1]})
            vn.save(dict(vn.state(), last=vn.state()["last"] - vn.GAP))
            page.side_effect = [(rows[:-1], True)]
            vn.once()  # then the newest page again
            self.assertEqual(page.call_count, 3)
            vn.save({"sec_uid": "OWN"})
            page.side_effect = social.Blocked("429")
            self.assertFalse(vn.once())
            self.assertFalse(vn.once())
            self.assertEqual(page.call_count, 4)  # refused: left alone
            self.assertEqual(vn.state()["sec_uid"], "OWN")
            vn.save({"sec_uid": "OWN", "last": 1})
            page.side_effect = [(rows[:-1], True), social.Blocked("429")]
            vn.OLDER = (2, 1)
            vn.once()  # refused half-way: what was read is sent, then it rests
            self.assertEqual(len(sent()), len(rows) - 1)
            self.assertGreater(vn.state()["until"], vn.state()["last"])

    def test_official_sounds_only(self):
        music = dict(id="7712345678901234567", authorName="Son Tung M-TP", original=False, title="Supercar")
        songs = {"supercar": "SUPERCAR"}
        self.assertEqual(tt.official(music, songs), "SUPERCAR")
        for m in (dict(original=True), dict(authorName="fan"), dict(title="Supercar remix")):
            self.assertIsNone(tt.official(dict(music, **m), songs))

    def test_stance_towards_him(self):
        for text, want in (
                ("Sơn Tùng M-TP biểu diễn tại Y-Fest Hà Nội", "neutral"),
                ("Anh diễn cháy, đẹp trai, đỉnh quáaaa", "positive"),
                ("Sơn Tùng diễn lố lăng, chỉ biết hú hét", "negative"),
                ("CĐM tranh cãi về màn trình diễn của Sơn Tùng", "negative"),
                ("#sontungmtp #taychaysontung", "negative"),
                ("Sơn Tùng hát live không hề dở", "positive"),
                ("chưa bao giờ thất vọng về Sơn Tùng", "positive"),
                ("Tại vì anh thôi yêu say mê nên đôi khi..", "neutral"),  # one of his lines, not praise
                ("Quá hayy 😍 #sontungmtp", "positive"),
                ("Bao năm nghe vẫn thấy hay !!", "positive"),
                ("Fan hú hét khi Sơn Tùng bước ra", "unknown"),
                ("Vậy đó, mà anti.fan kêu anh ế show, bị brand quay lưng.", "unknown"),
                ("đẹp trai mà diễn lố lăng", "unknown"),
                ("FLOP QUÁ THÌ COME MY WAY", "unknown"),
                ("Ảnh méc =)))) #sontungmtp", "unknown"),
                ("#sontungmtp #yfest", "unknown")):
            self.assertEqual(judge(text)["is"], want, text)

    def test_negative_posts_are_told_to_the_owner_only(self):
        self.fan["desc"] = "Sơn Tùng diễn lố lăng #sontungmtp"
        d = self.run_once(self.ts)
        self.assertEqual(d["videos"][0]["stance"], {"is": "negative"})  # the words behind it are not in the public file
        self.assertEqual(tt.stances(self.db, self.ts), {self.fan["id"]: {"is": "negative", "why": "lố lăng"}})
        told = mock.Mock()
        tt.warn(self.db, told, self.ts)
        (kind, _, title, body), kw = told.alert.call_args
        self.assertNotIn(kind, PUBLIC_ALERT_KINDS)
        self.assertIn("@fan", title)
        self.assertIn("https://www.tiktok.com/@fan/video/" + self.fan["id"], body)
        self.assertEqual(kw, {"dedupe": "tt_negative:" + self.fan["id"], "external": True})

    def test_owner_tags(self):
        self.run_once(self.ts)
        key, vid = vault.new_key(), self.fan["id"]

        def sent(k=key, **m):
            return json.dumps(vault.seal(dict({"id": vid, "is": "positive", "at": self.ts}, **m), k))
        forged = [sent(vault.new_key(), at=self.ts + 9), sent(**{"is": "x", "at": self.ts + 9}), "{}", "hello",
                  sent(at=self.ts + 99999)]
        self.assertEqual(tags.apply(self.db, key, forged, self.ts), 0)
        self.assertEqual(tags.apply(self.db, key, [sent(), sent(at=self.ts - 5, **{"is": "negative"})], self.ts), 1)
        many = json.dumps(vault.seal([{"id": vid, "is": "neutral", "at": self.ts - 9},
                                      {"id": "77", "is": "negative", "at": self.ts}], key))
        self.assertEqual(tags.apply(self.db, key, [many], self.ts), 1)  # the page sends what is waiting together
        self.assertEqual(tags.apply(self.db, key, [sent()], self.ts), 0)  # the same message read again
        d = self.run_once(self.ts + 2 * tt.HOUR)  # a later reading of TikTok does not undo it
        self.assertEqual(d["videos"][0]["stance"], {"is": "positive", "at": self.ts})

    def test_tags_come_from_issues(self):
        key = vault.new_key()
        box = json.dumps(vault.seal([{"id": "77", "is": "negative", "at": self.ts}], key))
        own = {"title": tags.TITLE, "author_association": "OWNER"}
        other = json.dumps(vault.seal([{"id": "78", "is": "negative", "at": self.ts}], key))
        issues = [dict(own, number=4, body=other, author_association="NONE"),  # has the private link, not the repository
                  dict(own, number=3, body="```\r\n%s\r\n```" % box),
                  dict(own, number=2, body='{"nonce": "x"}'), dict(own, number=1, title="Hi", body=box)]
        with mock.patch.object(tags, "_github", return_value=issues) as gh, mock.patch("builtins.print"):
            self.assertEqual(tags.read(self.db, key, self.ts, "o/r", "t"), 1)
        self.assertEqual(self.db.get_setting("tt_tags"), {"77": {"is": "negative", "at": self.ts}})
        self.assertEqual([c.args[1:] for c in gh.call_args_list[1:]],
                         [("o/r/issues/3", "PATCH", {"state": "closed"})])  # a stranger's issue is left alone
