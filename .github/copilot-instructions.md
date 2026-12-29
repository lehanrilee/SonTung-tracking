# Copilot instructions — SƠN TÙNG M-TP's DATA TRACKING

Public repo `lehanrilee/SonTung-tracking`. Website https://lehanrilee.github.io/SonTung-tracking/ (public) and `…/rieng.html` (the owner's private view). It tracks Sơn Tùng M-TP's Spotify total streams, per-song streams, monthly listeners and followers against Vpop rivals, plus YouTube, social networks and new-song launches. The owner writes in Vietnamese and wants short answers: "-" bullets, exact numbers, where they come from. All site text is Vietnamese. `README.md` (Vietnamese) is the full manual (features, sources, counting rules): update it, and this file, when behaviour changes.

## Mandatory rules
1. **Never rename the repository or change the site URL** `https://lehanrilee.github.io/SonTung-tracking/`:
   - GitHub Pages stays: branch `gh-pages`, folder `/`, legacy build, no custom domain/`CNAME`; `scripts/push-site.sh` keeps pushing `site/` to the root of `gh-pages`.
   - Site URLs stay relative (`css/…`, `js/…`, `data/…`, `assets/…`): no leading `/`, no `<base>`, no hard-coded `github.io` paths.
   - Saved links keep working: `index.html`, `rieng.html` (+ `#k=<key>` unlock), hash routes (`#/new-songs`…), `id`/`start_url` in the manifests.
   - `.github/workflows/update.yml` keeps its file name, cron, `concurrency: tracker`, `gh workflow run update.yml --ref main` self-dispatch and the `data`/`gh-pages` branches, unless the owner asks.
2. **Bug fix or website update requested → make the smallest change that does it, run the checks below, then commit and push to the current branch (`main`) without asking.** No PR, no new branch. `git pull --rebase origin main` first (other sessions push too). Commit message: one English line saying what changed.
3. Public repo: never commit, print or log secrets, cookies, the private key/link (`rieng.html#k=…`) or a decrypted database (`data/`, `*.db`, `site/` are git-ignored).
4. The public site is neutral: rival labels, gaps, danger zones and rival alerts only go to the encrypted private view and the owner's private notifications (`PRIVATE_SETTINGS`, `PRIVATE_FIELDS`, `PUBLIC_ALERT_KINDS` in `tracker/publish.py`; `NEUTRAL` in `web/js/app.js`). It is read-only: no inputs or edit buttons; what is tracked changes only through `config/tracking.json`.
5. No dependencies: Python standard library only, compatible with Python 3.9 (the owner's Mac has 3.9.6); vanilla JS/CSS, no build step, no npm; Chart.js is vendored (`web/vendor/chart.umd.min.js`). Never install software on the owner's Mac without asking (it has no Node).
6. Be gentle with every source (Spotify, YouTube, kworb.net, Facebook, Instagram, TikTok, X, Threads, Viberate, MusicMetricsVault): keep the current cadences and request counts, back off on errors — the owner fears IP/account blocks. Never bypass captchas. Livecounts.io is only embedded (its terms forbid collecting its numbers).
7. Credit only the sources in README's sources table; never name any other tool or service as a data source (the owner's private paid tools must never appear).
8. Keep the counting guards (see Pitfalls). Change branch `data` only with the repair procedure below.

## Website rules
- Numbers exact to the unit with Vietnamese separators via `fmt()` (968.201.912) — never "968M"/"1,2 tr". Numbers a platform itself rounds are marked "≈".
- Every number says when it was read: `fmtDT()` → `HH:MM DD/MM/YYYY`, Vietnam time (Asia/Ho_Chi_Minh).
- A number not available yet shows "N/A" (not "—" or empty), with a short note underneath in small grey text.
- Every table or group of numbers ends with a small grey "Nguồn: …" line (`nsSrc()` / `src()` in `web/js/app.js`).
- Explanations ("Cách tính", notes) are "-" bullet points, one idea each (`noteBox()` / `methodNote()`; `[text, [sub-points]]` nests).
- Vietnamese with full diacritics ("Sơn Tùng M-TP"). Black–red theme with a Dark/Light toggle; check phone width (~390 px).
- Fonts: large titles `"ST Heading"` = 1FTV VIP Besides (`web/fonts/besides-1ftv.woff`), smaller titles `"ST Sub"` = SCCTLM Nha Trang Duo Display (`nha-trang-duo-display.woff`), text Be Vietnam Pro (Google Fonts). Licences: `web/fonts/FONTS.md` (non-commercial site).

## Architecture (no framework)
A Python stdlib backend runs one update on GitHub Actions and exports a static single-page site.

