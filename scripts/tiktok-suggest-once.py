"""One trial, once: which searches does TikTok suggest in Vietnam to someone who is not signed in?

    python3 scripts/tiktok-suggest-once.py

TikTok chooses its suggestions by where the reader is, and the update machine on GitHub is abroad. This asks from a
computer in Vietnam, without an account: two small requests (the list offered before typing, then what is offered
for "sơn tùng"). The raw answers stay on this computer; nothing is published and nothing is scheduled.

It only runs when the reading of the videos (tiktok-vn.py) has just worked, and never a second time, whatever TikTok
answers. A refusal or a captcha also puts tiktok-vn.py at rest. To be deleted after the trial.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tracker import social  # noqa: E402
from tracker.tiktok import related  # noqa: E402

_spec = importlib.util.spec_from_file_location("tiktok_vn", os.path.join(HERE, "tiktok-vn.py"))
vn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vn)

API = "https://www.tiktok.com/api/search/"
COMMON = {"aid": 1988, "app_language": "vi-VN"}
HEADERS = {"Accept-Language": "vi-VN,vi;q=0.9", "Referer": "https://www.tiktok.com/"}
SHOWS = ("y fest", "yfest", "heineken countdown")
LABELS = ("hot_level", "is_time_sensitive", "words_type", "word_type_list", "words_label", "is_personalized")


def ask(path: str, **params) -> dict:
    """TikTok's answer, as it is. Anything else than a normal answer is a refusal."""
    status, text = social.http_get(API + path + "?" + urllib.parse.urlencode(dict(COMMON, **params)), HEADERS, timeout=20)
    try:
        d = json.loads(text)
    except ValueError:
        d = None
    if status != 200 or not isinstance(d, dict) or d.get("status_code") != 0:
        raise social.SocialError("HTTP %s, không phải câu trả lời bình thường" % status)
    return d


def show(title: str, words: list) -> None:
    print("\n%s: %d" % (title, len(words)))
    for i, (word, w) in enumerate(words, 1):
        fields = dict(w, **(w.get("extra_info") or {}), **(w.get("word_record") or {}))
        labels = {k: fields[k] for k in LABELS if str(fields.get(k, "")) not in ("", "0", "[]")}
        ours = related(word) or any(s in word.lower() for s in SHOWS)
        print("  %2d. %s%s%s" % (i, "[TÙNG] " if ours else "", word, "  %s" % labels if labels else ""))


def main() -> int:
    out, s, ts = os.path.join(vn.HOME, "suggest-once.json"), vn.state(), int(time.time())
    if os.path.exists(out):
        print("Đã đọc thử một lần rồi, không đọc lại. Kết quả: %s" % out)
        return 1
    if ts < s.get("until", 0) or not s.get("last") or ts - s["last"] > vn.DAY // 2:
        print("Chưa chạy: lần đọc video gần nhất (tiktok-vn.py) chưa thành công hoặc đã quá 12 giờ. Chưa hỏi TikTok gì.")
        return 1
    result = {"at": ts}

    def keep() -> None:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
    keep()  # from here on it counts as done, even if it stops half-way
    try:
        result["before_typing"] = ask("suggest/guide/")
        keep()
        time.sleep(5)
        result["son_tung"] = ask("general/sug/", keyword="sơn tùng")
    except social.SocialError as e:
        result["stopped"] = str(e)
        if "không kết nối được" in str(e):
            print("Mất mạng: %s. Đã dừng, không thử lại." % e)
        else:
            vn.rest(vn.state(), ts, str(e))
    keep()
    show("TikTok gợi ý khi chưa gõ gì", [(w.get("word") or "", w) for w in (result.get("before_typing") or {}).get("data") or []])
    show("TikTok gợi ý khi gõ \"sơn tùng\"", [(w.get("content") or "", w) for w in (result.get("son_tung") or {}).get("sug_list") or []])
    print("\nNguyên văn câu trả lời lưu trên máy này: %s" % out)
    return 1 if result.get("stopped") else 0


if __name__ == "__main__":
    if sys.platform != "darwin":
        sys.exit("Chỉ chạy trên máy Mac ở Việt Nam.")
    sys.exit(main())
