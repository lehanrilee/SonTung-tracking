# SƠN TÙNG M-TP's DATA TRACKING

Website theo dõi **tổng stream Spotify**, **stream từng bài hát**, **monthly listeners** và **followers** của Sơn Tùng M-TP, kèm bảng Top Vpop, kỷ lục và thông báo mỗi khi chạm mốc.

Mọi con số đều **chính xác tới từng đơn vị** (không làm tròn) và luôn kèm **ngày giờ cập nhật**.

🔗 **Website:** https://lehanrilee.github.io/SonTung-tracking/

## Website (bản public, chỉ để xem)

- **Tổng quan**: tóm tắt chỉ số, hạng Top Vpop, hành trình tới **1.000.000.000 stream** (số hiện tại / 1 tỷ, % đã đạt, ngày dự kiến), tiểu sử từ Spotify.
  - Bấm vào ô **Tổng stream Spotify** trên bản công khai hoặc bản riêng để mở **Stream theo ngày**. Chọn 7 ngày, 30 ngày hoặc tất cả. Đổi **Đến ngày** để đưa ngày muốn xem lên dòng đầu, bấm **Mới nhất** để trở về dữ liệu gần nhất.
- **Lịch mốc**: mọi mốc sắp đạt của bài hát, MV, tổng stream, tổng lượt xem YouTube, xếp theo ngày dự kiến (30 ngày, 90 ngày, 1 năm), và các mốc vừa đạt. Ngày là ước tính: số còn thiếu chia cho mức tăng mỗi ngày (Spotify trung bình 7 ngày, YouTube 24 giờ); mốc còn hơn 2 tháng chỉ ghi đầu, giữa hoặc cuối tháng.
  - **Ngày kỷ niệm** bài hát, MV tròn năm nằm chung trong lịch (bấm nút **Kỷ niệm** để xem đủ cả năm, chia theo tháng, gồm MV, bài hát, remix, album và các **ngày đặc biệt** như sinh nhật, debut), kèm lượt xem và stream hiện tại. Tính từ ngày ra mắt lần đầu theo giờ Việt Nam: ngày đã xác nhận (qua báo chí hoặc do chủ web cung cấp) nằm trong [`config/anniversaries.json`](config/anniversaries.json); MV khác trên kênh lấy đúng thời điểm đăng do YouTube Data API trả về và tự được thêm. Không dùng ngày trên Spotify (có bài lên Spotify trễ nhiều năm; trừ bản remix phát hành thẳng lên Spotify) hay ngày trên trang video (theo giờ Mỹ, MV ra lúc 0h bị lùi một ngày).
- **Bản tin tuần** (chỉ bản riêng): xem phần *Bản riêng của chủ web*.
- **So sánh**: biểu đồ tổng stream, monthly listeners, followers của Sơn Tùng M-TP và Top 10 Vpop (theo số mới nhất), diễn biến theo thời gian.
- **Bài hát**: mọi bài của Tùng trên Spotify, lượt tăng, mốc kế tiếp; **hạng Spotify Việt Nam mỗi ngày** của mọi bài trong Top 200 (bấm vào bài để xem từng ngày); tự phát hiện bài mới; đếm ngược tới **SUPERCAR** (20:00 03/12/2026).
- **YouTube**: kênh *Sơn Tùng M-TP Official* — subscribers YouTube công bố và mốc kế tiếp, bộ đếm subscribers trực tiếp (ước tính của Livecounts.io), tổng lượt xem (không tính Shorts) kèm mốc kế tiếp, từng MV với lượt xem, lượt thích, bình luận (số đầy đủ), tăng trong 24h, mốc kế tiếp; tự phát hiện MV mới (SUPERCAR được ghim và đếm mỗi ~15 phút).
  - Ở cả hai bản, bấm **Tổng lượt xem (không tính Shorts)** để xem mức tăng từng ngày, chênh lệch so với hôm trước và tổng lượt xem. Chọn **7 ngày**, **30 ngày**, **Tất cả** hoặc đổi **Đến ngày** để tra một ngày cụ thể.
  - Mức tăng trong ngày bằng tổng ghi nhận lần cuối trong ngày trừ tổng cuối ngày liền trước theo giờ Việt Nam. Hôm nay **tạm tính** đến giờ hiển thị. Chỉ so sánh hai ngày trọn vẹn liên tiếp. Thiếu dữ liệu sẽ hiện **N/A**. Ô tổng vẫn hiển thị mức tăng trong 24 giờ gần nhất.
- **New Songs**: theo dõi riêng 1 bài sắp ra mắt (đang là **SUPERCAR**), trong **15 ngày đầu** (một "campaign"); sau đó bài được bỏ ghim và theo dõi như mọi bài khác ở tab Bài hát, YouTube. Trước giờ ra mắt: logo bài hát (bản trắng cho giao diện tối, bản đen cho giao diện sáng), đồng hồ đếm ngược và chiếc xích lô lăn bánh về đích — đường luôn chạy, xe tiến dần theo 7 ngày cuối và về đích đúng giờ ra mắt; các ô số và bảng hiện **N/A**, biểu đồ dựng sẵn khung (chưa có dữ liệu). Sau khi ra mắt: YouTube — lượt xem, lượt thích, bình luận, **peak công chiếu** (người xem cùng lúc cao nhất khi MV công chiếu, đếm mỗi 5 giây), các mốc 1 triệu, 5 triệu, 10 triệu, 15 triệu… lượt xem đạt sau bao lâu, lượt xem 24 giờ đầu, mỗi giờ, mỗi ngày, thịnh hành tại Việt Nam và các nước, BXH YouTube toàn cầu theo lượt xem 24 giờ (cập nhật nhiều lần mỗi ngày); Spotify — số stream, mốc mỗi 1 triệu stream, **7 ngày đầu** (stream 7 ngày, Peak 24h, hạng cao nhất và tổng stream trên BXH Spotify Việt Nam), BXH Spotify hằng ngày từng nước. Mỗi bảng ghi rõ nguồn. Khi chưa có bài sắp ra mắt: ảnh Tùng hoà vào nền và lời nhắn chờ sản phẩm kế tiếp.
  - **Tổng kết 15 ngày đầu** (link thẳng: `#/tong-ket` mở bài mới nhất, `#/tong-ket/supercar` mở đúng bài): mỗi bài là một ô thu gọn (thumbnail, tên, ngày phát hành), bấm vào thì xổ số liệu, bài mới nhất ở trên cùng. Khi một bài đủ 15 ngày, app tự giữ lại số liệu của bài đó (`tracker/recap.py`): lượt xem, lượt thích, bình luận sau 1 giờ, 24 giờ, 7 ngày, 15 ngày, peak công chiếu, các mốc, hạng thịnh hành cao nhất từng nước, hạng từng ngày trên BXH Spotify và Apple Music Việt Nam. Bài mới không ghi đè bài cũ; có từ 2 bài trở lên thì chọn các bài muốn so sánh như ở tab Bài hát. Hạng thịnh hành từng nước của SUPERCAR được đọc lại từ các bản cũ của chính website này. Bản riêng có nút **Tạo ảnh tổng kết**.
