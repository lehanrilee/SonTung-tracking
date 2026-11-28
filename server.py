#!/usr/bin/env python3
"""SƠN TÙNG M-TP's DATA TRACKING — start the local web app.

    python3 server.py            # http://127.0.0.1:8686
    python3 server.py --open     # also open the browser
"""
import argparse
import os
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)


def main() -> None:
    if sys.version_info < (3, 8):
        sys.exit("Cần Python 3.8 trở lên.")
    from tracker.app import App
    from tracker.web import TrackerHTTPServer

    p = argparse.ArgumentParser(description="SƠN TÙNG M-TP's DATA TRACKING")
    p.add_argument("--host", default=os.environ.get("TRACKER_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("TRACKER_PORT", "8686")))
    p.add_argument("--data", default=os.environ.get("TRACKER_DATA", os.path.join(ROOT, "data")))
    p.add_argument("--open", action="store_true", help="mở trình duyệt sau khi chạy")
    p.add_argument("--no-engine", action="store_true", help="chỉ chạy giao diện, không tự cập nhật")
    args = p.parse_args()

    app = App(args.data)
    try:
        server = TrackerHTTPServer((args.host, args.port), app)
    except OSError as e:
        sys.exit("Không mở được cổng %s (%s). App có thể đang chạy rồi." % (args.port, e))
    if not args.no_engine:
        app.start()
    url = "http://%s:%d" % ("127.0.0.1" if args.host in ("0.0.0.0", "") else args.host, args.port)
    print("SƠN TÙNG M-TP's DATA TRACKING đang chạy tại %s  (Ctrl+C để dừng)" % url, flush=True)
    if args.open:
        threading.Timer(1.2, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng.")


if __name__ == "__main__":
    main()