| Path | Role |
|---|---|
| `config/tracking.json` | Owner config: `settings` (milestone steps, `target` 1B, `danger_gap`, `potential_gap`…), `upcoming` (new song: `title`, `release_at`, `logo`, `youtube`), `youtube`, `social`, `songs` / `rivals` / `pool` (+ hide/unpin), `ml_peaks`, `goatcounter`. Applied every run by `tracker/config.py` (idempotent). |
| `tracker/publish.py` | CI entry point: premiere/release/kworb watch loops, `engine.run_cycle()`, then `export_site()` → `site/` (`index.html`, generated `rieng.html`, `config.js` with `"mode": "static"`, `data/*.json`, encrypted `data/private.json`, `.nojekyll`, `?v=<hash>` on CSS/JS). `LiveSite` publishes mid-run; `LiveFeed` sends signed live counts. |
| `tracker/engine.py` | Update logic: Spotify scans + guards, milestones/alerts, rivals & zones, YouTube, social, kworb, Viberate, MusicMetricsVault, new-song campaign (`_check_new_song`, `watch_release`, `watch_premiere`, `watch_kworb`). |
| `tracker/spotify.py`, `catalog.py` | Unofficial Spotify web-player GraphQL ("pathfinder", anonymous token, persisted-query hashes); de-duplication into unique recordings and totals. |
| `tracker/youtube.py`, `kworb.py`, `social.py`, `viberate.py`, `mmv.py` | YouTube (innertube; German pages give exact comment counts; Data API key) · kworb.net (Spotify VN chart & Peak 24h, YouTube trending/most viewed, Apple Music) · Facebook, Instagram, TikTok, X, Threads · Viberate Top 10 VN · monthly-listener history. |
| `tracker/tiktok.py` | TikTok tab, all numbers read from TikTok, never typed in or copied from screenshots: the channel's videos (public creator feed; covers kept in the DB table `pictures`, exported to `data/tt/`), hashtags and sounds (official embeds), recent posts about him. Runs only on GitHub Actions (Vietnam-only videos: `scripts/tiktok-vn.py`). |
| `tracker/trending.py` | Whether a hashtag about him (name, song title, event in config `tiktok.listen`) is in TikTok's top 3 trending hashtags in Vietnam, 7 and 30 days, and since when (setting `tt_trending`). TikTok shows only 3 rows without a login: do not log in or work around it. |
| `tracker/stance.py`, `tags.py` | Tag of each TikTok post about Sơn Tùng: positive / neutral / negative / unknown towards him, from caption and hashtags with word lists (free, no AI service). The owner asked for the tags on **both** pages, editable on the private page only: the change is sealed with PRIVATE_KEY and sent as a prefilled GitHub issue that counts only when the repository owner or a collaborator opened it (ntfy.sh refuses posts from web pages since 17/12/2026); the page first asks for a password (secret `TAG_PASSWORD`, never write it in the repo; only a salted hash goes into `private.json`); the next update reads it (`tt_tags`) and closes the issue, and it always wins over the automatic tag. The words behind a tag are only in `private.json`; new negative posts go out as private `tt_negative` alerts. |
| `tracker/weekly.py` | The weekly bulletin, **private view only** (tab `ban-tin`): the first update after Monday 08:00 Vietnam time (it waits for Spotify's daily count until 11:00) stores a frozen report with its ready-to-send text in setting `weekly_reports` and sends one private `weekly` alert. No requests of its own. Holes in the history give estimates marked `est` (≈) with a note. Posts about him are put aside in `weekly_clips` on every update, as the TikTok tab drops them after 4 days. |
| `tracker/app.py`, `db.py`, `analytics.py`, `seeds.py` | JSON views (static export and local API) · SQLite (timestamped `series` points, artists, tracks, alerts, settings) · zones, milestones, ETAs · defaults (`MAIN_ARTIST`, `DEFAULT_SETTINGS`, pool, `VN_PEAK_DATES`). |
| `tracker/notifier.py`, `vault.py`, `ed25519.py`, `web.py` | Private alerts (ntfy, email, Discord, Telegram) · encryption of the DB and private view (`python3 -m tracker.vault encrypt` / `decrypt SRC DST`) · live-count signatures · local HTTP/SSE server. |
| `web/index.html`, `web/js/app.js`, `web/css/app.css` | The whole SPA. Hash routes: `""` overview, `so-sanh`, `bai-hat`, `youtube`, `new-songs`, `social`, `ban-tin` (weekly bulletin, private), `doi-thu` (rivals), `top-vpop`, `ky-luc` (records), `viberate`, `thong-bao` (alerts), `cai-dat` (settings). Static mode reads `data/*.json`. `web/config.js` is the local-server placeholder; the deployed one is generated. `web/assets/`: photos, logos, icons. |
| `scripts/` | `push-site.sh` (deploy to `gh-pages`), `ig-login.py` (renew the Instagram login), `make_woff.py` (fonts), `install-autostart.sh` (local app at Mac login). |
| `server.py`, `start.command` | Local full app with editing at http://127.0.0.1:8686 — it starts real background tracking from the owner's IP. |
| `tests/` | 80 offline unit tests (network mocked). |

## Commands (repo root)
- Tests: `python3 -m unittest discover -s tests -q` (~1 s).
- JS syntax on macOS (no Node): `"$(ls /System/Library/Frameworks/JavaScriptCore.framework/Versions/*/Helpers/jsc | head -1)" -e 'new Function(read("web/js/app.js"))'`; elsewhere `node --check web/js/app.js`.
- Offline preview: `python3 -m tracker.publish --no-update --data /tmp/st-data --out /tmp/st-site --config config/tracking.json && python3 -m http.server 8765 -d /tmp/st-site` → http://127.0.0.1:8765/#/new-songs (empty data shows N/A; a decrypted live DB in `--data` shows real numbers).
- No other build exists. CI runs `python3 -m tracker.publish --data data --out site --config config/tracking.json` (`--full` / `--test-notify` on manual runs). Never run it without `--no-update`, or `server.py`, just to test: they call Spotify/YouTube/social sites for real.

## Deploy (GitHub Actions → GitHub Pages)
- Branches: `main` = code, the only branch to commit to · `data` = `tracker.db.enc`, one commit force-pushed every run · `gh-pages` = built site, one commit force-pushed by `push-site.sh` (never edit by hand).
- Pages builds from `gh-pages` `/`, HTTPS, no custom domain; each `pages-build-deployment` takes ~30–45 s, soft limit ~10 builds/hour — don't add publishes.
- `.github/workflows/update.yml` "Cập nhật dữ liệu & website" (TZ Asia/Ho_Chi_Minh, 60 min timeout):
  - Triggers: cron `7,22,37,52 * * * *`; push to `main` touching `config/**`, `tracker/**`, `web/**` or the workflow; manual dispatch (`full`, `test_notify`).
  - `concurrency: tracker`, no cancelling: one run at a time, at most one pending (a newer pending run replaces it).
  - Steps: decrypt `data` → publish → encrypt + force-push `data` → `push-site.sh` → re-enable the schedule → "Hẹn lần cập nhật kế tiếp (~15 phút)": sleep until 15 min after the start (earlier for `PREMIERE_RUN_AT`, no wait with `WATCH_RELEASE=1`), then `gh workflow run update.yml --ref main` (GitHub's cron alone is irregular).
- After pushing code, the push run waits behind the running one. To go live sooner, cancel the running run **only** while its current step is "Hẹn lần cập nhật kế tiếp" (its data is saved) — never during "Cập nhật số liệu…" or "Lưu dữ liệu…". Verify: `curl -s "https://lehanrilee.github.io/SonTung-tracking/js/app.js?t=$(date +%s)" | grep -c '<new code>'`. Pushes outside the trigger paths start no run; the next run picks them up.
- Secrets (names only): set — `PRIVATE_KEY` (required: decrypts `data`, encrypts the private view), `YOUTUBE_API_KEY`, `IG_SESSION`, `X_SESSION`, `LIVE_SIGN_KEY`, `NTFY_TOPIC`; supported, not set — `TELEGRAM_TOKEN`/`TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK`, `SMTP_USER`/`SMTP_PASSWORD`/`NOTIFY_EMAIL`.

## Data
- Live data exists only as `tracker.db.enc` on branch `data` (a local `data/tracker.db` is old local data). Every metric change is a timestamped point in `series`.
- Repair (the owner gives the key; never print it): wait until the running run has passed "Lưu dữ liệu" → `gh workflow disable update.yml` → `git fetch origin data && git show FETCH_HEAD:tracker.db.enc > /tmp/x.enc` → `PRIVATE_KEY=… python3 -m tracker.vault decrypt /tmp/x.enc /tmp/x.db` → fix with `sqlite3` → `encrypt` back → `git commit-tree` a single-file `tracker.db.enc` commit and `git push --force-with-lease=data:<fetched sha> origin <commit>:refs/heads/data` → `gh workflow enable update.yml && gh workflow run update.yml --ref main` → delete the decrypted copies.

## Domain facts
- Both YouTube pages open Lượt xem theo ngày from Tổng lượt xem (không tính Shorts). Use `channel.daily_views` from the existing `yc:<channel>` views series. Take the last recorded total per Vietnam date, keep gaps as N/A and compare only consecutive complete days. Preserve the separate rolling 24-hour gain on the card.
- Only the unlocked private page offers daily stream history for the top 10 rivals. Use the ranked rivals in `VAULT.data.state` and existing artist total series. Keep these controls out of the public view, even on devices with a saved key.
- On both dashboards, click Tổng stream Spotify → Stream theo ngày (7/30/all, optional end date). The date filter is local and read-only. In `web/js/app.js`, `streamDays` uses the existing artist series on the dashboard's basis. Group actual changes by Vietnam date, ignore the flat last-check point, compare consecutive daily totals and gains, flag the partial first day and leave missing values N/A. Keep the card's latest single update and the song averages separate.
- Main artist Sơn Tùng M-TP: Spotify `5dfZ5uSmzR7VQK0udbAVpf`, YouTube `UClyA28-01x4z60eWQ2kiNbA`. Goal: 1.000.000.000 total Spotify streams (the overview shows current/1B, %, ETA).
- Total streams = every track crediting the artist (own releases and features; not "Various Artists"), each recording counted once; it matched app.artist.tools to the unit (965.338.200 on 28/11/2026). Spotify updates playcounts about once a day (usually 02:00–06:00 Vietnam time); a new track shows 0 until then → the site shows N/A.
- Alerts: every +10.000.000 total streams, per-song milestones, the 1B target, new songs; YouTube: MV +10M views, +1M subscribers, channel +100M views, new MVs; new-song campaign: YouTube 1M, 5M, 10M, 15M… views, Spotify every +1M.
- Rivals (private only): the Top 10 Vpop by streams + anyone within the potential gap. Zones by gap: ≤ 30.000.000 "NGUY HIỂM", ≤ 100.000.000 "TIỀM NĂNG NGUY HIỂM", > 100.000.000 "CHƯA CÓ VẤN ĐỀ", plus "overtaken"; an alert only when a rival moves to a worse zone.
- New Songs tab follows `upcoming` until 15 days after the release, then unpins it automatically. Before: countdown, cyclo animation, N/A boxes. After: YouTube views every minute for 6 h (runs chained back to back), premiere viewers every 5 s with signed live counts via ntfy.sh (`LIVE_SIGN_KEY`), kworb trending/most-viewed every 5 min for the first 24 h (If-Modified-Since), Spotify 7-day stats, Apple Music charts in 18 countries.
- Current campaign: SUPERCAR, released 20:00 03/12/2026 (+07), YouTube `KIvToUOc2Tc`, Spotify track `09tAAWWRoH4Q4fJZdwAFNr`; the tab ends 20:00 18/12/2026. Premiere peak shown as 148.919 (from a YouTube screenshot; the app itself read 146.973 — `peak_note`).
- Social: Facebook public page + Page Plugin; Instagram logged in with a spare account (`IG_SESSION`) — when it expires run `python3 scripts/ig-login.py` on the owner's Mac (Chrome + `gh`); X via FxTwitter + `X_SESSION` (renewed by hand); TikTok (`tiktok.py`): newest videos every 30 min (1 request), whole channel every 3 h (~11), posts about him hourly (channels in config `tiktok.accounts` + authors met under hashtags/sounds, each every 3–72 h; TikTok search needs a captcha: not used), hashtags/sounds every 6 h, 2 s between requests, at most ~35 requests/h on average; a refusing part rests 1 h, then doubles up to 24 h — don't speed this up; a few videos only open in Vietnam: read twice a day by `scripts/tiktok-vn.py` on the owner's Mac (~2 requests; repository variable `TT_VN`), otherwise N/A; Threads public. ER graded in 5 levels (`ER_SCALE` in app.js).

## Pitfalls (all happened before)
- While Spotify updates (daily, and after Wrapped), copies of one recording can show different counts. Keep `catalog.py`'s merges (same title + length within 1.5 s + counts within 3%; same base title + identical count ≥ 10.000) and the engine guards (total +2% and +5M, or −1% → "suspect", recounted before anything is recorded or alerted). On 03/12/2026 a double count caused +100M jumps and false alerts.
- Spotify lists different releases per country (CI runs abroad): the catalogue remembers every release ever seen. Persisted-query hashes sometimes change (`refresh_hashes`).
- YouTube premieres report `timeoutMs` 30 s even while live — read every 5 s anyway. The official YouTube Charts daily chart needs reCAPTCHA: link to it only.
- kworb prints "EDT" all year: read its times as America/New_York.
- Disabling the workflow breaks the self-dispatch chain until it is re-enabled and dispatched.