- **TikTok**: mọi video của kênh @capyboiii_7 có hình preview, lượt xem, thích, bình luận, chia sẻ, lưu và mức tăng 24 giờ (dòng tổng ở trên cùng, số lượng video trên 1M tim và trên 1M view so với tổng số video, 4 video nổi bật nhất, sắp xếp, nhãn AD); **TikTok đang nói gì về Sơn Tùng** trong 24/48 giờ qua (chủ đề, tài khoản, lượt xem, tương tác, video nổi bật); số video của từng **sound**; số video và lượt xem của từng **hashtag**. Dưới mỗi video có 3 từ người ta nhắc nhiều nhất trong bình luận, bấm vào để xem đủ dạng đám mây từ.
- **Social**: Facebook, Instagram, TikTok, X, Threads của Sơn Tùng M-TP — bảng tổng quan, biểu đồ so sánh follower giữa các nền tảng (kèm YouTube, Spotify), rồi bấm **logo** từng nền tảng để xem: follower (số chính xác) và mức tăng 24 giờ / 7 ngày, biểu đồ follower theo thời gian, **5 bài gần nhất** với tương tác từng bài và **ER** (engagement rate) xếp loại 5 mức *Low · Average · Good · Very good · Excellent*; logo **Apple Music**: các bài của Tùng trên BXH Apple Music Việt Nam (Top 200 hằng ngày). Tab New Songs có thêm phần Apple Music: hạng của bài mới trên BXH Apple Music 18 quốc gia.
- **Top Vpop**, **Kỷ lục** (monthly listeners hiện tại/peak, bài hát và nghệ sĩ nhiều stream nhất, stream 24h qua, Peak 24h stream kèm ngày đạt đỉnh), **Viberate Top 10**.
- **Thông báo**: chỉ các mốc của **Sơn Tùng M-TP** (mỗi +10.000.000 tổng stream, mốc từng bài, bài mới lên Spotify, mốc 1 tỷ; YouTube: mỗi +10.000.000 view một MV, mốc subscribers, mỗi +100.000.000 tổng view, MV mới). Bài mới trong 15 ngày đầu: cùng các mốc với tab New Songs (YouTube 1, 5, 10, 15… triệu view; Spotify mỗi +1 triệu stream) và peak công chiếu.
- Giao diện đen–đỏ, Dark/Light, dùng tốt trên điện thoại (thêm vào màn hình chính như một app), tải CSV lịch sử.

Website **không có ô nhập hay nút chỉnh sửa nào**, và được giữ trung lập — chỉ có số liệu, không so bì hay gắn nhãn nghệ sĩ khác.

## Cách website tự cập nhật

GitHub Actions ([`.github/workflows/update.yml`](.github/workflows/update.yml)) chạy **khoảng 15 phút/lần** (GitHub có thể trễ vài phút):

1. lấy cơ sở dữ liệu từ nhánh `data` (đã mã hoá, giải bằng `PRIVATE_KEY`);
2. áp dụng [`config/tracking.json`](config/tracking.json);
3. đọc số mới từ Spotify (Spotify cập nhật lượt nghe ~1 lần/ngày), YouTube, Facebook, Instagram, TikTok, X, Threads và BXH Apple Music;
4. lưu lại nhánh `data` (mã hoá), dựng website tĩnh và đăng lên nhánh `gh-pages` (GitHub Pages).

Lịch của GitHub chạy thất thường (có lúc vài giờ không chạy), nên **mỗi lần chạy tự hẹn lần kế tiếp sau ~15 phút**. Các lần chạy không bị chồng lên nhau: mỗi lúc chỉ có tối đa 1 lần đang chờ, lần mới thay lần cũ.

