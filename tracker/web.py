"""Tiny HTTP layer: static files, JSON API and live events (SSE)."""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, List, Optional, Pattern, Tuple
from urllib.parse import parse_qs, unquote

WEB_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

mimetypes.add_type("font/woff", ".woff")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


Route = Tuple[str, Pattern, str]


def _routes() -> List[Route]:
    table = [
        ("GET", r"/api/state", "state"),
        ("GET", r"/api/series", "series"),
        ("GET", r"/api/songs", "songs"),
        ("POST", r"/api/songs", "add_songs"),
        ("GET", r"/api/songs/(?P<track_id>[A-Za-z0-9]{22})", "song_detail"),
        ("DELETE", r"/api/songs/(?P<track_id>[A-Za-z0-9]{22})", "unpin_song"),
        ("GET", r"/api/youtube", "youtube"),
        ("GET", r"/api/youtube/(?P<video_id>[A-Za-z0-9_-]{11})", "youtube_video"),
        ("GET", r"/api/newsong", "new_song"),
        ("GET", r"/api/anniversaries", "anniversaries"),
        ("GET", r"/api/tiktok", "tiktok"),
        ("GET", r"/api/social", "social"),
        ("GET", r"/api/posts/(?P<network>[a-z]+)", "social_posts"),
        ("GET", r"/api/artists", "artists"),
        ("POST", r"/api/artists", "add_artists"),
        ("GET", r"/api/artists/(?P<artist_id>[A-Za-z0-9]{22})", "artist_detail"),
        ("DELETE", r"/api/artists/(?P<artist_id>[A-Za-z0-9]{22})", "remove_artist"),
        ("POST", r"/api/artists/(?P<artist_id>[A-Za-z0-9]{22})/main", "set_main"),
        ("POST", r"/api/artists/(?P<artist_id>[A-Za-z0-9]{22})/peak", "set_peak"),
        ("GET", r"/api/leaderboard", "leaderboard"),
        ("GET", r"/api/records", "records"),
        ("GET", r"/api/viberate", "viberate"),
        ("GET", r"/api/alerts", "alerts"),
        ("POST", r"/api/alerts/seen", "alerts_seen"),
        ("GET", r"/api/weekly", "weekly"),
        ("GET", r"/api/wrapped", "wrapped"),
        ("GET", r"/api/countdown", "countdown"),
        ("GET", r"/api/settings", "get_settings"),
        ("POST", r"/api/settings", "save_settings"),
        ("POST", r"/api/refresh", "refresh"),
        ("POST", r"/api/notify/test", "notify_test"),
        ("GET", r"/api/search", "search"),
        ("GET", r"/api/export\.csv", "export_csv"),
    ]
    return [(m, re.compile("^" + p + "$"), name) for m, p, name in table]


ROUTES = _routes()


class Handler(BaseHTTPRequestHandler):
    server_version = "SonTungTracker/1.0"
    protocol_version = "HTTP/1.1"

    # quieter console
    def log_message(self, fmt, *args):  # noqa: N802
        if os.environ.get("TRACKER_HTTP_LOG"):
            super().log_message(fmt, *args)

    def do_GET(self):  # noqa: N802
        self._dispatch("GET")

    def do_POST(self):  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self):  # noqa: N802
        self._dispatch("DELETE")

    # ---------------------------------------------------------------- helpers
    @property
    def app(self):
        return self.server.app  # type: ignore[attr-defined]

    def _send(self, status: int, body: bytes, ctype: str, extra: Optional[dict] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ApiError(415, "Yêu cầu không hợp lệ")  # blocks cross-site form posts
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError(400, "Dữ liệu gửi lên không hợp lệ")
        return data if isinstance(data, dict) else {}

    # --------------------------------------------------------------- dispatch
    def _dispatch(self, method: str) -> None:
        path, _, qs = self.path.partition("?")
        path = unquote(path)
        params = {k: v[-1] for k, v in parse_qs(qs).items()}
        try:
            if path == "/api/events" and method == "GET":
                return self._events()
            if path.startswith("/api/"):
                for m, pattern, name in ROUTES:
                    match = pattern.match(path)
                    if match and m == method:
                        handler: Callable = getattr(self.app, name)
                        body = self._body() if method == "POST" else {}
                        result = handler(params=params, body=body, **match.groupdict())
                        if isinstance(result, tuple) and len(result) == 3 and isinstance(result[0], bytes):
                            data, ctype, headers = result
                            return self._send(200, data, ctype, headers)
                        return self._json(200, result if result is not None else {"ok": True})
                raise ApiError(404, "Không có API này")
            if method == "GET":
                return self._static(path)
            raise ApiError(405, "Method not allowed")
        except ApiError as e:
            self._json(e.status, {"error": e.message})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # pragma: no cover - last resort
            traceback.print_exc()
            try:
                self._json(500, {"error": "Lỗi máy chủ: %s" % e})
            except OSError:
                pass

    def _static(self, path: str) -> None:
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB_ROOT, path.lstrip("/")))
        if not full.startswith(WEB_ROOT + os.sep) or not os.path.isfile(full):
            raise ApiError(404, "Không tìm thấy")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "text/javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def _events(self) -> None:
        q: "queue.Queue[Tuple[str, dict]]" = self.app.notifier.subscribe()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.wfile.write(b"retry: 5000\n\n")
            self.wfile.flush()
            while True:
                try:
                    event, data = q.get(timeout=20)
                    payload = json.dumps(data, ensure_ascii=False)
                    self.wfile.write(("event: %s\ndata: %s\n\n" % (event, payload)).encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.app.notifier.unsubscribe(q)
            self.close_connection = True


class TrackerHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, app):
        super().__init__(addr, Handler)
        self.app = app
