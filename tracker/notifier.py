"""Alerts fan-out: live browser events (SSE), macOS banners, Telegram, Discord."""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Set, Tuple

APP_NAME = "SƠN TÙNG M-TP's DATA TRACKING"


def _applescript_str(s: str) -> str:
    return '"' + (s or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _post_json(url: str, payload: dict, timeout: float = 15) -> Tuple[bool, str]:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "SonTungDataTracking/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 300, "HTTP %s" % r.status
    except urllib.error.HTTPError as e:
        return False, "HTTP %s" % e.code
    except (urllib.error.URLError, OSError) as e:
        return False, str(e)


class Notifier:
    def __init__(self, db, get_settings: Callable[[], Dict]):
        self.db = db
        self.get_settings = get_settings
        self._clients: Set[queue.Queue] = set()
        self._lock = threading.Lock()

    # --------------------------------------------------------------- live UI
    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=200)
        with self._lock:
            self._clients.add(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            self._clients.discard(q)

    def broadcast(self, event: str, data: dict) -> None:
        with self._lock:
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait((event, data))
            except queue.Full:
                pass

    # ----------------------------------------------------------------- alerts
    def alert(self, kind: str, level: str, title: str, body: str = "", dedupe: Optional[str] = None,
              artist_id: Optional[str] = None, track_id: Optional[str] = None,
              value: Optional[int] = None, external: bool = True) -> Optional[dict]:
        row = self.db.add_alert(kind, level, title, body, dedupe, artist_id, track_id, value)
        if row is None:
            return None
        self.broadcast("alert", row)
        if external:
            threading.Thread(target=self.push, args=(title, body), daemon=True).start()
        return row

    def push(self, title: str, body: str, settings: Optional[Dict] = None) -> List[Dict[str, str]]:
        s = settings or self.get_settings()
        results = []
        if s.get("notify_macos") and sys.platform == "darwin":
            script = "display notification %s with title %s subtitle %s%s" % (
                _applescript_str(body), _applescript_str(title), _applescript_str(APP_NAME),
                ' sound name "Glass"' if s.get("notify_sound", True) else "")
            try:
                r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
                results.append({"channel": "macOS", "ok": r.returncode == 0,
                                "info": (r.stderr or b"").decode("utf-8", "replace")[:120]})
            except (OSError, subprocess.SubprocessError) as e:
                results.append({"channel": "macOS", "ok": False, "info": str(e)})
        token, chat = (s.get("telegram_token") or "").strip(), (s.get("telegram_chat_id") or "").strip()
        if token and chat:
            ok, info = _post_json("https://api.telegram.org/bot%s/sendMessage" % token,
                                  {"chat_id": chat, "text": "%s\n%s" % (title, body)})
            results.append({"channel": "Telegram", "ok": ok, "info": info})
        hook = (s.get("discord_webhook") or "").strip()
        if hook:
            ok, info = _post_json(hook, {"content": "**%s**\n%s" % (title, body)})
            results.append({"channel": "Discord", "ok": ok, "info": info})
        return results
