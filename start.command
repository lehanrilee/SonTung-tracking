#!/bin/bash
# Double-click to open SƠN TÙNG M-TP's DATA TRACKING (starts the server if needed).
cd "$(dirname "$0")" || exit 1
URL="http://127.0.0.1:8686"
if curl -s -o /dev/null --max-time 2 "$URL/api/state"; then
  open "$URL"
  exit 0
fi
mkdir -p data
echo "Đang khởi động SƠN TÙNG M-TP's DATA TRACKING… (đóng cửa sổ này để dừng)"
exec python3 server.py --open