Quanh giờ ra mắt bài mới (từ 15 phút trước tới 6 giờ sau `upcoming.release_at`), mỗi lần chạy đếm lượt xem MV mới **mỗi phút** tới phút thứ ~12 rồi hẹn lần kế tiếp **ngay lập tức** (`WATCH_RELEASE`), để biết chính xác MV đạt từng mốc sau bao nhiêu phút. Nếu MV **công chiếu** (Premiere), lần chạy bắt đầu trong vòng 25 phút trước giờ ra mắt theo dõi buổi công chiếu trước tiên — đọc YouTube **đúng nhịp trang YouTube tự cập nhật**: số người đang chờ ~30 giây/lần, từ 1 phút trước giờ công chiếu và trong lúc công chiếu số người xem cùng lúc **~5 giây/lần** (bản cập nhật nhỏ `updated_metadata` mà chính trang YouTube hỏi; lỗi thì đọc trang video, rồi YouTube Data API) cho tới khi công chiếu xong (tối đa 20 phút sau giờ ra mắt) để có **peak công chiếu** — rồi mới cập nhật như thường (lần chạy đó có thể kéo dài tới ~50 phút). Lần chạy này được hẹn đúng **25 phút trước giờ công chiếu** (`PREMIERE_RUN_AT`). Trong lúc theo dõi:
- mỗi số mới được gửi **ngay** tới các trang đang mở website qua [ntfy.sh](https://ntfy.sh) (miễn phí, không cần tài khoản; ~1 giây), kèm **chữ ký số Ed25519** (secret `LIVE_SIGN_KEY`) — trang chỉ hiện số có chữ ký đúng của app, ai gửi số giả lên kênh ntfy đều bị bỏ qua. Số không đổi chỉ gửi lại sau 30 giây; tối đa 230 tin/lần chạy (ntfy.sh cho 250 tin/ngày mỗi địa chỉ IP); ntfy.sh từ chối thì ngừng gửi, website vẫn cập nhật như dưới;
- website cũng được **đăng giữa chừng** (`LIVE_SITE`, `scripts/push-site.sh`): ~6 phút/lần khi mọi người đang chờ, ngay khi buổi công chiếu bắt đầu rồi ~3 phút/lần (tối đa 8 lần — GitHub Pages cho dựng website khoảng 10 lần/giờ, mỗi lần ~30 giây).

Trong **24 giờ đầu** sau giờ ra mắt, mỗi lần chạy còn kiểm tra kworb.net **mỗi 5 phút** (thịnh hành YouTube từng nước, thịnh hành toàn cầu và most viewed 24 giờ toàn cầu): trong 6 giờ đầu ngay trong vòng đếm view mỗi phút, sau đó trong ~12 phút đầu của mỗi lần chạy 15 phút (`watch_kworb`). Đọc có điều kiện (`If-Modified-Since`): trang kworb chưa đổi thì kworb chỉ trả "304 – không đổi", gần như không tốn gì. Thứ hạng vừa đổi thì website được **đăng ngay** (tối đa thêm 1 lần mỗi lượt chạy, để GitHub Pages không quá ~10 lần/giờ); website ghi cả giờ kworb làm danh sách thịnh hành (`Last-Modified`).

Trên tab New Songs, hàng **Trực tiếp** của YouTube có:
- **Lượt xem trực tiếp**: bộ đếm của [Livecounts.io](https://livecounts.io/) (khung nhúng chính thức), đọc lượt xem công khai của YouTube mỗi 2–3 giây ngay trong trình duyệt người xem — bật từ giờ ra mắt;
- **Phòng chờ & công chiếu**: số người đang chờ trong phòng chờ công chiếu, rồi số người xem cùng lúc khi công chiếu và peak, kèm biểu đồ. Từ 25 phút trước giờ công chiếu số chạy **trực tiếp** (ghi "trực tiếp · số lúc …"): người đang chờ ~30 giây/lần, người xem cùng lúc ~5 giây/lần — đúng nhịp trang YouTube tự cập nhật — tới trang ~1 giây sau khi app đọc. Trước đó: ~15 phút/lần theo website. Ô **Peak công chiếu** cũng cập nhật trực tiếp.

Chạy tay: tab **Actions → Cập nhật dữ liệu & website → Run workflow** (có tuỳ chọn *đếm lại toàn bộ* và *gửi thông báo thử*).

## Sao lưu dữ liệu

Nhánh `data` chỉ giữ bản mới nhất. Lần cập nhật đầu tiên mỗi ngày lưu thêm một bản (đã mã hoá) ở nhánh `backup/NĂM-THÁNG-NGÀY` (`scripts/backup-data.sh`). Giữ 7 bản mới nhất và bản đầu tiên của mỗi tháng.

Khôi phục một bản (VD ngày 29/12/2026): tắt workflow trong tab **Actions**, chờ lượt đang chạy xong, chạy lệnh dưới, rồi bật lại workflow. Số liệu ghi sau bản đó sẽ mất.

```bash
git fetch origin backup/2026-12-29 && git push --force origin FETCH_HEAD:refs/heads/data
```

## Thay đổi nội dung theo dõi

Chỉ chủ repo thay đổi được, bằng cách sửa `config/tracking.json` (website tự cập nhật sau vài phút):

| Mục | Ý nghĩa |
|---|---|
| `settings` | mốc thông báo (`milestone_step`, `song_milestone_step`, `new_song_step`; YouTube: `yt_milestone_step`, `yt_new_step`, `yt_subs_step`, `yt_total_step`), mục tiêu (`target`), số nghệ sĩ so sánh (`auto_rival_top`), ngưỡng cảnh báo riêng (`danger_gap`, `potential_gap`)… |
| `upcoming` | bài sắp phát hành: `title`, `release_at` (giờ Việt Nam, dạng `2026-12-03T20:00:00+07:00`), `logo` (tên logo trong `web/assets/logo-<logo>-white.png` / `-black.png`, VD `supercar`; bỏ trống thì hiện tên bài), `youtube` (link MV / link công chiếu; bỏ trống thì app tự tìm MV theo tên bài trên kênh) |
| `youtube` | `channel`: ID kênh (`UC…`); `add`: link MV muốn theo dõi thêm (VD MV đăng ở kênh khác); `hide`: link video không muốn theo dõi |
| `songs` / `unpin_songs` | link Spotify bài hát/album cần ghim theo dõi / bỏ ghim |
| `rivals` / `hide_rivals` | link nghệ sĩ luôn đưa vào / bỏ khỏi nhóm so sánh |
| `pool` | thêm nghệ sĩ vào bảng Top Vpop |
| `ml_peaks` | kỷ lục monthly listeners từ nguồn khác: `{"<link nghệ sĩ>": {"value": 2485000, "date": "2024-01-31", "source": "app.artist.tools", "url": "…"}}` |
| `social` | tài khoản của nghệ sĩ cho tab Social: `facebook`, `instagram`, `tiktok`, `x`, `threads` (link trang hoặc tên tài khoản; để trống = không theo dõi) |
| `tiktok` | `listen`: các hashtag sự kiện mà tab TikTok luôn tìm (VD `"yfesthanoi"`); `accounts`: các kênh hay đăng về Sơn Tùng mà app luôn theo dõi (VD `"showbeat_official"`). Hashtag và kênh khác app tự tìm thêm. `by_hand`: số xem bằng mắt trong app TikTok cho video phải đăng nhập mới xem được, theo giờ Việt Nam, VD `{"7652742614004845844": {"views": "3.2M", "likes": "251.4K", "read": "2026-12-30 23:10"}}`; web ghi rõ là số nhập tay và tự bỏ khi app đọc được số thật |
| `goatcounter` | bộ đếm lượt truy cập [GoatCounter](https://www.goatcounter.com) (link `https://<mã>.goatcounter.com/count` hoặc chỉ `<mã>`): đếm lượt xem từng tab và số người xem của bản public, không dùng cookie; số liệu chỉ chủ tài khoản GoatCounter xem được. Không đếm bản riêng `rieng.html`. Muốn bỏ qua lượt xem của chính mình trên bản public: mở `…/SonTung-tracking/#toggle-goatcounter` một lần trên mỗi máy |

## Bản riêng của chủ web

Trong **Đối thủ** hoặc **Tổng quan → Radar đối thủ**, bấm **Xem theo ngày** dưới tên một trong 10 đối thủ có nhiều stream nhất. Bạn cũng có thể bấm ô **Tổng stream** trong hồ sơ của họ. Bảng dùng lịch sử của từng nghệ sĩ, có cùng bộ lọc ngày và cách tính như bảng của Sơn Tùng M-TP. Danh sách tự đổi theo thứ hạng và không tính nghệ sĩ chính.

Tab **TikTok** gắn tag cho từng video nói về Sơn Tùng (hiện ở cả hai bản): **positive**, **neutral**, **negative**, **unknown**, theo lời khen, chê dành cho chính Sơn Tùng trong caption và hashtag, không tính theo tim hay lượt xem. Máy chấm bằng bộ từ trong `tracker/stance.py`, không tốn phí; máy không nghe được lời nói và không đọc được chữ trên hình. Chỉ **bản riêng** đổi được tag (ô **Đổi tag** dưới video): thay đổi được mã hoá bằng khoá của bản riêng, rồi nút **Đưa lên bản public** hỏi mật khẩu (secret `TAG_PASSWORD`; chưa đặt thì không hỏi; sai lần thứ hai thì khoá 6 tiếng trên máy đó) và mở sẵn một issue trên GitHub để bấm **Create**; lần cập nhật kế tiếp (~15–20 phút) đọc issue, đăng lên cả hai bản và tự đóng issue, các lần sau không ghi đè. Chỉ issue do chủ repo hoặc cộng tác viên của repo tạo mới được nhận: người chỉ có link riêng không đổi được tag trên web. Bản riêng còn có nút **Xuất report** (file Excel gồm mọi video khớp bộ lọc 24/48 giờ, chủ đề và tag đang chọn, tạo ngay trên máy người xem), nút **Sao chép danh sách** (link và số liệu để gửi đi) khi lọc theo tag, và app gửi thông báo riêng khi có video negative mới (tối đa 5 tin mỗi lần cập nhật, còn lại xem ở tab Thông báo).

Nút **Tạo ảnh** (tab Lịch mốc, Tổng quan, YouTube, cửa sổ từng bài và từng MV) vẽ ảnh để đăng ngay trên máy người xem: khổ dọc 1080×1920 (Story, TikTok), đứng 4:5 1440×1800 (bài đăng Facebook, Instagram) hoặc ngang 1920×1008 (tỉ lệ 1200×630 của Facebook), có cả YouTube và Spotify thì chia hai cột kèm logo, 12 hình nền có sẵn trong `web/assets` hoặc ảnh trong máy (chỉ mở trong trình duyệt, không gửi đi và không lưu lại), kéo và thu phóng được, kèm caption sửa và sao chép được. Mốc chưa đạt luôn ghi “Sắp chạm mốc” và ngày ước tính; ảnh “Đã chạm mốc” chỉ có cho mốc đã ghi nhận trong Thông báo.

Tab **Bản tin tuần** (`tracker/weekly.py`): lần cập nhật đầu tiên sau **08:00 sáng thứ Hai** tự tổng hợp tuần vừa xong, từ 0:00 thứ Hai đến hết Chủ nhật (stream, lượt xem, monthly listeners, follower, 5 bài và 5 MV tăng nhiều nhất, hạng Spotify Việt Nam so với tuần trước, clip TikTok nổi bật, mốc đã đạt) rồi gửi thông báo riêng. Thường xong trước 08:20, trễ lắm cũng trước 09:00. Nếu lúc đó Spotify chưa có số của Chủ nhật, hoặc cập nhật thêm sau đó (tới 13:00), app bổ sung phần Spotify vào bản tin rồi gửi thêm một thông báo ngắn. Nút **Hình đăng Facebook** tạo một hình 4:5 để đăng công khai: chỉ có 4 số chính, mốc đạt trong tuần và logo Bé Mây (`web/assets/logo-be-may.png`) ở góc. Cả hình này và trang đầu của PDF đều đổi được hình nền như công cụ Tạo ảnh (hình có sẵn hoặc ảnh từ máy, kéo, thu phóng). Nút **Tạo PDF** vẽ bản tin thành 4 trang A4 có hình ngay trên máy người xem (số chính, Spotify, YouTube và mạng xã hội, TikTok; bấm vào clip trong PDF để mở TikTok), xem trước rồi lưu hoặc gửi. Vẫn có bản chữ để sao chép, sửa được trước khi gửi; xem lại được 12 tuần gần nhất. Các số khác của bản tin giữ nguyên như lúc làm. Khoảng nào thiếu số thì mức tăng ghi dấu ≈ (chia đều giữa hai lần đọc hai bên khoảng thiếu) và nói rõ trong Ghi chú. Bản tin chỉ dùng số đã có; app chỉ tải thêm ảnh bìa của các bài và MV có trong bản tin, mỗi ảnh một lần (`data/wk/`), để vẽ được vào PDF.

Tab **Wrapped** (`tracker/wrapped.py`, link thẳng `#/wrapped`): tổng kết từng tháng và từng năm thành một bộ hình (stream, lượt xem, top 5 bài hát và MV, sản phẩm mới, monthly listeners, ngày đỉnh, hạng Spotify Việt Nam, follower, mốc đã đạt), có logo Bé Mây. Bấm vào hình để đổi hình nền, đổi khổ và lưu, hoặc lưu cả bộ một lần. Bản **tạm tính** tự hiện trong tuần cuối của tháng hoặc năm; ngày đầu tháng sau, khi đã có số Spotify của ngày cuối (khoảng 13:00, trễ lắm là sáng hôm sau), app chốt số, gửi thông báo riêng rồi giữ nguyên. Chỉ hạng Spotify Việt Nam được bổ sung sau khi chốt, vì bảng này ra chậm 1–2 ngày. Web lưu số mỗi ngày từ **29/11/2026**, nên Wrapped 2026 ghi rõ khoảng ngày trên từng hình và không ghi “nhiều nhất năm” cho những số chỉ có từ ngày đó; sản phẩm mới, tổng stream, tổng lượt xem và monthly listeners cao nhất năm (từ `ml_peaks`) thì đúng cho cả năm. Tháng đếm chưa đủ 20 ngày (tháng 11/2026) không có Wrapped. Mỗi hình có một câu bình luận vui theo số liệu: bấm vào câu ngay trên hình để sửa, đổi câu khác hoặc bỏ (nhớ trong trình duyệt của máy đó). Hình **Bài đăng** đếm số bài trên từng nền tảng: bài đã lưu ở tab Social, cộng các bài từ 29/11 đến 28/12/2026 lấy lại từ những bản web cũ (`tracker/posts_before.json`); TikTok và YouTube (kể cả Shorts) đếm cả kênh.

Tab **Sự kiện** (trang công khai chỉ có show và số của Sơn Tùng: những mục ghi `main: true` trong `battle`, lưu ở `data/events.json`, không có tên hay số của bên khác; bản riêng có đủ phần so sánh; `note` của event hiện ở cả hai; `tracker/countdown.py`, link thẳng `#/su-kien/<id>`): show và event có Sơn Tùng, chia theo năm rồi theo tháng diễn ra (mới nhất trước), mỗi event một ô bấm vào thì xổ ra. Thêm event ở mục `events` của `config/tracking.json`: `id`, `name`, `date`, `place`, `note`, `recap` (một dòng tổng kết chuyện đã xảy ra, hiện ngay trên ô chưa mở ở cả hai trang, nên đừng ghi tên đối thủ), `photo` (tên hình trong `web/assets`; hình ở đó ai có link cũng xem được). Event có thêm `battle` thì so với show và nghệ sĩ khác; hiện có Countdown 2027, so các show đêm 31/12 theo số video TikTok mới của hashtag chính thức từng show, tính từ cùng một thời điểm; kèm bảng so Sơn Tùng M-TP, SOOBIN, Quang Hùng MasterD theo hashtag tên nghệ sĩ (đứng riêng, không cộng vào show nào) và số video YouTube nhắc tên show mà không cần hashtag (YouTube Data API, chỉ là mẫu). Thêm phần clip TikTok về từng nghệ sĩ trong 48 giờ (`tracker/clips.py`): lấy từ cùng lượt đọc của tab TikTok (không đọc hai lần, cộng các clip TikTok liệt kê ngay trên trang hashtag của show và nghệ sĩ, đọc ~15 phút/lần), mọi kênh có nhắc tên trong caption, kể cả fanpage; `fans` là fanpage của từng đối thủ, `own` là kênh chính chủ (bỏ ra). Mỗi nghệ sĩ có tối đa 10 clip, trang hiện 5; ảnh bìa lưu ở `data/cd/`. Phần tổng kết kèm biểu đồ nằm cuối event. Bảng thứ hai chỉ tính clip nhắc cả tên lẫn show của nghệ sĩ đó (`stage` của nghệ sĩ, `brand` của show). Có ghi số kênh đã đọc cho mỗi người, vì không bằng nhau. `night` và `night_end` là khung giờ diễn chung của các show. Đầu mỗi event ở bản riêng có phần tổng kết ai đang nhỉnh hơn (`verdict` trong `tracker/countdown.py`: ai dẫn nhiều mục đủ số hơn; mục có hashtag dùng chung với người khác, `mixed`, không tính cho nghệ sĩ). Danh sách show, từ khoá, hashtag, số nền và giờ ngừng đọc nằm trong `battle` của event đó; bỏ `battle` thì app ngừng đọc. Event đã qua cứ để nguyên trong config: app tự ngừng đọc sau `until` và giữ số cuối cùng để xem lại hoặc làm Wrapped. Show và nghệ sĩ có thể có `photo`, nghệ sĩ thêm `face` (hình tròn nhỏ). Chỉ là phần thảo luận đọc được trên TikTok, không phải bảng xếp hạng chính thức.

Trang riêng `rieng.html` — cùng giao diện, nhưng hiện thêm số liệu so sánh chi tiết và **toàn bộ** thông báo. Phần dữ liệu này được **mã hoá** (`data/private.json`). Lần đầu trên mỗi máy, mở bằng link có khoá:

```
https://lehanrilee.github.io/SonTung-tracking/rieng.html#k=<khoá>
```

Sau đó chỉ cần `https://lehanrilee.github.io/SonTung-tracking/rieng.html` (lưu bookmark hoặc thêm ra màn hình chính). Trang chính `/` luôn là bản public, kể cả trên máy của bạn.

- Khoá nằm trong secret `PRIVATE_KEY` của repo (người ngoài không đọc được). Khoá này cũng mã hoá cơ sở dữ liệu lưu ở nhánh `data` — repo công khai nhưng không ai đọc được dữ liệu nếu không có khoá.
- Trên máy đã mở khoá, góc trên có nhãn **🔒 Bản riêng** / **🔓 Bản public** để biết đang xem bản nào (bấm để chuyển).
- Xoá khoá khỏi một máy (VD máy mượn): mở `…/rieng.html#khoa`.
- Đổi khoá (link cũ hết hiệu lực): `python3 -c "from tracker import vault; print(vault.new_key())"` rồi cập nhật secret `PRIVATE_KEY`. Trước khi đổi, giải mã dữ liệu bằng khoá cũ (`PRIVATE_KEY=<khoá cũ> python3 -m tracker.vault decrypt tracker.db.enc tracker.db`) và mã hoá lại bằng khoá mới, nếu không lần cập nhật kế tiếp sẽ dừng lại (không xoá dữ liệu).

## Khoá YouTube (không hiện ở đâu trên website)

Secret `YOUTUBE_API_KEY` (khoá miễn phí của YouTube Data API v3, tạo tại [Google Cloud Console](https://console.cloud.google.com/apis/credentials)) chỉ dùng trên máy cập nhật của GitHub để lấy **số bình luận đầy đủ của MV trên 1 triệu bình luận** (trang video của YouTube chỉ hiện "1,2 Tr"), và số người xem cùng lúc khi công chiếu nếu trang YouTube không đọc được. Khoá không được ghi vào website, cơ sở dữ liệu hay thông báo lỗi; GitHub cũng tự che mọi secret trong log. Không có khoá, mọi số khác vẫn chính xác như thường.

Secret `LIVE_SIGN_KEY` (64 chữ số hex, khoá bí mật Ed25519) ký các số trực tiếp lúc công chiếu; website chỉ chứa khoá công khai tương ứng (trong `config.js`) để kiểm tra chữ ký. Tạo khoá mới: `python3 -c "import secrets; print(secrets.token_hex(32))"` rồi cập nhật secret — lần dựng website kế tiếp tự dùng khoá công khai mới. Không có secret: không có số trực tiếp, website vẫn cập nhật như thường.

## Đăng nhập Instagram & X (không hiện ở đâu trên website)

Instagram và X chỉ cho người **đã đăng nhập** xem số follower chính xác (Instagram) và danh sách bài đăng gần đây (Instagram, X). Máy cập nhật dùng phiên đăng nhập của một tài khoản phụ, lưu trong 2 secret của repo:

- `IG_SESSION`, `X_SESSION`: cookie đăng nhập (dạng JSON `{"cookie": "…", "ua": "…"}`; X kèm `"bearer"` — khoá công khai của website X). Không được ghi vào website, cơ sở dữ liệu hay thông báo lỗi; GitHub tự che secret trong log.
- Mỗi lần chạy gửi rất ít yêu cầu, đúng như website của Instagram/X tự gửi: Instagram 3 yêu cầu/lần chạy, X 1 yêu cầu/30 phút.
- Khi Instagram/X từ chối phiên đăng nhập: số liệu giữ nguyên (ghi rõ giờ đọc), app tạm nghỉ 3 giờ rồi thử lại (cập nhật secret đăng nhập mới thì thử lại ngay lần chạy kế tiếp) và gửi 1 **thông báo riêng** mỗi ngày ("🔑 Instagram/X: chưa đọc được…"). Cách xử lý: mở app Instagram/X của tài khoản phụ, xác nhận "Đây là tôi"; nếu vẫn lỗi, đăng nhập lại để lấy cookie mới và cập nhật secret. Instagram: chạy `python3 scripts/ig-login.py` (cần Google Chrome và `gh` đã đăng nhập GitHub) — script mở một cửa sổ Chrome riêng, bạn đăng nhập tài khoản phụ rồi bấm Enter; script tự kiểm tra đăng nhập đọc được Instagram rồi lưu vào secret `IG_SESSION` (không in cookie ra đâu cả).
- **Từ khoá bình luận từng bài** (`tracker/talk.py`; TikTok đọc riêng trong `tracker/tiktok.py`): 3 từ được nhắc nhiều nhất hiện dưới từng MV (tab YouTube) và từng bài Facebook, X (tab Social, mục *Lịch sử tương tác từng bài*), bấm vào để xem đủ dạng đám mây từ. Tính trên một phần bình luận công khai, không đăng nhập: YouTube tối đa 500 mỗi MV (YouTube Data API), X khoảng 70 câu trả lời (FxTwitter), Facebook 10 bình luận đứng đầu mỗi bài (chỉ để tham khảo). Facebook chỉ cho link của bài mới nhất: app giữ lại link đó về sau, bài cũ hơn thì thêm link ở `facebook_links` trong `config/tracking.json` (`["mấy chữ đầu của bài", "link"]`). Threads không hiện bình luận và Instagram chỉ hiện 12 bình luận mỗi bài cho người chưa đăng nhập, nên hai nơi này chưa có. App chỉ lưu từ đã đếm, không lưu bình luận hay tên người viết. Bài mới đọc lại mỗi ngày trong tuần đầu, sau đó mỗi tuần rồi mỗi tháng.
- **Lịch sử từng bài đăng** (Facebook, Instagram, X, Threads; `tracker/posts.py`): mọi bài app từng đọc được giữ lại kèm số cuối mỗi ngày, kể cả khi đã rớt khỏi 5 bài gần nhất. Mạng không còn liệt kê bài thì số dừng ở lần đọc cuối. TikTok: tab TikTok đã giữ cả kênh.
- Hơn 12 giờ chưa đọc được số mới (mọi nền tảng): mức tăng 24 giờ, 7 ngày hiện **N/A** kèm “Số cũ từ …”.
- Không có `IG_SESSION`: Instagram dùng khung nhúng công khai (số bài chính xác, follower làm tròn như "8.1M"). Không có `X_SESSION`: X vẫn có follower và số bài (qua FxTwitter), chỉ thiếu bài gần đây.

## Thông báo riêng (không hiện trên website)

**Nhắc ngày kỷ niệm** (`tracker/anniversary.py`): gửi riêng trước **7 ngày** và nhắc lại trước **1 ngày**, trong khoảng 8:00–22:00, không hiện trên bản public.

Mọi thông báo — kể cả biến động của nhóm so sánh — được gửi **riêng cho chủ web** qua kênh cài trong **Settings → Secrets and variables → Actions** của repo:

| Kênh | Secrets cần thêm |
|---|---|
| **ntfy** (app miễn phí iOS/Android, không cần tài khoản) | `NTFY_TOPIC` — tên kênh bí mật, đăng ký cùng tên trong app ntfy |
| **Email** (Gmail) | `SMTP_USER` (địa chỉ Gmail), `SMTP_PASSWORD` ([App password](https://myaccount.google.com/apppasswords)), tuỳ chọn `NOTIFY_EMAIL` (người nhận) |
| Discord | `DISCORD_WEBHOOK` |
| Telegram | `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` |

## Chạy trên máy (để phát triển)

Cần `python3` (macOS: đi kèm Command Line Tools). **Không cần cài thêm thư viện nào.**

```bash
python3 server.py --open                       # bản đầy đủ có chỉnh sửa: http://127.0.0.1:8686
python3 -m tracker.publish --out site          # cập nhật 1 lần + dựng website tĩnh vào site/
python3 -m unittest discover -s tests          # chạy test
```

Dữ liệu chạy trên máy lưu ở `data/tracker.db` (không đưa lên GitHub).

## Nguồn dữ liệu & cách tính

| Số liệu | Nguồn | Tần suất |
|---|---|---|
| Stream từng bài, monthly listeners, followers | **Spotify** (dữ liệu web player công khai, đọc trực tiếp) | ~15 phút/lần; Spotify cập nhật lượt nghe ~1 lần/ngày |
| Lịch sử monthly listeners 28 ngày | [MusicMetricsVault](https://www.musicmetricsvault.com/) | 1 lần/ngày/nghệ sĩ |
| Viberate Popularity (Top 10 Việt Nam) | [Viberate](https://www.viberate.com/music-charts/top-artists-from-vietnam/) | 6 giờ/lần |
| YouTube: lượt xem, lượt thích, bình luận từng MV; subscribers | **YouTube** (trang video công khai; bình luận trên 1 triệu từ YouTube Data API) | ~15 phút/lần; cả kênh 3 giờ/lần |
| Subscribers trực tiếp (**ước tính**) | [Livecounts.io](https://livecounts.io/youtube-live-subscriber-counter/UClyA28-01x4z60eWQ2kiNbA) (khung nhúng chính thức, chạy trong trình duyệt người xem) | ~5 giây/lần |
| New Songs: người đang chờ / người xem cùng lúc khi MV công chiếu | **YouTube** (bản cập nhật nhỏ của trang video, app đọc trên máy cập nhật của GitHub) → trang web qua [ntfy.sh](https://ntfy.sh), có chữ ký số | trực tiếp từ 25 phút trước giờ công chiếu: ~30 giây/lần (chờ), ~5 giây/lần (công chiếu) |
| New Songs: thịnh hành YouTube từng nước, ngày nhiều view nhất, BXH Spotify hằng ngày từng nước | [kworb.net](https://kworb.net/) (trang video YouTube và trang bài hát Spotify) | thịnh hành: 5 phút/lần trong 24 giờ đầu sau khi ra mắt (đổi hạng là đăng web ngay, đọc có điều kiện If-Modified-Since nên gần như không tốn gì của kworb), sau đó 1 giờ/lần; còn lại 3 giờ/lần |
| New Songs: thịnh hành toàn cầu | [kworb.net](https://kworb.net/youtube/trending.html) — MV thịnh hành toàn thế giới (kworb gộp danh sách thịnh hành YouTube của từng quốc gia): hạng, số quốc gia đang thịnh hành, hạng cao nhất | kworb làm lại ~30 phút/lần; app kiểm tra 5 phút/lần trong 24 giờ đầu, sau đó 1 giờ/lần |
| New Songs: most viewed 24 giờ · toàn cầu | [kworb.net](https://kworb.net/youtube/) — 500 MV được xem nhiều nhất thế giới trong 24 giờ qua (hạng, lượt xem 24 giờ, hạng cao nhất). BXH chính thức hằng ngày của [YouTube Charts](https://charts.youtube.com/charts/TopVideos/global/daily) chỉ mở được bằng trình duyệt (YouTube chặn đọc tự động bằng reCAPTCHA) nên chỉ có link để xem tay | kworb làm lại nhiều lần mỗi ngày; app kiểm tra 5 phút/lần trong 24 giờ đầu, sau đó 3 giờ/lần |
| Social: Facebook | trang Facebook công khai (follower, "đang nói về trang", số chính xác của bài mới nhất) + [Page Plugin](https://developers.facebook.com/docs/plugins/page-plugin/) chính thức của Facebook (5 bài gần nhất, số đã làm tròn như "71,4K") | ~15 phút/lần; bài đăng 30 phút/lần, bài mới hiện ngay lần cập nhật kế tiếp (khi số bài mới nhất trên trang không khớp bài đầu danh sách) |
| Social: Instagram | website Instagram, đọc bằng tài khoản đăng nhập (`IG_SESSION`) — số chính xác | ~15 phút/lần |
| Social: TikTok | trang TikTok công khai: follower, tổng lượt thích, số video (chính xác) | ~15 phút/lần |
| TikTok: video của kênh | danh sách video công khai của kênh trên tiktok.com; TikTok làm tròn lượt xem, thích, chia sẻ khi lớn, bình luận và lượt lưu chính xác | video mới nhất 30 phút/lần hoặc ngay khi có video mới; cả kênh 3 giờ/lần |
| TikTok: từ khoá trong bình luận | bình luận công khai của từng video trên kênh, khoảng 200 bình luận TikTok xếp lên đầu mỗi video (không phải tất cả, không gồm phần trả lời); chỉ lưu từ và số người viết từ đó, không lưu bình luận hay tên ai | 5 video mỗi 30 phút; đọc lại mỗi ngày (video dưới 7 ngày), mỗi tuần (dưới 30 ngày), mỗi tháng (cũ hơn) |
| TikTok: hashtag, sound | [khung nhúng chính thức](https://developers.tiktok.com/doc/embed-videos) của TikTok | 6 giờ/lần |
| TikTok: đang nói gì về Sơn Tùng | video công khai có tên Sơn Tùng trong caption hoặc hashtag, ở các kênh hay đăng về Sơn Tùng và dưới các hashtag (một mẫu, không phải toàn bộ TikTok; trang tìm kiếm của TikTok đòi captcha nên app không dùng) | 1 giờ/lần |
| Social: X | [FxTwitter](https://github.com/FxEmbed/FxEmbed) (follower, số bài) + website X đọc bằng tài khoản đăng nhập (`X_SESSION`, 5 bài gần nhất) | ~15 phút/lần; bài đăng 30 phút/lần |
| Social: Threads | trang Threads công khai, không cần đăng nhập (follower, số thread, các bài gần nhất Threads hiện cho người chưa đăng nhập — thường 4 bài; số chính xác) | ~15 phút/lần |
| Hạng Spotify Việt Nam hằng ngày (Top 200) của mọi bài | [kworb.net](https://kworb.net/spotify/country/vn_daily.html) (bản sao Spotify Charts); bài vào BXH lần đầu được lấy thêm ~30 ngày gần nhất | 3 giờ/lần (bảng ra 1 lần/ngày, chậm 1–2 ngày) |
| Apple Music: BXH Top Songs hằng ngày (Việt Nam; bài mới: 18 quốc gia) | [kworb.net](https://kworb.net/charts/apple_s/vn.html) (bản sao BXH Apple Music) — Apple không công khai số lượt nghe | 3 giờ/lần |
| Peak 24h stream (stream cao nhất 1 ngày tại Việt Nam) | [kworb.net](https://kworb.net/spotify/country/vn_daily_totals.html) (bản sao bảng xếp hạng Spotify Top 200 Việt Nam hằng ngày); ngày đạt đỉnh của các kỷ lục cũ tra trên [Spotify Charts](https://charts.spotify.com/charts/view/regional-vn-daily/latest) | 3 giờ/lần (bảng xếp hạng ra 1 lần/ngày) |

**YouTube**:
- lượt xem, lượt thích, bình luận là **số đầy đủ** đọc từ trang video (tiếng Đức, vì YouTube tiếng Anh/Việt rút gọn bình luận thành "217K");
- **tổng lượt xem** = cộng mọi video dài của kênh, **không tính Shorts** (bộ đếm của kênh lớn hơn vì gồm cả Shorts và video đã ẩn/xoá); thẻ này hiện số chính xác kèm thanh tiến tới mốc kế tiếp (mỗi 100.000.000);
- **subscribers**: YouTube chỉ công bố 3 chữ số đầu (VD 11,9 triệu), kể cả qua YouTube Data API; số chính xác chỉ chủ kênh thấy trong YouTube Studio. Bộ đếm "trực tiếp" là số **ước tính** của Livecounts.io (API của họ tự ghi `isStudioCount: false`), hiện bằng khung nhúng của họ kèm ghi nguồn như điều khoản yêu cầu; app không tải hay lưu số này (điều khoản Livecounts cấm thu thập dữ liệu tự động), thông báo mốc subscribers vẫn theo số YouTube công bố;
- chỉ theo dõi **MV**: MV chính thức, Visualizer, Remix, các phiên bản (softer, piano, karaoke…) và MV đời đầu nhận ra theo tên bài trên Spotify; không tính teaser, trailer, hậu trường, stage, livestream, quảng cáo, Shorts.

**Tổng stream** cộng lượt nghe của *mọi bài có tên nghệ sĩ* trên Spotify:
- tính album, single, EP của nghệ sĩ và bài góp mặt ở phát hành của người khác;
- **không** tính album tổng hợp "Various Artists";
- bài trùng ở nhiều phát hành chỉ tính 1 lần — kể cả lúc Spotify đang cập nhật lượt nghe (mỗi ngày, hoặc cập nhật bù sau đợt tạm dừng như mùa Wrapped) và một bản sao còn hiện số hôm trước: cùng tên, cùng độ dài, số lượt nghe chênh không quá 3% là cùng một bài, tính 1 lần theo số mới nhất;
- các phiên bản Spotify dùng **chung một bộ đếm** dù tên hơi khác ("[feat. X]", "(Remix)", " - From …", " - Live at …") — nhận ra vì cùng tên gốc và lượt nghe **giống hệt từng đơn vị** — cũng chỉ tính 1 lần (VD "hai mươi hai (22)" và "hai mươi hai (22) [feat. AMEE]" cùng 20.545.289); bản remix có lượt nghe riêng vẫn tính riêng;
- tổng stream của một nghệ sĩ tăng vọt (hơn 2% và hơn 5.000.000) hoặc giảm hơn 1% trong một lần đếm thì **chưa được ghi, chưa báo**: lần chạy sau đếm lại, khớp thì mới nhận (sáng 03/12/2026 một lần đếm đúng lúc Spotify cập nhật đã cộng trùng bài, làm tổng của Tùng và vài nghệ sĩ nhảy vọt vài chục đến vài trăm triệu — đã sửa số, xoá các thông báo sai, và sửa luôn lịch sử của AMEE, SOOBIN, Low G, GREY D, Đen vốn bị cộng trùng các phiên bản chung bộ đếm).

Spotify liệt kê danh sách phát hành hơi khác nhau theo quốc gia (máy cập nhật trên GitHub đặt ở nước ngoài), nên website **ghi nhớ mọi phát hành từng thấy** và luôn cộng đủ — tổng stream không nhảy lên/xuống theo nơi gửi yêu cầu.

Đây cũng là cách tính của **app.artist.tools**: ngày 28/11/2026 cả hai cùng ra **965.338.200** stream cho Sơn Tùng M-TP (khớp từng đơn vị; đếm từ Việt Nam hay từ Mỹ đều ra đúng số này).

- **Stream theo ngày** (Tổng quan) dùng ngày website ghi nhận thay đổi theo giờ Việt Nam. Số trên ô tổng là mức tăng ở lần cập nhật gần nhất. Trong bảng, **Tăng trong ngày** lấy tổng cuối cùng ghi nhận trong ngày trừ tổng cuối cùng hôm trước, gộp cả những ngày Spotify cập nhật nhiều lần. **So với hôm trước** là chênh lệch giữa hai mức tăng liên tiếp. Số âm ở cột này nghĩa là mức tăng thấp hơn hôm trước.
  - Ngày đầu có dấu * nếu chỉ tính được từ lúc bắt đầu theo dõi. Ngày hiện tại có thể thay đổi khi Spotify cập nhật tiếp.
  - Ngày chưa có số mới hoặc thiếu mốc để tính sẽ hiện **N/A**. Không chia đều mức tăng qua các ngày bị thiếu.
- **"Tăng 1 ngày"** (mục *Tăng mạnh*) = số stream một bài tăng giữa 2 lần Spotify cập nhật liền nhau (~1 lần/ngày), quy về 1 ngày. Cần ít nhất 1 lần Spotify cập nhật sau khi bắt đầu theo dõi mới có số.

- **"Đứng tên đầu"** = các bài mà nghệ sĩ được ghi tên **đầu tiên** trên Spotify.
- **Peak monthly listeners** = số cao nhất trong: số đỉnh do [kworb.net](https://kworb.net/spotify/listeners.html) ghi nhận hằng ngày từ Spotify (từ 03/2023, lưu trong `ml_peaks`, đối chiếu Wayback Machine), lịch sử 28 ngày (MusicMetricsVault) và số website tự ghi nhận — vì Spotify không công khai lịch sử monthly listeners. Kỷ lục mới sau này được website tự ghi nhận.
- **Peak 24h stream** = số stream cao nhất mà một bài từng đạt **trong 1 ngày tại Việt Nam**, theo bảng xếp hạng Spotify Top 200 Việt Nam hằng ngày (cột *PkStreams* của kworb.net, từ 03/2018). Chỉ tính bài **Vpop**: nghệ sĩ đứng tên đầu nằm trong danh sách theo dõi của website, hoặc có thành phố nghe nhiều nhất trên Spotify ở Việt Nam. **Ngày đạt đỉnh**: kỷ lục lập trước khi website theo dõi được tra một lần trên Spotify Charts (lưu trong `VN_PEAK_DATES`, `tracker/seeds.py`; VD *Đừng Làm Trái Tim Anh Đau* đạt 689.902 ngày 10/06/2024); kỷ lục mới (VD SUPERCAR) được ghi đúng ngày từ bảng 30 ngày gần nhất của kworb.

**Social**:
- **ER** (engagement rate) mỗi bài = tổng tương tác ÷ số follower hiện tại; ER của nền tảng = trung bình 5 bài gần nhất (theo thời gian đăng, bài ghim cũ hơn không tính). Tương tác: Facebook = cảm xúc + bình luận + chia sẻ; Instagram = lượt thích + bình luận; TikTok = lượt thích + bình luận + chia sẻ; X = lượt thích + đăng lại + trả lời + trích dẫn; Threads = lượt thích + trả lời + đăng lại + trích dẫn + chia sẻ (Threads chỉ hiện ~4 bài gần nhất cho người chưa đăng nhập, nên ER Threads tính trên số bài đó).
- Xếp loại ER 5 mức, ngưỡng riêng từng nền tảng (dành cho tài khoản lớn; `ER_SCALE` trong `web/js/app.js`): Facebook *Excellent* từ 1%, Instagram từ 3,5%, TikTok từ 6%, X từ 0,6%, Threads từ 5%.
- **Tránh bị chặn**: nguồn nào báo "quá nhiều yêu cầu" (HTTP 429) thì app không cố nữa mà nghỉ 1 giờ, rồi 2, 4… tối đa 24 giờ (Facebook, X, Threads, TikTok); số cũ giữ nguyên kèm giờ đọc. Tab TikTok đọc từ máy cập nhật của GitHub, mỗi lượt cách nhau 2 giây.
- **Video TikTok chỉ mở ở Việt Nam**: máy của GitHub ở nước ngoài không đọc được. Chạy `python3 scripts/tiktok-vn.py --install` trên một máy Mac ở Việt Nam (cần `gh` đã đăng nhập GitHub): máy đọc 2 lần/ngày (9:00, 21:00), mỗi lần 1 lượt, luân phiên phần mới nhất và phần cũ của kênh, rồi lưu số vào biến `TT_VN` của repo; bị từ chối thì nghỉ 1 ngày, rồi 2, 4… Tắt bằng `--uninstall`. Không bật thì các video này hiện "N/A".
- **≈**: số đã được nền tảng làm tròn (Facebook bài cũ hơn, TikTok từng video).

Website chỉ gửi rất ít yêu cầu và giãn cách đều.

## Cấu trúc

```
config/tracking.json   cấu hình của chủ web
tracker/               backend (Python thuần)
  spotify.py           đọc dữ liệu Spotify
  youtube.py           đọc dữ liệu YouTube, nhận diện MV
  kworb.py             kworb.net: Peak 24h stream, thịnh hành & BXH của bài mới
  social.py            Facebook, Instagram, TikTok, X, Threads; BXH Apple Music
  tiktok.py            tab TikTok: video của kênh, hashtag, sound, video nhắc tới Sơn Tùng
  words.py             từ khoá được nhắc nhiều trong bình luận TikTok
  stance.py            video TikTok khen, chê hay chỉ đưa tin về Sơn Tùng
  posts.py             lịch sử tương tác từng bài đăng (tab Social)
  tags.py              tag chủ web tự đổi trên bản riêng
  catalog.py           gộp bài trùng, tính tổng stream
  engine.py            vòng cập nhật, mốc, thông báo
  publish.py           cập nhật 1 lần + dựng website tĩnh (bản public)
  config.py            áp dụng config/tracking.json
  vault.py             mã hoá bản riêng và dữ liệu trên nhánh data
  ed25519.py           chữ ký số cho các số trực tiếp lúc công chiếu
  analytics.py, viberate.py, mmv.py, app.py, web.py, db.py, notifier.py
web/                   giao diện (HTML/CSS/JS + Chart.js), font trong web/fonts
.github/workflows/     tự cập nhật & đăng website
tests/                 test tự động
```

## Font

- *1FTV VIP Besides* — bản Việt hoá của **Besides** © Fikryal Studio (freeware, phi thương mại).
- *SCCTLM Nha Trang Duo Display* — tác giả chia sẻ miễn phí trên [Behance](https://www.behance.net/gallery/256336041/Nha-Trang-Duo-Display).
- *Be Vietnam Pro* — SIL Open Font License.

Chi tiết: [`web/fonts/FONTS.md`](web/fonts/FONTS.md). Website phi thương mại, không kiếm tiền.

## Ghi chú

Dữ liệu được lấy từ các trang công khai. Website **không** liên kết với Spotify, Viberate, MusicMetricsVault hay M-TP Entertainment.

---

© 2026 SƠN TÙNG M-TP's DATA TRACKING. All rights reserved. · by **@rilee_lhyqt** (Lê Hân)
