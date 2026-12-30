"""Read the few channel videos TikTok only opens in Vietnam — from a computer in Vietnam, twice a day.

    python3 scripts/tiktok-vn.py --install     # try it once now, then run by itself at 9:00 and 21:00 (Mac)
    python3 scripts/tiktok-vn.py --uninstall   # stop
    python3 scripts/tiktok-vn.py               # one reading now (never two within 10 hours)

The update machine on GitHub is abroad: TikTok gives it no numbers for these videos. This asks TikTok for the
channel's video list (about two requests, no login): its newest page, and the one with an older video of
VIETNAM_ONLY. It saves the counts as the repository variable TT_VN with `gh`; the next update run adds them
(tracker/tiktok.py). Refused by TikTok, it leaves it alone for a day, then two, four… Needs the GitHub CLI signed
in to the repository.
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tracker import social, tiktok  # noqa: E402

REPO, HANDLE = "lehanrilee/SonTung-tracking", "capyboiii_7"
LABEL = "com.lehanrilee.sontung-tiktok-vn"
HOME = os.path.expanduser("~/Library/Application Support/sontung-tiktok-vn")  # background jobs may not open Documents
PLIST = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % LABEL)
STATE = os.path.join(HOME, "state.json")
GAP, DAY, LATE = 10 * 3600, 86400, 2 * 3600


def state() -> dict:
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(s: dict) -> None:
    os.makedirs(HOME, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(s, f)


def gh() -> str:
    path = shutil.which("gh") or next((p for p in (os.path.expanduser("~/.local/bin/gh"), "/opt/homebrew/bin/gh",
                                                      "/usr/local/bin/gh") if os.path.exists(p)), "")
    if not path:
        sys.exit("Chưa có GitHub CLI (gh). Cài bằng: brew install gh, rồi gh auth login")
    return path


def read(ts: int, sec_uid: str) -> tuple:
    """(what was read, why it stopped early or None). Only the channel's video list: TikTok answers a video's own
    page with a check here, so those are not asked."""
    items, error = {}, None
    # A page holds the videos posted before its cursor. The id gives the time the upload began: the post itself comes
    # seconds later, sometimes an hour.
    cursors = [ts] + sorted((social.tt_video_time(v) + LATE for v in tiktok.VIETNAM_ONLY), reverse=True)
    oldest = ts + 1
    for cursor in cursors:
        if cursor >= oldest:
            continue  # inside a page already read
        try:
            if items:
                time.sleep(tiktok.PAUSE * 2)
            page = social.tiktok_feed(sec_uid, cursor * 1000)[0]
        except social.SocialError as e:
            if not items:
                raise
            error = str(e)
            break
        items.update((str(it.get("id")), it) for it in page)
        oldest = min([int(it["createTime"]) for it in page if it.get("createTime")] + [cursor])
    rows = []
    for it in items.values():
        row = social.tiktok_post(it)
        if row:
            row["text"] = row["text"][:300]
            rows.append(dict(row, cover_url=tiktok.cover_url(it)))
    if not rows:
        raise social.SocialError("TikTok trả về danh sách video trống")
    return {"at": ts, "items": rows}, error


def rest(s: dict, ts: int, error: str) -> None:
    n = s.get("refused", 0)
    save(dict(s, refused=n + 1, until=ts + DAY * min(2 ** n, 8)))
    print("TikTok từ chối: %s. Nghỉ %d ngày rồi thử lại." % (error, min(2 ** n, 8)))


def once() -> bool:
    s, ts = state(), int(time.time())
    if ts - s.get("last", 0) < GAP:
        print("Vừa đọc lúc %s, chưa tới lượt." % time.strftime("%H:%M %d/%m/%Y", time.localtime(s["last"])))
        return True
    if ts < s.get("until", 0):
        print("TikTok từng từ chối, đang nghỉ tới %s." % time.strftime("%H:%M %d/%m/%Y", time.localtime(s["until"])))
        return False
    tool = gh()
    try:
        # The channel's own id never changes: its profile page is read only the first time.
        sec = s.get("sec_uid") or social.fetch_tiktok(HANDLE).get("sec_uid")
        if not sec:
            raise social.SocialError("TikTok không trả về hồ sơ kênh")
        s["sec_uid"] = sec
        d, error = read(ts, sec)
    except social.SocialError as e:
        if "không kết nối được" in str(e):  # no internet here, not a refusal
            print("Chưa đọc được: %s." % e)
            return False
        rest(s, ts, str(e))
        return False
    if error:
        rest(dict(s, last=ts), ts, error)  # what was read before that is still sent
    else:
        save({"last": ts, "sec_uid": sec})
    done = subprocess.run([tool, "variable", "set", "TT_VN", "--repo", REPO], input=json.dumps(d).encode(),
                          capture_output=True)
    if done.returncode:
        print("Đọc được nhưng chưa gửi được lên GitHub. Kiểm tra: gh auth status")
        return False
    found = {r["id"] for r in d["items"]}
    missing = [v for v in tiktok.VIETNAM_ONLY if v not in found]
    if missing:
        print("Không có trong danh sách TikTok trả về: %s" % ", ".join(missing))
    print("Xong: %d video, trong đó %d/%d video chỉ mở ở Việt Nam. Website có số mới ở lần cập nhật kế tiếp."
          % (len(found), len(found & set(tiktok.VIETNAM_ONLY)), len(tiktok.VIETNAM_ONLY)))
    return True


def uninstall() -> None:
    subprocess.run(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), LABEL)], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)


def install() -> None:
    if sys.platform != "darwin":
        sys.exit("Tự chạy chỉ dùng được trên Mac.")
    if not once():
        sys.exit("Chưa bật tự chạy vì lần đọc thử chưa được.")
    for name in ("tracker", "scripts"):  # its own copy: run --install again after an update of this script
        shutil.copytree(os.path.join(ROOT, name), os.path.join(HOME, name), dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
    uninstall()
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    log = os.path.join(HOME, "log.txt")
    with open(PLIST, "wb") as f:
        plistlib.dump({"Label": LABEL, "ProgramArguments": [sys.executable, os.path.join(HOME, "scripts", "tiktok-vn.py")],
                       "StartCalendarInterval": [{"Hour": 9, "Minute": 0}, {"Hour": 21, "Minute": 0}],
                       "RunAtLoad": True, "StandardOutPath": log, "StandardErrorPath": log}, f)
    done = subprocess.run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), PLIST], capture_output=True)
    if done.returncode:
        sys.exit("Chưa bật được tự chạy: %s" % done.stderr.decode("utf-8", "replace").strip())
    print("Đã bật tự chạy lúc 9:00 và 21:00 (Mac tắt lúc đó thì chạy khi mở lại).")


if __name__ == "__main__":
    if "--uninstall" in sys.argv:
        uninstall()
        print("Đã tắt tự chạy.")
    elif "--install" in sys.argv:
        install()
    else:
        sys.exit(0 if once() else 1)
