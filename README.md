# SƠN TÙNG M-TP's DATA TRACKING

Web app theo dõi **tổng stream Spotify**, **stream từng bài hát**, **monthly listeners** và **followers** của Sơn Tùng M-TP, so sánh trực tiếp với các nghệ sĩ Vpop khác, kèm thông báo mỗi khi chạm mốc.

Mọi con số đều **chính xác tới từng đơn vị** (không làm tròn) và luôn kèm **ngày giờ cập nhật**.

## Tính năng

- **Tổng quan**: tóm tắt các chỉ số, hành trình tới **1.000.000.000 stream** (số hiện tại / 1 tỷ, % đã đạt, ngày dự kiến chạm mốc), tiểu sử từ Spotify.
- **Đối thủ = Top 10 Vpop theo số mới nhất**, tự cập nhật mỗi lần quét. Ngoài ra còn có bất kỳ ai cách ≤ 100M và người bạn tự thêm (dán link Spotify hoặc gõ tên, nhiều người một lúc).
- **Radar nguy hiểm** (ngưỡng đổi được trong Cài đặt):
  - cách ≤ 30.000.000 → **NGUY HIỂM**
  - ≤ 100.000.000 → **TIỀM NĂNG NGUY HIỂM**
  - xa hơn → **CHƯA CÓ VẤN ĐỀ**
  - vượt mặt → **ĐÃ VƯỢT MẶT**
- **So sánh trực quan**:
  - biểu đồ cột "Ai đang dẫn đầu", "Còn cách Sơn Tùng bao nhiêu"
  - diễn biến theo thời gian
  - bảng Tổng / Đứng tên đầu / Bài chung
- **Bài hát**:
  - mọi bài của Tùng trên Spotify, kèm lượt tăng và mốc kế tiếp
  - **thêm bài mới bằng link Spotify** (bài hoặc album)
  - tự phát hiện bài mới, có đếm ngược tới **SUPERCAR** (20:00 03/12/2026)
- **Top Vpop**: bảng xếp hạng tổng stream của ~55 nghệ sĩ Vpop (thêm người được).
- **Kỷ lục Vpop**:
  - Top 5 monthly listeners hiện tại và peak
  - nghệ sĩ và bài hát nhiều stream nhất
  - stream 24h cao nhất, kỷ lục 1 ngày
- **Viberate Top 10**: chỉ số Viberate Popularity của *Top Artists From Vietnam*.
- **Thông báo** khi:
  - tổng stream chạm mỗi mốc **+10.000.000** (850, 860, 870 triệu…)
  - bài hát chạm mốc (bài mới thì mỗi +1.000.000)
  - đối thủ vào vùng nguy hiểm, có bài mới
- **Kênh thông báo**: trong web, thông báo macOS, thông báo trình duyệt, và tuỳ chọn **Telegram / Discord**.
- Giao diện **đen–đỏ**, chuyển **Dark/Light**, tải **CSV** lịch sử.
- Font: *1FTV VIP Besides* (tiêu đề), *SCCTLM Nha Trang Duo Display* (tiêu đề nhỏ), *Be Vietnam Pro* (nội dung). Font được đọc từ máy bạn, không đưa lên repo.

## Chạy app

Yêu cầu: macOS có `python3` (đi kèm Command Line Tools). **Không cần cài thêm thư viện nào.**

- **Cách 1**: bấm đúp `start.command`.
- **Cách 2**: trong Terminal:

```bash
python3 server.py --open      # mở http://127.0.0.1:8686
```

App tự kiểm tra Spotify mỗi **15 phút** (đổi được trong Cài đặt) khi đang chạy. Muốn app luôn chạy nền mỗi khi mở máy:

```bash
scripts/install-autostart.sh     # bật
scripts/uninstall-autostart.sh   # tắt
```

Dữ liệu lưu ở `data/tracker.db` (SQLite, không đưa lên GitHub).

## Nguồn dữ liệu & cách tính

| Số liệu | Nguồn | Tần suất |
|---|---|---|
| Stream từng bài, monthly listeners, followers | **Spotify** (dữ liệu web player công khai, đọc trực tiếp) | kiểm tra mỗi 15 phút; Spotify cập nhật lượt nghe ~1 lần/ngày |
| Lịch sử monthly listeners 28 ngày | [MusicMetricsVault](https://www.musicmetricsvault.com/) | 1 lần/ngày/nghệ sĩ |
| Viberate Popularity (Top 10 Việt Nam) | [Viberate](https://www.viberate.com/music-charts/top-artists-from-vietnam/) | 6 giờ/lần |

**Tổng stream** cộng lượt nghe của *mọi bài có tên nghệ sĩ* trên Spotify:
- tính album, single, EP của nghệ sĩ và bài góp mặt ở phát hành của người khác;
- **không** tính album tổng hợp "Various Artists";
- bài trùng ở nhiều phát hành chỉ tính 1 lần.

Đây cũng là cách tính của **app.artist.tools**. Với Sơn Tùng M-TP, app ra **965.338.200**, khớp từng đơn vị với artist.tools.

Đối chiếu với các trang khác (28/11/2026):

| Nguồn | Sơn Tùng M-TP | HIEUTHUHAI | Ghi chú |
|---|---|---|---|
| App này (Spotify trực tiếp) | 965.338.200 | 937.867.908 | chính xác, mới nhất |
| app.artist.tools | 965.338.200 | 938.002.371 | cùng cách tính |
| Chartmasters | Lead 965,4M | Lead 913,3M + Feat 25,1M = 938,4M | số làm tròn, cũ hơn 7 ngày; tách Lead/Feat theo phân loại credit riêng |
| kworb | 874.256.696 | 825.566.488 | cập nhật chậm, thiếu nhiều bài |

- **"Đứng tên đầu"** trong app = các bài mà nghệ sĩ được ghi tên **đầu tiên** trên Spotify.
- **Peak monthly listeners** là số cao nhất trong: lịch sử 28 ngày (MusicMetricsVault), số app tự ghi nhận, và kỷ lục bạn **tự nhập** từ nguồn khác (trang *Kỷ lục*).
- Lý do phải tự nhập: Spotify không công khai lịch sử monthly listeners.

App chỉ gửi rất ít yêu cầu và giãn cách đều, để không bị chặn IP.

## Cấu trúc

```
server.py            chạy web app
tracker/             backend (Python thuần)
  spotify.py         đọc dữ liệu Spotify
  catalog.py         gộp bài trùng, tính tổng stream
  engine.py          vòng cập nhật 15 phút, mốc, cảnh báo, Top 10 tự động
  analytics.py       vùng nguy hiểm, mốc 10M, tốc độ tăng, dự báo
  viberate.py, mmv.py  nguồn Viberate / MusicMetricsVault
  app.py, web.py, db.py, notifier.py
web/                 giao diện (HTML/CSS/JS + Chart.js)
tests/               test tự động: python3 -m unittest discover -s tests
```

## Ghi chú

Dữ liệu được lấy từ các trang công khai. App **không** liên kết với Spotify, Viberate, MusicMetricsVault hay M-TP Entertainment.

---

© 2026 SƠN TÙNG M-TP's DATA TRACKING. All rights reserved. · Credit: [@lehanrilee](https://github.com/lehanrilee)
