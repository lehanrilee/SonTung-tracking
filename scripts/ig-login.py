"""Sign the update runs in to Instagram again (secret IG_SESSION) — no copying cookies by hand.

    python3 scripts/ig-login.py

Opens a separate Chrome window (a throw-away profile) on Instagram's login page. Log in there with the spare
account, then press Enter here: the login is read through Chrome's debugging port (this computer only), checked
by reading Sơn Tùng's Instagram once, and saved as the repository secret IG_SESSION with `gh` — never printed.
The next update run uses it at once. Needs Google Chrome and the GitHub CLI signed in to the repository.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
CHROME = os.environ.get("CHROME") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
LOGIN_URL = "https://www.instagram.com/accounts/login/"


def handle() -> str:
    try:
        with open(os.path.join(ROOT, "config", "tracking.json"), encoding="utf-8") as f:
            url = (json.load(f).get("social") or {}).get("instagram") or ""
    except (OSError, ValueError, AttributeError):
        url = ""
    return url.rstrip("/").rsplit("/", 1)[-1] or "sontungmtp"


class Cdp:
    """The smallest WebSocket client that can ask Chrome's DevTools protocol one question at a time."""

    def __init__(self, port: int):
        ver = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=5))
        self.ua = ver["User-Agent"]
        u = urlparse(ver["webSocketDebuggerUrl"])
        self.sock = socket.create_connection((u.hostname, u.port), timeout=20)
        self.sock.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                           % (u.path, u.hostname, u.port, base64.b64encode(os.urandom(16)).decode())).encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise OSError("Chrome đóng kết nối")
            buf += chunk
        head, self.pending = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            raise OSError("Chrome từ chối kết nối gỡ lỗi")
        self.next_id = 0

    def _exact(self, n: int) -> bytes:
        while len(self.pending) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("Chrome đóng kết nối")
            self.pending += chunk
        out, self.pending = self.pending[:n], self.pending[n:]
        return out

    def _frame(self) -> dict:
        payload = b""
        while True:
            b1, b2 = self._exact(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._exact(8))[0]
            mask = self._exact(4) if b2 & 0x80 else None
            data = self._exact(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if b1 & 0x0F == 8:
                raise OSError("Chrome đóng kết nối")
            if b1 & 0x0F in (0, 1, 2):
                payload += data
                if b1 & 0x80:
                    return json.loads(payload)

    def call(self, method: str) -> dict:
        self.next_id += 1
        data, mask = json.dumps({"id": self.next_id, "method": method}).encode(), os.urandom(4)
        self.sock.sendall(bytes([0x81, 0x80 | len(data)]) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        while True:
            msg = self._frame()
            if msg.get("id") == self.next_id:
                return msg.get("result") or {}


def session_from_chrome(port: int) -> str | None:
    """The Instagram login in the Chrome window as IG_SESSION JSON, None while not logged in."""
    cdp = Cdp(port)
    try:
        cookies = [c for c in cdp.call("Storage.getCookies").get("cookies", [])
                   if c["domain"].lstrip(".").endswith("instagram.com")]
    finally:
        cdp.sock.close()
    if not any(c["name"] == "sessionid" for c in cookies):
        return None
    return json.dumps({"cookie": "; ".join("%s=%s" % (c["name"], c["value"]) for c in cookies), "ua": cdp.ua})


def main() -> int:
    if not os.path.exists(CHROME):
        print("Không thấy Google Chrome (%s) — đặt biến CHROME là đường dẫn tới Chrome." % CHROME)
        return 1
    with socket.socket() as s:  # a free port for Chrome's debugging connection
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    profile = tempfile.mkdtemp(prefix="ig-login-")
    chrome = subprocess.Popen([CHROME, "--user-data-dir=" + profile, "--remote-debugging-port=%d" % port,
                               "--no-first-run", "--no-default-browser-check", "--new-window", LOGIN_URL],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/json/version" % port, timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        print("Đã mở cửa sổ Chrome ở trang đăng nhập Instagram.")
        print("Đăng nhập tài khoản phụ (xác nhận mã / \"Đây là tôi\" nếu Instagram hỏi), thấy trang chủ Instagram thì bấm Enter.")
        name = handle()
        while True:
            try:
                input("> Enter khi đã đăng nhập xong (Ctrl+C để huỷ) ")
            except (EOFError, KeyboardInterrupt):
                print("\nĐã huỷ — secret IG_SESSION giữ nguyên.")
                return 1
            session = session_from_chrome(port)
            if not session:
                print("Chưa thấy đăng nhập Instagram trong cửa sổ Chrome — đăng nhập xong rồi bấm Enter lần nữa.")
                continue
            os.environ["IG_SESSION"] = session
            from tracker import social
            try:
                d = social.fetch_instagram(name)
            except Exception as e:  # the tracker's messages never contain the login
                print("Instagram chưa nhận đăng nhập này: %s — thử lại rồi bấm Enter." % e)
                continue
            done = subprocess.run(["gh", "secret", "set", "IG_SESSION"], input=session.encode(), cwd=ROOT,
                                  stdout=subprocess.DEVNULL)
            if done.returncode:
                print("Đăng nhập được nhưng chưa lưu được secret (gh secret set lỗi) — kiểm tra `gh auth status`.")
                return 1
            print("Xong: đọc được @%s (%s follower, %d bài gần đây) và đã lưu secret IG_SESSION. "
                  "Lần cập nhật kế tiếp dùng ngay." % (name, "{:,}".format(d["followers"]).replace(",", ".") if isinstance(d.get("followers"), int) else "?",
                                                        len(d.get("latest") or [])))
            return 0
    finally:
        chrome.terminate()
        try:
            chrome.wait(10)
        except subprocess.TimeoutExpired:
            chrome.kill()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
