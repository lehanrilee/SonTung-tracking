/* SƠN TÙNG M-TP's DATA TRACKING — front-end (vanilla JS + Chart.js) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const NF = new Intl.NumberFormat("vi-VN");
const WD = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];
const pad = (n) => String(n).padStart(2, "0");
const isNum = (n) => typeof n === "number" && isFinite(n);
const fmt = (n) => (isNum(n) ? NF.format(Math.round(n)) : "—");
const signed = (n) => (isNum(n) ? (n > 0 ? "+" : n < 0 ? "−" : "±") + NF.format(Math.abs(Math.round(n))) : "—");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nowSec = () => Math.floor(Date.now() / 1000);
// Chromium browsers draw the live subscriber embed's digits narrower; app.css crops it differently for them.
if (navigator.userAgentData) document.documentElement.classList.add("blink");

function fmtDate(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
}
function fmtDT(ts, sec = false) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}${sec ? ":" + pad(d.getSeconds()) : ""} ${fmtDate(ts)}`;
}
function fmtFull(ts) {
  if (!ts) return "—";
  return `${WD[new Date(ts * 1000).getDay()]}, ${fmtDT(ts, true)}`;
}
function ago(ts) {
  if (!ts) return "chưa có";
  const s = Math.max(0, nowSec() - ts);
  if (s < 60) return "vừa xong";
  if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
  if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
  return `${Math.floor(s / 86400)} ngày trước`;
}
function pct(x, digits = 2) {
  if (!isNum(x)) return "—";
  if (x >= 1) return `${NF.format(Math.round(x * 100))}%`; // target reached: "100%", not "100,00%"
  let s = (x * 100).toFixed(digits);
  if (x < 1 && Number(s) >= 100) s = (100 - 10 ** -digits).toFixed(digits); // never "100%" before the target is reached
  return s.replace(".", ",") + "%";
}
function isoDate(d) {
  if (!d) return "—";
  const [y, m, day] = String(d).split("-");
  return day ? `${day}/${m}/${y}` : m ? `${m}/${y}` : y;
}
const ZONE = {
  overtaken: { label: "ĐÃ VƯỢT MẶT", short: "Đã vượt" },
  danger: { label: "NGUY HIỂM", short: "Nguy hiểm" },
  potential: { label: "TIỀM NĂNG NGUY HIỂM", short: "Tiềm năng" },
  safe: { label: "CHƯA CÓ VẤN ĐỀ", short: "An toàn" },
};

/* ------------------------------------------------------------------ api */
const CFG = window.ST_CONFIG || {};
// Website mode (GitHub Pages): read-only, numbers come from JSON snapshots.
const STATIC = CFG.mode === "static";
// The owner's private view lives at rieng.html (a separate link). A device learns the key once from
// the private link (rieng.html#k=<key>); index.html always stays the neutral public view.
const PRIVATE_PAGE = document.documentElement.dataset.view === "private";
// Messenger, Zalo, Facebook… open links in their own browser: keep the private link intact there,
// so "Mở bằng Chrome" still carries the key.
const IN_APP_BROWSER = /; wv\)|FBAN|FBAV|FB_IAB|Instagram|Zalo|Line\/|BytedanceWebview|musical_ly|MicroMessenger/i.test(navigator.userAgent);
// Installed app (home screen): it may not share storage with the browser, so it can be unlocked by hand once.
const STANDALONE = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const KEY_HASH = /^#(?:k|rieng)=([A-Za-z0-9_-]{43})$/;
const VAULT = { key: null, data: null };
// Private link: rieng.html#k=<key> (older links: #rieng=<key>); #khoa forgets the key on this device.
// Returns true when the page navigates away.
function applyKeyHash(running) {
  if (location.hash === "#khoa") {
    localStorage.removeItem("st_vault_key");
    history.replaceState(null, "", location.pathname + location.search + "#/");
    if (PRIVATE_PAGE) location.replace("./");
    else if (running) location.reload();
    return PRIVATE_PAGE || running;
  }
  const m = location.hash.match(KEY_HASH);
  if (!m) return false;
  const known = localStorage.getItem("st_vault_key") === m[1];
  localStorage.setItem("st_vault_key", m[1]);
  if (!PRIVATE_PAGE) {
    location.replace("rieng.html" + (IN_APP_BROWSER ? "#k=" + m[1] : "#/"));
    return true;
  }
  if (!IN_APP_BROWSER) history.replaceState(null, "", location.pathname + location.search + "#/");
  if (running && !known) {
    location.reload();
    return true;
  }
  return false;
}
let LEAVING = false;
if (STATIC) {
  LEAVING = applyKeyHash(false);
  if (PRIVATE_PAGE && !LEAVING) {
    VAULT.key = localStorage.getItem("st_vault_key");
    if (!VAULT.key && !STANDALONE) {
      LEAVING = true; // strangers who open rieng.html just see the public site
      location.replace("./");
    }
  }
}
// The public view stays neutral: no rival labels, zones, gaps or rival alerts.
const NEUTRAL = STATIC && !VAULT.key;
// The installed private app without a key yet shows a one-time unlock screen.
const LOCKED = STATIC && PRIVATE_PAGE && !VAULT.key && !LEAVING;
let dataVersion = "";

async function api(path, opts = {}) {
  if (STATIC) return staticApi(path, opts);
  const res = await fetch(path, {
    method: opts.method || "GET",
    headers: opts.body ? { "Content-Type": "application/json" } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Lỗi HTTP ${res.status}`);
  return data;
}

const STATIC_FILES = [
  [/^\/api\/state$/, () => "data/state.json"],
  [/^\/api\/songs$/, () => "data/songs.json"],
  [/^\/api\/songs\/([A-Za-z0-9]{22})$/, (m) => `data/songs/${m[1]}.json`],
  [/^\/api\/youtube$/, () => "data/youtube.json"],
  [/^\/api\/youtube\/([A-Za-z0-9_-]{11})$/, (m) => `data/youtube/${m[1]}.json`],
  [/^\/api\/newsong$/, () => "data/newsong.json"],
  [/^\/api\/anniversaries$/, () => "data/anniversaries.json"],
  [/^\/api\/tiktok$/, () => "data/tiktok.json"],
  [/^\/api\/social$/, () => "data/social.json"],
  [/^\/api\/posts\/([a-z]+)$/, (m) => `data/posts/${m[1]}.json`],
  [/^\/api\/artists\/([A-Za-z0-9]{22})$/, (m) => `data/artists/${m[1]}.json`],
  [/^\/api\/leaderboard$/, () => "data/leaderboard.json"],
  [/^\/api\/records$/, () => "data/records.json"],
  [/^\/api\/viberate$/, () => "data/viberate.json"],
  [/^\/api\/alerts$/, () => "data/alerts.json"],
  [/^\/api\/events$/, () => "data/events.json"],
];
async function getJSON(url) {
  const res = await fetch(`${url}?v=${encodeURIComponent(dataVersion)}`);
  if (!res.ok) throw new Error(res.status === 404 ? "Chưa có dữ liệu cho mục này" : `Lỗi HTTP ${res.status}`);
  return res.json();
}
async function staticApi(path, opts) {
  if (opts.method && opts.method !== "GET") throw new Error("Web chỉ để xem");
  const [p, qs] = path.split("?");
  if (p === "/api/series") return staticSeries(new URLSearchParams(qs || ""));
  const v = VAULT.data;
  if (v) {
    const copy = (o) => JSON.parse(JSON.stringify(o));
    if (p === "/api/state") return copy(v.state);
    if (p === "/api/leaderboard") return copy(v.leaderboard);
    if (p === "/api/alerts") return copy(v.alerts);
    if (p === "/api/weekly") return copy(v.weekly || { reports: [] });
    if (p === "/api/wrapped") return copy(v.wrapped || { reports: [] });
    if (p === "/api/events") return copy(v.events || { events: [] });
  }
  for (const [re, file] of STATIC_FILES) {
    const m = p.match(re);
    if (!m) continue;
    const data = await getJSON(file(m));
    if (v?.stances && p === "/api/tiktok") for (const x of data.videos) if (x.stance) x.stance.why = v.stances[x.id];
    if (v && data.artist && v.artists[data.artist.id]) Object.assign(data.artist, v.artists[data.artist.id]);
    return data;
  }
  throw new Error("Không có dữ liệu");
}
/* private data: see tracker/vault.py for the format */
const b64bytes = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
async function hmacBytes(keyBytes, msg) {
  const k = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, msg));
}
async function unsealVault(box, key) {
  const raw = b64bytes(key.replace(/-/g, "+").replace(/_/g, "/") + "=");
  const te = new TextEncoder();
  const encKey = await hmacBytes(raw, te.encode("enc"));
  const macKey = await crypto.subtle.importKey("raw", await hmacBytes(raw, te.encode("mac")), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  const nonce = b64bytes(box.nonce), data = b64bytes(box.data);
  const signed = new Uint8Array(nonce.length + data.length);
  signed.set(nonce);
  signed.set(data, nonce.length);
  if (!(await crypto.subtle.verify("HMAC", macKey, b64bytes(box.tag), signed))) throw new Error("bad key");
  const pk = await crypto.subtle.importKey("raw", encKey, "PBKDF2", false, ["deriveBits"]);
  const CHUNK = 16384;
  const out = new Uint8Array(data.length);
  for (let i = 0, c = 0; i < data.length; i += CHUNK, c++) {
    const salt = new Uint8Array(nonce.length + 4);
    salt.set(nonce);
    new DataView(salt.buffer).setUint32(nonce.length, c);
    const stream = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: 1, hash: "SHA-256" }, pk, CHUNK * 8));
    for (let j = 0; j < CHUNK && i + j < data.length; j++) out[i + j] = data[i + j] ^ stream[j];
  }
  return JSON.parse(new TextDecoder().decode(out));
}
async function sealVault(obj, key) {
  const raw = b64bytes(key.replace(/-/g, "+").replace(/_/g, "/") + "="), te = new TextEncoder();
  const plain = te.encode(JSON.stringify(obj)); // one chunk: short messages only
  const salt = new Uint8Array(20); // nonce + chunk number 0
  const nonce = crypto.getRandomValues(salt.subarray(0, 16));
  const pk = await crypto.subtle.importKey("raw", await hmacBytes(raw, te.encode("enc")), "PBKDF2", false, ["deriveBits"]);
  const stream = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: 1, hash: "SHA-256" }, pk, plain.length * 8));
  const signed = new Uint8Array(16 + plain.length);
  signed.set(nonce);
  plain.forEach((x, i) => { signed[16 + i] = x ^ stream[i]; });
  const b64 = (a) => btoa(String.fromCharCode(...a));
  return { v: 1, nonce: b64(nonce), data: b64(signed.subarray(16)), tag: b64(await hmacBytes(await hmacBytes(raw, te.encode("mac")), signed)) };
}
async function loadVault() {
  if (!VAULT.key) return;
  try {
    VAULT.data = await unsealVault(await getJSON("data/private.json"), VAULT.key);
  } catch (e) {
    if (e.message !== "bad key") return; // not published yet / offline: retry on the next poll
    localStorage.removeItem("st_vault_key"); // wrong or replaced key
    if (PRIVATE_PAGE && STANDALONE) location.reload(); // installed app: ask for the new link
    else location.replace("./");
  }
}
// Same output as the server's /api/series, built from one JSON file per artist/song.
async function staticSeries(params) {
  const metric = params.get("metric") || "total";
  const days = Number(params.get("days") || 0);
  const since = days ? nowSec() - days * 86400 : 0;
  const basis = S.state && S.state.settings.compare_basis === "lead" ? "lead" : "total";
  const ents = (params.get("entities") || "").split(",").filter(Boolean);
  const files = await Promise.all(ents.map((e) => getJSON(`data/series/${e.replace(":", "/")}.json`).catch(() => null)));
  const series = files.filter(Boolean).map((f) => {
    const kind = f.entity.split(":")[0];
    const base = kind === "a" ? ({ total: "total", lead: "lead", ml: "ml", followers: "followers" }[metric] || basis)
      : kind === "y" ? (["views", "likes", "comments"].includes(metric) ? metric : "views") : "plays";
    let data;
    if (metric === "daily") data = ((f.daily || {})[base] || []).slice();
    else {
      data = ((f.points || {})[base] || []).map((p) => [p[0], p[1]]);
      if (data.length && f.last_checked > data[data.length - 1][0]) data.push([f.last_checked, data[data.length - 1][1]]);
    }
    if (since) {
      const before = data.filter((d) => d[0] < since);
      data = (before.length && metric !== "daily" ? [[since, before[before.length - 1][1]]] : []).concat(data.filter((d) => d[0] >= since));
    }
    return { entity: f.entity, name: f.name, color: f.color, main: f.main, points: data };
  });
  return { metric, series };
}
function csvButton(entity, metric, label) {
  return STATIC
    ? `<button class="btn ghost sm" data-csv="${entity}" data-metric="${metric}">${label}</button>`
    : `<a class="btn ghost sm" href="/api/export.csv?entity=${entity}&metric=${metric}">${label}</a>`;
}
async function downloadCsv(entity, metric) {
  const f = await getJSON(`data/series/${entity.replace(":", "/")}.json`);
  const note = { i: "Lần đầu ghi nhận", c: "Spotify cập nhật", b: "Lịch sử MusicMetricsVault" };
  const rows = [["Thời gian", "Giá trị", "Tăng thêm", "Ghi chú"]];
  let prev = null;
  ((f.points || {})[entity[0] === "t" ? "plays" : metric] || []).forEach(([t, v, k]) => {
    rows.push([fmtDT(t, true), v, prev == null ? "" : v - prev, note[k] || ""]);
    prev = v;
  });
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${slugify(f.name)}-${metric}.csv` });
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

/* ---------------------------------------------------------------- state */
const S = {
  state: null,
  page: "dashboard",
  charts: [],
  compare: { off: new Set(), metric: "total", days: 0 },
  songs: { sort: "playcount", q: "", sel: new Set() },
  yt: { sort: "views", q: "", sel: new Set() },
  cal: { days: 90, site: "all" },
  week: "", wrapped: "", event: null,
  zonesOpen: new Set(), clipsOpen: new Set(),
  recap: null, recapSel: new Set(), // New Songs recaps: the box that is open, the songs ticked to compare
  bioOpen: false,
};
const ROUTES = {
  "": "dashboard", "lich-moc": "milestones", "ban-tin": "weekly", "wrapped": "wrapped", "su-kien": "events", "countdown": "events", "so-sanh": "compare", "bai-hat": "songs", "youtube": "youtube", "tiktok": "tiktok", "new-songs": "newsong", "tong-ket": "newsong", "social": "social", "doi-thu": "rivals", "top-vpop": "top",
  "ky-luc": "records", "viberate": "viberate", "thong-bao": "alerts", "cai-dat": "settings",
};

/* --------------------------------------------------------------- charts */
function themeColors() {
  const cs = getComputedStyle(document.documentElement);
  return {
    text: cs.getPropertyValue("--muted").trim() || "#a1a1aa",
    strong: cs.getPropertyValue("--text").trim() || "#fff",
    grid: cs.getPropertyValue("--line").trim() || "rgba(255,255,255,.08)",
    card: cs.getPropertyValue("--card").trim() || "#0f0f11",
  };
}
function destroyCharts() {
  S.charts.forEach((c) => c.destroy());
  S.charts = [];
}
const valueLabels = {
  id: "valueLabels",
  afterDatasetsDraw(chart, _args, opts) {
    const { ctx } = chart;
    const c = themeColors();
    ctx.save();
    ctx.font = "700 12px 'Be Vietnam Pro', sans-serif";
    chart.data.datasets.forEach((ds, i) => {
      chart.getDatasetMeta(i).data.forEach((bar, j) => {
        const v = ds.data[j];
        if (!isNum(v)) return;
        const text = opts && opts.signed ? signed(v) : fmt(v);
        const w = ctx.measureText(text).width;
        ctx.fillStyle = c.strong;
        if (bar.width >= w + 8) {
          ctx.textAlign = "center";
          ctx.textBaseline = "bottom";
          ctx.fillText(text, bar.x, Math.min(bar.y, bar.base) - 6);
        } else {
          // Vertical label that reads top-to-bottom (most significant digits first, at the top); inside the
          // column when the tallest ones leave no room above them.
          const top = Math.min(bar.y, bar.base);
          const inside = top - 6 - w < chart.chartArea.top && Math.abs(bar.base - bar.y) > w + 12;
          ctx.save();
          ctx.translate(bar.x, inside ? top + 6 : top - 6 - w);
          ctx.rotate(Math.PI / 2);
          ctx.textAlign = "left";
          ctx.textBaseline = "middle";
          if (inside) ctx.fillStyle = "#fff";
          ctx.fillText(text, 0, 0);
          ctx.restore();
        }
      });
    });
    ctx.restore();
  },
};
const thresholdLines = {
  id: "thresholdLines",
  afterDatasetsDraw(chart, _args, opts) {
    const lines = (opts && opts.lines) || [];
    const { ctx, chartArea, scales } = chart;
    ctx.save();
    lines.forEach((l) => {
      const y = scales.y.getPixelForValue(l.value);
      if (y < chartArea.top || y > chartArea.bottom) return;
      ctx.strokeStyle = l.color;
      ctx.lineWidth = 2;
      ctx.setLineDash([7, 6]);
      ctx.beginPath();
      ctx.moveTo(chartArea.left, y);
      ctx.lineTo(chartArea.right, y);
      ctx.stroke();
      ctx.setLineDash([]);
      // Label on a solid highlight so it stays readable on top of the columns.
      ctx.font = "800 12.5px 'Be Vietnam Pro', sans-serif";
      const padX = 9, h = 24;
      const w = ctx.measureText(l.label).width + padX * 2;
      const x = chartArea.right - w - 4;
      const top = y - h / 2;
      ctx.fillStyle = l.bg || l.color;
      ctx.shadowColor = "rgba(0,0,0,.35)";
      ctx.shadowBlur = 6;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, top, w, h, 6); else ctx.rect(x, top, w, h);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.fillStyle = l.fg || "#fff";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(l.label, x + padX, y + 0.5);
    });
    ctx.restore();
  },
};
// A chart frame before there is any data: axes and grid as usual, "N/A" in the middle.
const emptyNote = {
  id: "emptyNote",
  afterDraw(chart, _args, opts) {
    if (!opts || !opts.show) return;
    const { ctx, chartArea: a } = chart;
    const x = (a.left + a.right) / 2, y = (a.top + a.bottom) / 2;
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = themeColors().text;
    ctx.font = "800 16px 'Be Vietnam Pro', sans-serif";
    ctx.fillText("N/A", x, y - 10);
    ctx.font = "400 12px 'Be Vietnam Pro', sans-serif";
    ctx.fillText(opts.text || "Chưa có dữ liệu", x, y + 11);
    ctx.restore();
  },
};
function tsTick(v, span) {
  const d = new Date(v);
  return span < 2 * 86400000 ? `${pad(d.getHours())}:${pad(d.getMinutes())} ${pad(d.getDate())}/${pad(d.getMonth() + 1)}` : `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${String(d.getFullYear()).slice(2)}`;
}
// frame: {min, max, step, yMax} (seconds / views) draws the empty axes before the first numbers exist.
// xText: the text of a moment on the x axis when it is not a date.
function lineChart(canvas, series, { stepped = false, frame = null, xText = null } = {}) {
  const c = themeColors();
  const all = series.flatMap((s) => s.points.map((p) => p[0] * 1000));
  const span = all.length ? Math.max(...all) - Math.min(...all) : frame ? (frame.max - frame.min) * 1000 : 0;
  const datasets = series.map((s) => {
    const color = s.color || "#f5f5f5";
    return {
      label: s.name,
      data: s.points.map((p) => ({ x: p[0] * 1000, y: p[1] })),
      borderColor: color,
      backgroundColor: color,
      fill: false,
      borderWidth: s.main ? 3.5 : 2,
      pointRadius: s.points.length > 60 ? 0 : 3.5,
      pointHoverRadius: 7,
      tension: 0.2,
      stepped,
    };
  });
  const chart = new Chart(canvas, {
    type: "line",
    data: { datasets },
    options: {
      responsive: true, maintainAspectRatio: false, parsing: false, normalized: true,
      interaction: { mode: "nearest", axis: "x", intersect: false },
      scales: {
        x: { type: "linear", ...(frame ? { min: frame.min * 1000, max: frame.max * 1000 } : {}),
          ticks: { color: c.text, maxTicksLimit: frame ? 10 : 8, ...(frame ? { stepSize: frame.step * 1000 } : {}), callback: (v) => (xText ? xText(v / 1000) : tsTick(v, span)) },
          grid: { color: c.grid } },
        y: { ...(frame ? { min: 0, suggestedMax: frame.yMax } : {}), ticks: { color: c.text, callback: (v) => fmt(v) }, grid: { color: c.grid } },
      },
      plugins: {
        legend: { labels: { color: c.strong, usePointStyle: true, boxWidth: 8 } },
        tooltip: {
          callbacks: {
            title: (items) => (xText || fmtFull)(Math.round(items[0].parsed.x / 1000)),
            label: (it) => ` ${it.dataset.label}: ${fmt(it.parsed.y)}`,
          },
        },
        emptyNote: { show: !all.length },
      },
    },
    plugins: [emptyNote],
  });
  S.charts.push(chart);
  return chart;
}
function wrapLabel(text, max) {
  const lines = [];
  String(text).split(/\s+/).forEach((w) => {
    const last = lines[lines.length - 1];
    if (last && (last + " " + w).length <= max) lines[lines.length - 1] = last + " " + w;
    else lines.push(w);
  });
  return lines.length > 1 ? lines : lines[0] || "";
}
// emptyMax: height of the empty frame while no column has a number yet; autoSkip: thin out crowded labels.
function barChart(canvas, rows, { wrap = 0, signed: withSign = false, emptyMax = 0, autoSkip = false } = {}) {
  /* Vertical columns: taller = more. Exact value printed on top of each column. */
  const c = themeColors();
  const max = Math.max(0, ...rows.map((r) => r.value || 0));
  const empty = !rows.some((r) => isNum(r.value));
  const num = withSign ? signed : fmt;
  const chart = new Chart(canvas, {
    type: "bar",
    data: {
      labels: rows.map((r) => (wrap ? wrapLabel(r.name, wrap) : r.name)),
      datasets: [{
        data: rows.map((r) => r.value),
        backgroundColor: rows.map((r) => (r.main ? "#e50914" : r.color ? r.color + "d9" : "#8a8a93")),
        borderRadius: 6,
        maxBarThickness: 72,
      }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      layout: { padding: { top: 6 } },
      scales: {
        x: { ticks: { color: c.strong, font: { weight: "600" }, autoSkip, maxRotation: 50 }, grid: { display: false } },
        y: { beginAtZero: true, suggestedMax: max ? max * 1.22 : emptyMax || undefined, ticks: { color: c.text, callback: (v) => fmt(v), maxTicksLimit: 6 }, grid: { color: c.grid } },
      },
      plugins: {
        legend: { display: false },
        valueLabels: { signed: withSign },
        tooltip: { callbacks: { label: (it) => ` ${num(it.parsed.y)}`, afterLabel: (it) => rows[it.dataIndex].note || "" } },
        emptyNote: { show: empty },
      },
    },
    plugins: [valueLabels, emptyNote],
  });
  S.charts.push(chart);
  return chart;
}
const ZONE_COLOR = { overtaken: "#ff2a3d", danger: "#e50914", potential: "#ffb020", safe: "#2bd576" };
function gapChart(canvas, rivals, set) {
  /* How far each rival is behind the main artist: lower column = closer = more dangerous. */
  const c = themeColors();
  const rows = rivals.filter((r) => isNum(r.gap)).sort((a, b) => a.gap - b.gap);
  const max = Math.max(set.potential_gap * 1.1, ...rows.map((r) => Math.abs(r.gap)));
  const chart = new Chart(canvas, {
    type: "bar",
    data: {
      labels: rows.map((r) => r.name),
      datasets: [{ data: rows.map((r) => r.gap), backgroundColor: rows.map((r) => ZONE_COLOR[r.zone] || "#8a8a93"), borderRadius: 6, maxBarThickness: 72 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: c.strong, font: { weight: "600" }, autoSkip: false, maxRotation: 50 }, grid: { display: false } },
        y: { beginAtZero: true, suggestedMax: max * 1.28, ticks: { color: c.text, callback: (v) => fmt(v), maxTicksLimit: 6 }, grid: { color: c.grid } },
      },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (it) => (it.parsed.y < 0 ? ` Đã vượt ${fmt(-it.parsed.y)} stream` : ` Còn cách ${fmt(it.parsed.y)} stream`) } },
        thresholdLines: { lines: [
          { value: set.danger_gap, color: "#ff2a3d", bg: "#e50914", fg: "#ffffff", label: `Ngưỡng NGUY HIỂM · ${fmt(set.danger_gap)}` },
          { value: set.potential_gap, color: "#ffb020", bg: "#fbe7a1", fg: "#6b4226", label: `Ngưỡng TIỀM NĂNG · ${fmt(set.potential_gap)}` },
        ] },
      },
    },
    plugins: [valueLabels, thresholdLines],
  });
  S.charts.push(chart);
  return chart;
}

/* ------------------------------------------------------------ helpers */
function pageHead(word, hl, tagline, photo, caption, rotate = "") {
  // rotate "cutout": a photo with its background removed — no frame, it stands on the top edge of the panel below.
  const cut = rotate === "cutout";
  return `
  <div class="page-head${cut ? " has-cutout" : ""}">
    <div>
      <h1 class="h2" data-fit="60" data-min="18"><span class="line">${esc(word)} <span class="hl">${esc(hl)}</span></span></h1>
      <p class="tagline">${tagline}</p>
    </div>
    <figure class="${cut ? "head-cutout" : `frame ${rotate}`}"><img src="assets/${photo}" alt="${esc(caption)}" loading="lazy"></figure>
  </div>`;
}
function fitHeadings() {
  fitBrand();
  fitNumbers();
  $$("[data-fit]").forEach((el) => {
    const max = Number(el.dataset.fit) || 96;
    const min = Number(el.dataset.min) || 22;
    el.style.fontSize = max + "px";
    const avail = el.clientWidth;
    const widest = Math.max(0, ...$$(".line", el).map((l) => l.offsetWidth));
    if (avail && widest > avail) el.style.fontSize = Math.max(min, Math.floor((max * avail) / widest) - 1) + "px";
  });
}
// Numbers stay on one line inside their box: shrink them (never break) when the box is too narrow.
const FIT_NUMBERS = ".kpi .v, .pod .v, .intro-stats strong, .journey-facts strong, .big-number";
function fitNumbers(root = document) {
  $$(FIT_NUMBERS, root).forEach((el) => {
    if (el.dataset.fs === undefined) el.dataset.fs = el.style.fontSize; // keep sizes set in the markup
    el.style.fontSize = el.dataset.fs;
    const w = el.clientWidth;
    if (!w || el.scrollWidth <= w + 1) return;
    // Pin the size first, then scale from what we measure (stays correct with phone text zoom).
    const base = parseFloat(getComputedStyle(el).fontSize);
    el.style.fontSize = base + "px";
    const sw = el.scrollWidth;
    if (sw > w + 1) el.style.fontSize = Math.max(10, Math.floor((base * w * 10) / sw) / 10) + "px";
  });
}
// Phones: the title is 2 lines, sized to the space left of the buttons so it never wraps further.
function fitBrand() {
  const el = $(".brand-text");
  if (!el) return;
  el.style.fontSize = "";
  if (!matchMedia("(max-width: 640px)").matches) return;
  const bar = $(".topbar");
  const cs = getComputedStyle(bar);
  const avail = bar.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
    - (parseFloat(cs.columnGap) || 0) - $(".top-actions").offsetWidth;
  const max = 20;
  el.style.fontSize = max + "px";
  const widest = Math.max(...$$(".bl", el).map((l) => l.offsetWidth));
  if (widest > avail) el.style.fontSize = Math.max(11, Math.floor((max * avail * 10) / widest) / 10) + "px";
}
function src(links) {
  return `<div class="src">Nguồn: ${links.map(([name, url]) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(name)} ↗</a>`).join(" · ")}</div>`;
}
const spotifyArtist = (id) => `https://open.spotify.com/artist/${id}`;
const spotifyTrack = (id) => `https://open.spotify.com/track/${id}`;
const artistTools = () => "https://app.artist.tools/";
const mmvArtist = (id) => `https://www.musicmetricsvault.com/artists/a/${id}`;
function slugify(name) {
  return String(name || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[đĐ]/g, "d")
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}
const chartmasters = (name) => `https://chartmasters.org/artist/${slugify(name)}/`;
function refLinks(p, inline = false) {
  const links = [["Spotify", spotifyArtist(p.id)], ["Chartmasters", chartmasters(p.name)], ["ML 28 ngày", mmvArtist(p.id)]]
    .map(([t, u]) => `<a class="src-link" href="${esc(u)}" target="_blank" rel="noopener">${t} ↗</a>`);
  return inline ? links.join(" · ") : `<div class="refs">${links.join("")}</div>`;
}
function deltaHtml(n, at) {
  if (!isNum(n)) return `<span class="faint">Chờ lần cập nhật kế tiếp của Spotify</span>`;
  return `<span class="${n >= 0 ? "up" : "down"}">${signed(n)}</span> <span class="faint">· ${fmtDT(at)}</span>`;
}
function avatar(src, alt = "") {
  return src ? `<img class="avatar" src="${esc(src)}" alt="${esc(alt)}" loading="lazy">` : `<span class="avatar"></span>`;
}
function zoneTag(z) {
  return z ? `<span class="tag ${z}">${ZONE[z].label}</span>` : `<span class="tag">—</span>`;
}
function gapText(r) {
  if (!isNum(r.gap)) return "Đang đếm…";
  return r.gap < 0 ? `Hơn Tùng ${fmt(-r.gap)}` : `Cách ${fmt(r.gap)}`;
}
function card(title, body, extra = "") {
  return `<div class="card ${extra}"><h3 class="card-title">${title}</h3>${body}</div>`;
}

/* ============================================================ dashboard */
// Explanations are always "-" bullet points, one idea per point (the owner never wants one long paragraph);
// an item [text, [sub-points]] nests.
function bulletList(items) {
  return `<ul>${items.filter(Boolean).map((i) => (Array.isArray(i) ? `<li>${i[0]}${bulletList(i[1])}</li>` : `<li>${i}</li>`)).join("")}</ul>`;
}
function methodNote(title, items) {
  return `<div class="method">${title ? `<div>${title}</div>` : ""}${bulletList(items)}</div>`;
}
const noteBox = (items) => `<div class="note">${bulletList(items)}</div>`;
function trackingSince(rows) {
  const ts = rows.map((r) => r.first_seen_at).filter(isNum);
  return ts.length ? Math.min(...ts) : null;
}
function bioHtml(bio) {
  const paras = String(bio || "").split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  if (!paras.length) return "";
  const shown = S.bioOpen ? paras : paras.slice(0, 2);
  return `<div class="bio">${shown.map((p) => `<p class="lead">${esc(p)}</p>`).join("")}
    ${paras.length > 2 ? `<button class="btn ghost sm" id="bioToggle">${S.bioOpen ? "Thu gọn" : "Đọc tiếp tiểu sử"}</button>` : ""}</div>`;
}

function pageDashboard() {
  const st = S.state;
  const m = st.main;
  if (!m) return `<section class="page"><div class="empty">Chưa chọn nghệ sĩ chính — vào Đối thủ để chọn.</div></section>`;
  const set = st.settings;
  const counted = isNum(m.value);
  const rivals = st.rivals;
  const bullets = counted ? [
    ["Hạng Top Vpop", st.leader.rank ? `<b>#${st.leader.rank}</b> <span class="faint">theo tổng stream Spotify</span>` : "—"],
    ["Cập nhật", `<b>${fmtDT(m.last_checked_at, true)}</b>`],
    ["Tổng stream Spotify", `<b class="num">${fmt(m.value)}</b> · ${fmt(m.track_count)} bài`],
    ["Người nghe hàng tháng", `<b class="num">${fmt(m.monthly_listeners)}</b>`],
    ["Người theo dõi", `<b class="num">${fmt(m.followers)}</b>`],
    [`Tới mốc ${fmt(m.target)}`, `còn <b class="num">${fmt(m.to_target)}</b> · đã đạt <b>${pct(m.progress)}</b>`],
    ["Tăng mỗi ngày", isNum(m.rate)
      ? `≈ <b class="num">${fmt(m.rate)}</b> stream/ngày<br>Dự kiến chạm ${fmt(m.target)} ~<b>${fmtDate(m.eta_at)}</b>`
      : `<span class="faint">số stream Tùng tăng thêm mỗi ngày — sẽ có sau lần Spotify cập nhật lượt nghe kế tiếp (~1 lần/ngày)</span>`],
  ] : [];
  const summary = counted
    ? `<ul class="bullets">${bullets.map(([k, v]) => `<li><span>${k}</span><div>${v}</div></li>`).join("")}</ul>`
    : `<p class="muted">Đang đếm toàn bộ bài hát của ${esc(m.name)} trên Spotify… (lần đầu mất khoảng 1 phút).</p>`;

  const stepDone = counted ? 1 - m.to_next / m.step : 0;
  return `
  <section class="page">
    <div class="intro">
      <div class="intro-grid">
        <div class="intro-head">
          <div class="eyebrow">M-TP DATA TRACKING</div>
          <h1 class="display" data-fit="112" data-min="18"><span class="line">Our Vpop Goat</span><span class="line"><span class="hl">${esc(m.name)}.</span></span></h1>
        </div>
        <div class="intro-text">
          ${bioHtml(m.bio)}
          <div class="intro-stats">
            <div><small>Tổng stream</small><strong class="num">${fmt(m.value)}</strong></div>
            <div><small>Monthly listeners</small><strong class="num">${fmt(m.monthly_listeners)}</strong></div>
            <div><small>Followers</small><strong class="num">${fmt(m.followers)}</strong></div>
          </div>
        </div>
        <figure class="intro-cutout"><img src="assets/tung-cutout-1.png" alt="${esc(m.name)}" width="517" height="689"></figure>
      </div>
    </div>

    <div class="section">
      <div class="eyebrow">Tóm tắt</div>
      ${summary}
      ${src([["Spotify · " + m.name, spotifyArtist(m.id)], ["Đối chiếu: app.artist.tools", artistTools()]])}
      ${methodNote("Cách tính tổng stream:", [
        "Cộng lượt nghe của <b>mọi bài</b> trên Spotify (album, single, EP của nghệ sĩ + bài góp mặt ở phát hành của người khác).",
        "<b>Không</b> tính album tổng hợp “Various Artists”; bài trùng ở nhiều phát hành chỉ tính 1 lần.",
        "Giống cách tính của app.artist.tools.",
      ])}
      <div class="grid g4" style="margin-top:26px">
        <div class="card card-red kpi"><small>Tổng stream Spotify</small><div class="v num">${fmt(m.value)}</div><div class="d">${deltaHtml(m.last_delta, m.last_delta_at)}</div>
          <button type="button" id="streamHistory" class="history-link" aria-haspopup="dialog">Xem theo ngày <span aria-hidden="true">→</span></button>${shareBtn(totalItem(m))}
        </div>
        <div class="card kpi"><small>Người nghe hàng tháng</small><div class="v num">${fmt(m.monthly_listeners)}</div><div class="d">${deltaHtml(m.ml_delta, m.ml_delta_at)}</div><button type="button" id="mlHistory" class="history-link" aria-haspopup="dialog">Xem theo ngày <span aria-hidden="true">→</span></button>${shareBtn(audienceItem(m, true))}</div>
        <div class="card kpi"><small>Người theo dõi</small><div class="v num">${fmt(m.followers)}</div><div class="d">${isNum(m.followers_delta) ? `<span class="${m.followers_delta >= 0 ? "up" : "down"}">${signed(m.followers_delta)}</span>` : `<span class="faint">—</span>`}</div><button type="button" id="followersHistory" class="history-link" aria-haspopup="dialog">Xem theo ngày <span aria-hidden="true">→</span></button>${shareBtn(audienceItem(m, false))}</div>
        <div class="card kpi"><small>Tăng mỗi ngày</small><div class="v num">${isNum(m.rate) ? fmt(m.rate) : "—"}</div><div class="d faint">${isNum(m.rate) ? "stream/ngày, tính từ các lần Spotify cập nhật" : "Có sau lần Spotify cập nhật lượt nghe kế tiếp"}</div></div>
        <div class="card kpi"><small>Mốc kế tiếp</small><div class="v num">${fmt(m.next_milestone)}</div>
          <div class="bar bar-sm"><div class="bar-fill" style="width:${(stepDone * 100).toFixed(2)}%"></div></div>
          <div class="d">Còn <b class="num">${fmt(m.to_next)}</b> stream${m.next_eta_at ? ` · ~${fmtDate(m.next_eta_at)}` : ""}</div><a class="cal-link" href="#/lich-moc">Xem lịch mốc →</a></div>
        <div class="card kpi"><small>Bài hát đang theo dõi</small><div class="v num">${fmt(m.track_count)}</div><div class="d faint">${fmt(m.release_count)} phát hành trên Spotify</div></div>
        <div class="card kpi"><small>Hạng Top Vpop (tổng stream)</small><div class="v num">${st.leader.rank ? "#" + st.leader.rank : "—"}</div><div class="d faint">Đã đếm ${st.leader.counted}/${st.leader.count} nghệ sĩ</div></div>
        <div class="card kpi"><small>Spotify cập nhật số liệu</small><div class="v" style="font-size:20px">${fmtDT(m.last_change_at || m.last_scan_at)}</div><div class="d faint">Kiểm tra gần nhất: ${fmtDT(m.last_checked_at, true)}</div></div>
      </div>
    </div>

    <div class="section">
      <div class="journey">
        <figure class="frame wide"><img src="assets/photo-rain.jpg" alt="Sơn Tùng M-TP" loading="lazy"></figure>
        <div>
          <h2 class="h2" data-fit="60" data-min="18"><span class="line">Hành trình <span class="hl">1 TỶ.</span></span></h2>
          <div class="big-number num" style="margin-top:22px">${fmt(m.value)}<span class="of">trên mục tiêu ${fmt(m.target)} stream</span></div>
          <div class="bar"><div class="bar-fill" style="width:${((m.progress || 0) * 100).toFixed(3)}%"></div><div class="bar-ticks">${"<span></span>".repeat(10)}</div></div>
          <div class="bar-legend num"><span>0</span><span>${fmt(m.target / 2)}</span><span>${fmt(m.target)}</span></div>
          <div class="journey-facts">
            <div><small>Đã đạt</small><strong class="num">${pct(m.progress)}</strong></div>
            <div><small>Còn lại</small><strong class="num">${fmt(m.to_target)}</strong></div>
            <div><small>Dự kiến chạm mốc</small><strong>${m.eta_at ? fmtDate(m.eta_at) : "Chờ Spotify cập nhật"}</strong>${m.eta_at ? "" : `<span class="jf-note">Tính được ngay sau lần Spotify cập nhật lượt nghe kế tiếp (~1 lần/ngày)</span>`}</div>
          </div>
          ${m.to_target > 0 ? shareBtn(goalOf(totalItem(m), m.target, m.rate), "btn ghost sm share-btn journey-share", "Tạo ảnh để đăng") : ""}
        </div>
      </div>
    </div>

    ${NEUTRAL ? "" : `<div class="section">
      <div class="row" style="align-items:flex-end;margin-bottom:18px">
        <div style="flex:1 1 320px;min-width:0"><h2 class="h2" data-fit="60" data-min="18"><span class="line">Radar <span class="hl">đối thủ.</span></span></h2>
        <p class="tagline">Top ${set.auto_rival_top} Vpop theo số mới nhất · so theo ${set.compare_basis === "lead" ? "bài đứng tên đầu" : "tổng stream (mọi bài có tên)"}<br>≤ ${fmt(set.danger_gap)} là NGUY HIỂM<br>≤ ${fmt(set.potential_gap)} là TIỀM NĂNG</p></div>
        <span class="spacer"></span><a class="btn ghost sm" href="#/doi-thu">${STATIC ? "Xem đối thủ" : "Quản lý đối thủ"} →</a>
      </div>
      <div class="zones">${["overtaken", "danger", "potential", "safe"].map((z) => zoneColumn(z, rivals)).join("")}</div>
      ${rivals.some((r) => !isNum(r.gap)) ? `<p class="faint" style="margin-top:12px;font-size:13px">Đang đếm: ${rivals.filter((r) => !isNum(r.gap)).map((r) => esc(r.name)).join(", ")}</p>` : ""}
      <div class="card" style="margin-top:18px">
        <h3 class="card-title">Còn cách ${esc(m.name)} bao nhiêu stream? <span class="faint">cột càng thấp càng nguy hiểm</span></h3>
        <div class="chart-box tall"><canvas id="gapBar"></canvas></div>
      </div>
      ${src([["Spotify (từng nghệ sĩ)", "https://open.spotify.com/"], ["Đối chiếu: app.artist.tools", artistTools()]])}
    </div>`}

    <div class="section">
      ${card(`${NEUTRAL ? "Top Vpop · Tổng stream Spotify" : "Ai đang dẫn đầu? Tổng stream Spotify"} <span class="faint">${fmtDT(st.now)}</span>`, `<div class="chart-box tall"><canvas id="cmpBar"></canvas></div>`)}
    </div>
    <div class="section">
      ${card(`Monthly listeners hiện tại <span class="faint">số chính xác từ Spotify</span>`, `<div class="chart-box tall"><canvas id="mlBar"></canvas></div>`)}
    </div>

    <div class="section grid g2">
      ${card(`Top bài hát <span class="faint"><a href="#/bai-hat">Xem tất cả →</a></span>`, `<div class="list">${st.top_songs.map((t, i) => `
        <div class="list-item clickable" data-song="${t.id}">
          <span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span>
          <div><div class="t">${esc(t.name)}</div><div class="s">${isoDate(t.release_date)} · ${t.last_delta != null ? `<span class="up">${signed(t.last_delta)}</span> lần cập nhật gần nhất` : "chờ cập nhật"}</div></div>
          <b class="num">${fmt(t.playcount)}</b>
        </div>`).join("") || `<div class="empty">Đang đếm bài hát…</div>`}</div>`)}
      ${card(`Thông báo gần đây <span class="faint"><a href="#/thong-bao">Tất cả →</a></span>`, alertList(st.alerts.recent))}
    </div>
  </section>`;
}

// Private state is already ordered by gap, smallest first. Never use public peers.
function streamRival(id) {
  if (!PRIVATE_PAGE || !VAULT.data) return null;
  return VAULT.data.state.rivals.filter((r) => isNum(r.value)).slice(0, 10).find((r) => r.id === id);
}

function rivalHistoryButton(artist) {
  if (!streamRival(artist.id)) return "";
  return `<button type="button" class="rival-history" data-rival-history="${esc(artist.id)}" aria-haspopup="dialog"
    aria-label="Xem theo ngày · ${esc(artist.name)}">Xem theo ngày <span aria-hidden="true">→</span></button>`;
}

const ZONE_PREVIEW = 3;
function zoneColumn(z, rivals) {
  const list = rivals.filter((r) => r.zone === z);
  const open = S.zonesOpen.has(z);
  const more = list.length - ZONE_PREVIEW;
  return `<div class="zone ${z} ${open ? "open" : ""}" data-zone="${z}"><h4>${z === "danger" ? `<span class="danger-word">${ZONE[z].label}</span>` : ZONE[z].label}<em>${list.length}</em></h4>
    <div class="zone-list">${list.map((r, i) => `<div class="rival clickable ${i >= ZONE_PREVIEW ? "extra" : ""}" data-artist="${r.id}">${avatar(r.image, r.name)}
      <div><div class="rival-top"><b>${esc(r.name)}</b><span class="num">${fmt(r.value)}</span></div>
      <span class="num">${gapText(r)}</span>${r.overtake_at ? ` · <span class="down">có thể vượt ~${fmtDate(r.overtake_at)}</span>` : ""}${rivalHistoryButton(r)}</div></div>`).join("") || `<div class="zone-empty">Không có ai</div>`}</div>
    ${more > 0 ? `<button class="zone-more" data-zone-toggle="${z}">${open ? "Thu gọn ▴" : `Xem thêm ${more} người ▾`}</button>` : ""}
  </div>`;
}

function alertList(alerts) {
  if (!alerts || !alerts.length) return `<div class="empty">Chưa có thông báo nào.</div>`;
  return `<div class="list">${alerts.map((a) => `
    <div class="list-item"><span class="alert-dot ${esc(a.level)}"></span>
      <div><div class="t">${esc(a.title)}</div><div class="s">${esc(a.body || "").replace(/https:\/\/www\.tiktok\.com\/@[\w.]+\/video\/\d+/g, (u) => `<a href="${u}" target="_blank" rel="noopener noreferrer">Mở trên TikTok ↗</a>`)}</div></div>
      <span class="faint" style="font-size:12px;text-align:right">${fmtDT(a.ts, true)}</span></div>`).join("")}</div>`;
}

function afterDashboard() {
  const st = S.state;
  const m = st.main;
  if (!m) return;
  $("#streamHistory").onclick = () => openStreamHistory(m);
  $("#mlHistory").onclick = () => openAudienceHistory(m, "ml", $("#mlHistory"));
  $("#followersHistory").onclick = () => openAudienceHistory(m, "followers", $("#followersHistory"));
  const rows = [{ name: m.name, value: m.value, main: true }].concat(st.rivals.filter((r) => isNum(r.value)).map((r) => ({ name: r.name, value: r.value, color: r.color })));
  rows.sort((a, b) => b.value - a.value);
  if ($("#cmpBar")) barChart($("#cmpBar"), rows.filter((r) => isNum(r.value)));
  const ml = [{ name: m.name, value: m.monthly_listeners, main: true }].concat(st.rivals.filter((r) => isNum(r.monthly_listeners)).map((r) => ({ name: r.name, value: r.monthly_listeners, color: r.color })));
  ml.sort((a, b) => b.value - a.value);
  if ($("#mlBar")) barChart($("#mlBar"), ml.filter((r) => isNum(r.value)));
  if ($("#gapBar")) gapChart($("#gapBar"), st.rivals, st.settings);
  $$("[data-zone-toggle]").forEach((b) => (b.onclick = () => {
    const z = b.dataset.zoneToggle;
    S.zonesOpen.has(z) ? S.zonesOpen.delete(z) : S.zonesOpen.add(z);
    const box = b.closest(".zone");
    box.classList.toggle("open", S.zonesOpen.has(z));
    const n = box.querySelectorAll(".rival.extra").length;
    b.textContent = S.zonesOpen.has(z) ? "Thu gọn ▴" : `Xem thêm ${n} người ▾`;
  }));
  const bt = $("#bioToggle");
  if (bt) bt.onclick = () => { S.bioOpen = !S.bioOpen; render(true); };
}

/* ============================================================== compare */
async function pageCompare() {
  const st = S.state;
  const people = [st.main, ...st.rivals].filter(Boolean);
  const on = (id) => !S.compare.off.has(id);
  const metricName = { total: "Tổng stream", ml: "Monthly listeners", followers: "Followers", daily: "Stream / ngày" };
  return `<section class="page">
    ${pageHead("So sánh", "trực quan.", `So sánh trực quan chỉ số giữa ${esc(st.main.name)} và các nghệ sĩ Vpop khác.`, "photo-night.jpg", "Ngước nhìn những vì sao", "r")}
    <div class="card">
      <div class="row" style="margin-bottom:14px">
        <div class="seg" id="metricSeg">${Object.entries(metricName).map(([k, v]) => `<button data-v="${k}" class="${S.compare.metric === k ? "on" : ""}">${v}</button>`).join("")}</div>
        <div class="seg" id="daysSeg">${[[7, "7 ngày"], [30, "30 ngày"], [90, "90 ngày"], [0, "Tất cả"]].map(([k, v]) => `<button data-v="${k}" class="${S.compare.days === k ? "on" : ""}">${v}</button>`).join("")}</div>
        <span class="spacer"></span><span class="faint" style="font-size:12.5px">Spotify cập nhật lượt nghe ~1 lần/ngày — biểu đồ dày dần theo thời gian</span>
      </div>
      <div class="chips" id="peopleChips">${people.map((p) => `<button class="chip ${on(p.id) ? "" : "off"}" data-id="${p.id}"><i style="background:${p.color}"></i>${p.image ? `<img src="${esc(p.image)}" alt="">` : ""}${esc(p.name)}</button>`).join("")}</div>
      <p class="faint" style="font-size:12.5px;margin:10px 0 0">Bấm vào tên để ẩn/hiện nghệ sĩ trên biểu đồ.</p>
    </div>
    <div class="section">
      ${card(`${cmpBarTitle(metricName)} <span class="faint">${S.compare.days ? `${fmtDate(st.now - S.compare.days * 86400)} → ${fmtDT(st.now)}` : `${fmtDT(st.now)} · cột cao hơn = nhiều hơn`}</span>`,
        `<div class="chart-box tall" id="cmpBarBox"><canvas id="cmpBar2"></canvas></div><div class="chart-empty-static" id="cmpBarEmpty" hidden></div><p class="method" id="cmpBarNote" hidden></p>`)}
    </div>
    <div class="section">
      ${card(`Diễn biến theo thời gian · ${metricName[S.compare.metric]}`, `<div class="chart-box" id="cmpLineBox"><canvas id="cmpLine"></canvas></div><div class="chart-empty-static" id="cmpEmpty" hidden></div>
      ${src([["Spotify", "https://open.spotify.com/"], ["Lịch sử ML: MusicMetricsVault", "https://www.musicmetricsvault.com/"], ["Đối chiếu: app.artist.tools", artistTools()]])}`)}
    </div>
    <div class="section">
      <h3 class="h3" style="margin-bottom:12px">Bảng so sánh chi tiết</h3>
      <div class="table-wrap"><table><thead><tr><th>Nghệ sĩ</th><th class="r">Tổng stream</th><th class="r">Đứng tên đầu</th><th class="r">Bài chung</th>${NEUTRAL ? "" : `<th class="r">So với Tùng</th><th>Vùng</th>`}<th class="r">Monthly listeners</th><th>Đối chiếu</th></tr></thead><tbody>
        ${people.map((p) => `<tr class="clickable" data-artist="${p.id}"><td><div class="song-cell" style="min-width:150px">${avatar(p.image)}<b>${esc(p.name)}</b></div></td>
          <td class="r num"><b>${fmt(p.total)}</b></td><td class="r num">${fmt(p.lead)}</td><td class="r num">${isNum(p.total) && isNum(p.lead) ? fmt(p.total - p.lead) : "—"}</td>
          ${NEUTRAL ? "" : `<td class="r num">${p.id === st.main.id ? "—" : isNum(p.gap) ? `<span class="${p.gap < 0 ? "up" : "down"}">${signed(-p.gap)}</span>` : "—"}</td>
          <td>${p.id === st.main.id ? `<span class="tag overtaken">GOAT</span>` : zoneTag(p.zone)}</td>`}
          <td class="r num">${fmt(p.monthly_listeners)}</td>
          <td>${refLinks(p)}</td></tr>`).join("")}
      </tbody></table></div>
      ${methodNote("", [
        "Tổng stream = mọi bài có tên nghệ sĩ trên Spotify (giống app.artist.tools).",
        "“Đứng tên đầu” = bài nghệ sĩ được ghi tên đầu tiên trên Spotify.",
        "Chartmasters tách Lead/Feat theo cách phân loại credit riêng nên số Lead của họ khác.",
      ])}
    </div>
  </section>`;
}
async function afterCompare() {
  const st = S.state;
  const people = [st.main, ...st.rivals].filter(Boolean);
  $$("#metricSeg button").forEach((b) => (b.onclick = () => { S.compare.metric = b.dataset.v; render(true); }));
  $$("#daysSeg button").forEach((b) => (b.onclick = () => { S.compare.days = Number(b.dataset.v); render(true); }));
  $$("#peopleChips .chip").forEach((b) => (b.onclick = () => {
    const id = b.dataset.id;
    S.compare.off.has(id) ? S.compare.off.delete(id) : S.compare.off.add(id);
    render(true);
  }));
  const ids = people.filter((p) => !S.compare.off.has(p.id)).map((p) => p.id);
  if (!ids.length) return;
  const data = await api(`/api/series?metric=${S.compare.metric}&days=${S.compare.days}&entities=${ids.map((i) => "a:" + i).join(",")}`);
  if (!$("#cmpBar2")) return;
  const series = data.series.filter((s) => s.points.length);
  compareBars(people.filter((p) => ids.includes(p.id)), series);
  const moving = series.filter((s) => new Set(s.points.map((p) => p[1])).size > 1 || (S.compare.metric === "daily" && s.points.length));
  if (!moving.length) {
    $("#cmpLineBox").hidden = true;
    const empty = $("#cmpEmpty");
    empty.hidden = false;
    empty.innerHTML = `📈 Chưa có biến động để vẽ: kể từ khi app bắt đầu theo dõi (${fmtDT(Math.min(...series.map((s) => s.points[0][0])))}), Spotify chưa cập nhật số mới.<br>Spotify thường cập nhật lượt nghe <b>1 lần/ngày</b> — từ lần cập nhật kế tiếp, biểu đồ sẽ hiện đường tăng của từng người.`;
    return;
  }
  lineChart($("#cmpLine"), moving);
}
function cmpBarTitle(metricName) {
  const { metric, days } = S.compare;
  if (!days) return `${metric === "daily" ? "Tốc độ hiện tại" : "Xếp hạng hiện tại"} · ${metricName[metric]}`;
  if (metric === "daily") return `Trung bình ${days} ngày · ${metricName.daily}`;
  return `${metric === "total" ? "Tăng thêm" : "Thay đổi"} trong ${days} ngày · ${metricName[metric]}`;
}
/* "Tất cả" = current numbers; 7/30/90 days = how much each person moved inside that window. */
function compareBars(picked, series) {
  const { metric, days } = S.compare;
  const mainId = S.state.main.id;
  const colorOf = new Map(picked.map((p) => [p.id, p.color]));
  let rows;
  if (!days) {
    const key = { total: "total", daily: "rate", ml: "monthly_listeners", followers: "followers" }[metric];
    rows = picked.filter((p) => isNum(p[key])).map((p) => ({ name: p.name, value: Math.round(p[key]), main: p.id === mainId, color: p.color }));
  } else {
    const since = nowSec() - days * 86400;
    rows = series.map((s) => {
      const pts = s.points, id = s.entity.slice(2);
      const value = metric === "daily"
        ? Math.round(pts.reduce((sum, p) => sum + p[1], 0) / pts.length)
        : pts[pts.length - 1][1] - pts[0][1];
      const partial = metric !== "daily" && pts[0][0] > since + 3600;
      return { name: s.name, value, main: id === mainId, color: colorOf.get(id),
        note: metric === "daily" ? ` từ ${pts.length} lần Spotify cập nhật` : partial ? ` tính từ ${fmtDT(pts[0][0])}` : "", partial };
    });
  }
  rows.sort((a, b) => b.value - a.value);
  const box = $("#cmpBarBox"), empty = $("#cmpBarEmpty"), note = $("#cmpBarNote");
  const still = days && metric !== "daily" && rows.every((r) => r.value === 0);
  if (!rows.length || still) {
    box.hidden = true;
    empty.hidden = false;
    const from = series.length ? Math.min(...series.map((s) => s.points[0][0])) : null;
    empty.innerHTML = days
      ? `📊 Chưa có biến động trong ${days} ngày qua để so sánh${from ? ` — số liệu này được ghi nhận từ <b>${fmtDT(from)}</b>` : ""}.<br>Spotify cập nhật lượt nghe khoảng <b>1 lần/ngày</b>; sau mỗi lần cập nhật, cột sẽ hiện mức tăng của từng người.`
      : `📊 Chưa có số stream/ngày: cần ít nhất 1 lần Spotify cập nhật lượt nghe kể từ khi bắt đầu theo dõi (~1 lần/ngày).`;
    return;
  }
  barChart($("#cmpBar2"), rows, { signed: days > 0 && metric !== "daily" });
  if (rows.some((r) => r.partial)) {
    note.hidden = false;
    note.textContent = `Một số người chưa đủ ${days} ngày dữ liệu — mức thay đổi được tính từ lần ghi nhận đầu tiên (chạm vào cột để xem ngày bắt đầu).`;
  }
}

/* ================================================================ songs */
async function pageSongs() {
  const data = await api("/api/songs");
  S.songsData = data;
  const up = S.state.upcoming;
  let songs = data.songs.slice();
  const q = S.songs.q.trim().toLowerCase();
  if (q) songs = songs.filter((t) => t.name.toLowerCase().includes(q) || (t.album_name || "").toLowerCase().includes(q));
  const sorters = {
    playcount: (a, b) => (b.playcount || 0) - (a.playcount || 0),
    delta: (a, b) => (b.day_gain ?? -1) - (a.day_gain ?? -1) || (b.playcount || 0) - (a.playcount || 0),
    date: (a, b) => String(b.release_date || "").localeCompare(String(a.release_date || "")),
    next: (a, b) => (a.to_next ?? 1e18) - (b.to_next ?? 1e18),
  };
  songs.sort(sorters[S.songs.sort] || sorters.playcount);
  const total = data.songs.reduce((s, t) => s + (t.playcount || 0), 0);
  const waitNote = S.songs.sort === "delta" && data.songs.length && !data.songs.some((t) => isNum(t.day_gain))
    ? `<div class="note-box">⏳ Chưa xếp được theo <b>Tăng mạnh</b>: app theo dõi từng bài từ <b class="num">${fmtDT(trackingSince(data.songs))}</b>, tới giờ Spotify chưa cập nhật lượt stream lần nào (Spotify cập nhật khoảng <b>1 lần/ngày</b>).<br>Ngay sau lần cập nhật kế tiếp, danh sách tự xếp theo số stream tăng trong 1 ngày.</div>`
    : "";
  return `<section class="page">
    ${pageHead("Kho", "bài hát.", `Toàn bộ <b>${data.songs.length}</b> bài của Sơn Tùng M-TP trên Spotify · tổng <b class="num">${fmt(total)}</b> stream.`, "photo-cardigan.jpg", "Behind the scenes")}
    <div class="grid ${STATIC ? "" : "g2"}">
      ${upcomingCard(up)}
      ${STATIC ? "" : `<div class="card">
        <h3 class="card-title">Thêm bài hát để theo dõi</h3>
        <p class="muted" style="margin-top:-6px;font-size:13.5px">Dán link Spotify của bài hát hoặc album (nhiều link cách nhau bằng dấu cách/xuống dòng). Bài mới của Tùng cũng được <b>tự động phát hiện</b>.</p>
        <textarea class="input" id="songInput" placeholder="https://open.spotify.com/track/..."></textarea>
        <div class="row" style="margin-top:10px"><button class="btn" id="songAdd">Thêm & theo dõi</button><span class="faint" id="songMsg" style="font-size:13px"></span></div>
      </div>`}
    </div>
    ${data.pinned.length ? `<div class="section"><h3 class="h3" style="margin-bottom:12px">Đang ghim theo dõi</h3><div class="grid g3">${data.pinned.map(pinnedCard).join("")}</div></div>` : ""}
    ${q ? "" : vnChartCard(data.vn_chart, data.songs)}
    <div class="section">
      <div class="row toolbar">
        <input class="input" id="songSearch" placeholder="Tìm bài hát…" value="${esc(S.songs.q)}" style="max-width:280px">
        <div class="seg" id="songSort">${[["playcount", "Nhiều stream"], ["delta", "Tăng mạnh"], ["next", "Sắp chạm mốc"], ["date", "Mới nhất"]].map(([k, v]) => `<button data-v="${k}" class="${S.songs.sort === k ? "on" : ""}">${v}</button>`).join("")}</div>
        <span class="spacer"></span>
        <button class="btn ghost sm" id="songCompare" ${S.songs.sel.size ? "" : "disabled"}>So sánh ${S.songs.sel.size || ""} bài đã chọn</button>
      </div>
      ${waitNote}
      <div class="table-wrap"><table>
        <thead><tr><th></th><th>#</th><th>Bài hát</th><th>Phát hành</th><th class="r">Stream</th><th class="r">Tăng 1 ngày</th><th>Mốc kế tiếp</th><th>Cập nhật</th><th>Nguồn</th></tr></thead>
        <tbody>${songs.map((t, i) => songRow(t, i)).join("") || `<tr><td colspan="9"><div class="empty">Đang đếm bài hát…</div></td></tr>`}</tbody>
      </table></div>
      ${src([["Spotify · playcount từng bài", spotifyArtist(data.artist_id) + "/discography/all"], ["Đối chiếu: app.artist.tools", artistTools()]])}
      <div class="card" id="songCmpCard" style="margin-top:18px" ${S.songs.sel.size ? "" : "hidden"}>
        <h3 class="card-title">So sánh tổng stream <span class="faint">${fmtDT(S.state.now)} · cột cao hơn = nhiều stream hơn</span></h3>
        <div class="chart-box"><canvas id="songCmpBar"></canvas></div>
        <h3 class="card-title" style="margin-top:22px">Stream tăng mỗi ngày</h3>
        <div class="chart-box" id="songCmpDayBox"><canvas id="songCmpDay"></canvas></div>
        <div class="chart-empty-static" id="songCmpEmpty" hidden></div>
      </div>
    </div>
  </section>`;
}
// His songs on Spotify's daily Vietnam Top 200 (via kworb.net).
const VN_CHART_URL = "https://kworb.net/spotify/country/vn_daily.html";
function vnChartCard(c, songs) {
  const title = (note) => `<h3 class="card-title">🇻🇳 Hạng Spotify Việt Nam <span class="faint">${note}</span></h3>`;
  const from = src([["Spotify Charts", "https://charts.spotify.com/charts/view/regional-vn-daily/latest"], ["kworb.net", VN_CHART_URL]]);
  if (!c) return `<div class="section"><div class="card">${title("Top 200 hằng ngày")}<div class="empty">Đang chờ lần đọc bảng xếp hạng đầu tiên.</div>${from}</div></div>`;
  const known = new Map(songs.map((t) => [t.id, t]));
  const rows = (c.songs || []).map((r) => {
    const t = known.get(r.track_id);
    return `<tr ${t ? `class="clickable" data-song="${t.id}"` : ""}><td class="num"><b>#${r.pos}</b></td><td class="r">${amChange(r.change)}</td>
      <td><div class="song-cell">${t && t.cover ? `<img src="${esc(t.cover)}" alt="" loading="lazy">` : ""}<div><b>${esc(t ? t.name : r.title)}</b></div></div></td>
      <td class="r num">${fmt(r.streams)}</td><td class="r num">#${r.peak_pos}</td><td class="r num">${fmt(r.days)}</td></tr>`;
  }).join("");
  return `<div class="section" id="vnChart"><div class="card">
    ${title(`BXH ngày ${isoDate(c.date)} · ${(c.songs || []).length} bài trong Top ${c.size}`)}
    ${rows ? `<div class="table-wrap"><table><thead><tr><th>Hạng</th><th class="r">Thay đổi</th><th>Bài hát</th><th class="r">Stream trong ngày</th><th class="r">Hạng cao nhất</th><th class="r">Số ngày trên BXH</th></tr></thead><tbody>${rows}</tbody></table></div><div class="chart-hint">↔ Kéo ngang để xem hết</div>`
      : `<div class="empty">Ngày này không có bài nào của Sơn Tùng M-TP trong Top ${c.size}.</div>`}
    <p class="faint" style="font-size:12.5px;margin-bottom:0">Stream trong ngày chỉ tính tại Việt Nam, nên thấp hơn “Tăng 1 ngày” ở bảng dưới (toàn cầu). BXH ra chậm khoảng 1–2 ngày${c.checked_at ? `, app kiểm tra mỗi 3 giờ (lần cuối ${fmtDT(c.checked_at)})` : ""}. Bấm vào bài để xem hạng từng ngày.</p>
    ${from}
  </div></div>`;
}
function vnDaysHtml(days) {
  if (!days || !days.length) return "";
  const rows = days.slice().reverse().map(([d, pos, streams]) => `<tr><td>${isoDate(d)}</td><td class="r num"><b>#${pos}</b></td><td class="r num">${na(streams)}</td></tr>`).join("");
  return `<h3 class="h3" style="margin:18px 0 10px">Hạng Spotify Việt Nam từng ngày</h3>
    <div class="table-wrap" style="max-height:320px;overflow-y:auto"><table><thead><tr><th>Ngày</th><th class="r">Hạng</th><th class="r">Stream tại Việt Nam</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="faint" style="font-size:12.5px">Chỉ có những ngày bài nằm trong Top 200. ${src([["kworb.net", VN_CHART_URL]])}</p>`;
}
function songRow(t, i) {
  const done = t.step ? 1 - t.to_next / t.step : 0;
  return `<tr class="clickable" data-song="${t.id}">
    <td><input type="checkbox" class="song-sel" data-id="${t.id}" ${S.songs.sel.has(t.id) ? "checked" : ""}></td>
    <td><span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span></td>
    <td><div class="song-cell">${t.cover ? `<img src="${esc(t.cover)}" alt="" loading="lazy">` : ""}<div><b>${esc(t.name)}</b><small>${esc(t.album_name || "")}${t.role === "feature" ? " · feat" : ""}</small></div></div></td>
    <td class="num">${isoDate(t.release_date)}</td>
    <td class="r num"><b>${fmt(t.playcount)}</b></td>
    <td class="r num">${isNum(t.day_gain) ? `<span class="up">${signed(t.day_gain)}</span><div class="faint" style="font-size:12px;white-space:nowrap">${fmtDate(t.day_gain_at)}</div>` : `<span class="faint" title="Chờ Spotify cập nhật">—</span>`}</td>
    <td><div class="num" style="font-size:12.5px">${fmt(t.next_milestone)}</div><div class="num faint" style="font-size:12px;white-space:nowrap">(còn ${fmt(t.to_next)})</div><div class="mini-bar"><i style="width:${(done * 100).toFixed(1)}%"></i></div></td>
    <td class="faint" style="font-size:12.5px;white-space:nowrap">${fmtDT(t.last_change_at || t.last_checked_at)}</td>
    <td><a class="src-link" href="${spotifyTrack(t.id)}" target="_blank" rel="noopener">Spotify ↗</a></td>
  </tr>`;
}
function pinnedCard(t) {
  return `<div class="card clickable" data-song="${t.id}"><div class="song-cell">${t.cover ? `<img src="${esc(t.cover)}" alt="">` : ""}<div><b>${esc(t.name)}</b><small>${esc((t.artists || []).map((a) => a.name).join(", "))}</small></div></div>
    <div class="v num" style="font-size:26px;font-weight:800;margin-top:12px">${fmt(t.playcount)}</div>
    <div class="faint" style="font-size:12.5px">${isNum(t.last_delta) ? `<span class="up">${signed(t.last_delta)}</span> · ` : ""}mốc ${fmt(t.next_milestone)}<br>(còn ${fmt(t.to_next)})</div>
    ${STATIC ? "" : `<div class="row" style="margin-top:10px"><button class="btn ghost sm" data-unpin="${t.id}">Bỏ ghim</button></div>`}</div>`;
}
function upcomingCard(up) {
  if (!up) return `<div class="card"><h3 class="card-title">Bài sắp phát hành</h3><div class="empty">${STATIC ? "Chưa có lịch phát hành mới." : "Chưa cài đặt — vào Cài đặt để thêm."}</div></div>`;
  const t = up.track;
  return `<div class="card card-red">
    <h3 class="card-title">🚗 ${esc(up.title)} <span class="faint">${up.release_at ? fmtFull(up.release_at) : ""}</span></h3>
    ${t ? `<div class="big-number num" style="font-size:44px">${fmt(t.playcount)}</div>
      <div class="muted">stream · mốc kế ${fmt(t.next_milestone)}<br>(còn ${fmt(t.to_next)}) · ${isNum(t.last_delta) ? `tăng ${signed(t.last_delta)} lần gần nhất` : "chờ Spotify cập nhật"}</div>`
      : up.released ? `<p class="lead" style="margin-top:0">Đã tới giờ phát hành — app đang dò bài <b>${esc(up.title)}</b> trên Spotify mỗi ${S.state.settings.refresh_minutes} phút và sẽ báo ngay khi có.</p>`
      : `<div class="cd-inline num" id="cdInline"></div><p class="muted" style="font-size:13.5px">Sẽ update thêm MV "${esc(up.title)}" ngay sau khi MV ra mắt</p>`}
  </div>`;
}
async function afterSongs() {
  const inp = $("#songSearch");
  if (inp) inp.oninput = debounce(() => { S.songs.q = inp.value; render(true, "#songSearch"); }, 250);
  $$("#songSort button").forEach((b) => (b.onclick = () => { S.songs.sort = b.dataset.v; render(true); }));
  $$(".song-sel").forEach((c) => {
    c.onclick = (e) => e.stopPropagation();
    c.onchange = () => { c.checked ? S.songs.sel.add(c.dataset.id) : S.songs.sel.delete(c.dataset.id); render(true); };
  });
  $$("[data-unpin]").forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation();
    await api(`/api/songs/${b.dataset.unpin}`, { method: "DELETE" });
    toast({ title: "Đã bỏ ghim", level: "info" });
    render(true);
  }));
  const add = $("#songAdd");
  if (add) add.onclick = async () => {
    const v = $("#songInput").value.trim();
    if (!v) return;
    add.disabled = true;
    $("#songMsg").textContent = "Đang lấy dữ liệu từ Spotify…";
    try {
      const r = await api("/api/songs", { method: "POST", body: { input: v } });
      $("#songMsg").textContent = `Đã thêm ${r.added.length} bài${r.errors.length ? ` · lỗi: ${r.errors.map((e) => e.error).join("; ")}` : ""}`;
      if (r.added.length) { toast({ title: `Đang theo dõi ${r.added.map((a) => a.name).join(", ")}`, level: "success" }); render(true); }
    } catch (e) { $("#songMsg").textContent = e.message; }
    add.disabled = false;
  };
  const cmpBtn = $("#songCompare");
  if (cmpBtn) cmpBtn.onclick = () => $("#songCmpCard").scrollIntoView({ behavior: "smooth" });
  if (S.songs.sel.size && $("#songCmpBar")) await songCompareCharts([...S.songs.sel]);
  tickCountdown();
}
const SONG_COLORS = ["#e50914", "#ffb020", "#3ec7ff", "#a78bfa", "#34d399", "#f472b6", "#facc15", "#fb923c"];
async function songCompareCharts(ids) {
  const byId = new Map(S.songsData.songs.concat(S.songsData.pinned || []).map((t) => [t.id, t]));
  const colorOf = new Map(ids.map((id, i) => [id, SONG_COLORS[i % SONG_COLORS.length]]));
  const picked = ids.map((id) => byId.get(id)).filter(Boolean);
  barChart($("#songCmpBar"), picked.filter((t) => isNum(t.playcount))
    .map((t) => ({ name: t.name, value: t.playcount, color: colorOf.get(t.id) }))
    .sort((a, b) => b.value - a.value), { wrap: 16 });
  const res = await api(`/api/series?metric=daily&entities=${ids.map((i) => "t:" + i).join(",")}`);
  if (!$("#songCmpDay")) return;
  const series = res.series.filter((s) => s.points.length).map((s) => ({ ...s, color: colorOf.get(s.entity.slice(2)) }));
  if (!series.length) {
    $("#songCmpDayBox").hidden = true;
    const empty = $("#songCmpEmpty");
    empty.hidden = false;
    empty.innerHTML = `📈 Chưa có số stream tăng mỗi ngày: app theo dõi từ <b>${fmtDT(trackingSince(picked))}</b>, tới giờ Spotify chưa cập nhật lượt nghe lần nào.<br>Spotify cập nhật khoảng <b>1 lần/ngày</b> — sau lần cập nhật kế tiếp, biểu đồ sẽ hiện số stream tăng mỗi ngày của từng bài.`;
  } else if (Math.max(...series.map((s) => s.points.length)) < 2) {
    // Only one Spotify refresh so far: compare that day's gain as columns.
    barChart($("#songCmpDay"), series.map((s) => ({ name: s.name, value: s.points[s.points.length - 1][1], color: s.color }))
      .sort((a, b) => b.value - a.value), { wrap: 16 });
  } else {
    lineChart($("#songCmpDay"), series);
  }
}

/* ============================================================= youtube */
const YT_KIND = { mv: "MV", visualizer: "Visualizer", remix: "Remix", version: "Phiên bản", lyric: "Lyric" };
const ytWatch = (id) => `https://www.youtube.com/watch?v=${id}`;
// 11900000 -> "11,9 triệu" (YouTube publishes subscribers with 3 significant digits)
function shortVi(n) {
  if (!isNum(n)) return "—";
  for (const [div, unit] of [[1e9, "tỷ"], [1e6, "triệu"], [1e3, "nghìn"]]) {
    if (n >= div) return `${String(Number((n / div).toPrecision(3))).replace(".", ",")} ${unit}`;
  }
  return fmt(n);
}
const spanText = (sec) => (sec >= 5400 ? `${Math.round(sec / 3600)} giờ` : `${Math.max(1, Math.round(sec / 60))} phút`);
// Above 1 million YouTube's pages only show "1,2 Tr"; those are filled in from YouTube's official numbers.
const ytComments = (v) => (isNum(v.comments) ? `${v.comments_exact ? "" : "≥ "}${fmt(v.comments)}` : "—");
function ytGain(v) {
  if (!isNum(v.gain_24h)) return `<span class="faint" title="Đang đếm">—</span>`;
  const note = v.gain_span < 86000 ? `<div class="faint" style="font-size:12px;white-space:nowrap">trong ${spanText(v.gain_span)}</div>` : "";
  return `<span class="up">${signed(v.gain_24h)}</span>${note}`;
}
function ytMilestone(v) {
  const done = v.step ? 1 - v.to_next / v.step : 0;
  return `<div class="num" style="font-size:12.5px">${fmt(v.next_milestone)}</div><div class="num faint" style="font-size:12px;white-space:nowrap">(còn ${fmt(v.to_next)})</div><div class="mini-bar"><i style="width:${(done * 100).toFixed(1)}%"></i></div>`;
}
function ytUpcomingCard(data) {
  const up = S.state.upcoming, v = data.upcoming.video;
  if (!up && !v) return "";
  const title = esc((v && v.song) || up.title);
  if (v && !v.upcoming && isNum(v.views)) {
    return `<div class="card card-red clickable" data-yt="${v.id}">
      <h3 class="card-title">🚗 ${title} · YouTube <span class="faint">đăng ${isoDate(v.published)}</span></h3>
      <div class="big-number num" style="font-size:44px">${fmt(v.views)}</div>
      <div class="muted">lượt xem · ${isNum(v.gain_24h) ? `<span class="up">${signed(v.gain_24h)}</span> trong ${v.gain_span < 86000 ? spanText(v.gain_span) : "24 giờ"} · ` : ""}mốc kế ${fmt(v.next_milestone)}<br>(còn ${fmt(v.to_next)})</div>
      <div class="muted" style="margin-top:6px">${fmt(v.likes)} lượt thích · ${ytComments(v)} bình luận</div>
    </div>`;
  }
  const left = up && up.release_at ? up.release_at - nowSec() : null;
  return `<div class="card card-red">
    <h3 class="card-title">🚗 MV ${title} <span class="faint">${up && up.release_at ? fmtFull(up.release_at) : ""}</span></h3>
    ${left > 0 ? `<div class="cd-inline num" id="cdInline"></div>` : ""}
    <p class="muted" style="font-size:13.5px">${v ? `Premiere đã lên lịch trên kênh YouTube — <a href="${ytWatch(v.id)}" target="_blank" rel="noopener">mở trang chờ ↗</a>. ` : ""}${left > 0 || v
      ? `Sẽ update thêm MV "${title}" ngay sau khi MV ra mắt`
      : `Đã tới giờ ra mắt — app đang dò MV ${title} trên kênh YouTube mỗi ~15 phút và sẽ báo ngay khi có.`}</p>
  </div>`;
}
async function pageYoutube() {
  const data = await api("/api/youtube");
  S.ytData = data;
  const ch = data.channel;
  let vids = data.videos.slice();
  const q = S.yt.q.trim().toLowerCase();
  if (q) vids = vids.filter((v) => `${v.song} ${v.title}`.toLowerCase().includes(q));
  const sorters = {
    views: (a, b) => (b.views || 0) - (a.views || 0),
    gain: (a, b) => (b.rate ?? -1) - (a.rate ?? -1) || (b.views || 0) - (a.views || 0),
    next: (a, b) => (a.to_next ?? 1e18) - (b.to_next ?? 1e18),
    date: (a, b) => String(b.published || "").localeCompare(String(a.published || "")),
    likes: (a, b) => (b.likes || 0) - (a.likes || 0),
  };
  vids.sort(sorters[S.yt.sort] || sorters.views);
  const subsDone = ch.subs && ch.subs_step ? 1 - (ch.subs_next - ch.subs) / ch.subs_step : 0;
  const totalDone = ch.total && ch.total_step ? 1 - (ch.total_next - ch.total) / ch.total_step : 0;
  const approx = data.videos.some((v) => isNum(v.comments) && !v.comments_exact);
  const gainNote = (g, span) => (isNum(g) ? `<span class="up">${signed(g)}</span> <span class="faint">trong ${span < 86000 ? spanText(span) : "24 giờ"}</span>` : `<span class="faint">Đang đếm…</span>`);
  const toward = (done, next, left) => `<div class="bar bar-sm"><div class="bar-fill" style="width:${(done * 100).toFixed(2)}%"></div></div>
    <div class="d">Tới mốc <b class="num">${fmt(next)}</b>: còn ${left}</div>`;
  // YouTube never publishes exact subscribers, so the running number is Livecounts.io's estimate (their official embed, credited as their terms ask).
  const lcPage = ch.id && `https://livecounts.io/youtube-live-subscriber-counter/${encodeURIComponent(ch.id)}`;
  const liveSubs = ch.id ? `<div class="card card-red kpi span2 live-subs">
        <small><i class="live-dot"></i>Subscribers trực tiếp · ước tính</small>
        <div class="ls-row">
          <div class="lc-frame" data-keep="lc:${esc(ch.id)}"><span class="lc-wait">Đang tải…</span><iframe src="https://livecounts.io/embed/youtube-live-subscriber-counter/${encodeURIComponent(ch.id)}" title="Subscribers trực tiếp — ước tính của Livecounts.io" scrolling="no" loading="lazy" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"></iframe></div>
          <div class="d">Nhảy số mỗi 5&nbsp;giây. Đây là số <b>ước&nbsp;tính</b> do <a href="${lcPage}" target="_blank" rel="noopener">Livecounts.io&nbsp;↗</a> cung cấp, không phải số chính thức của YouTube.</div>
        </div></div>` : "";
  return `<section class="page">
    ${pageHead("Kênh", "YouTube.", `Tracking dữ liệu từ kênh <a href="${esc(ch.url || "https://www.youtube.com/@Sontungmtp")}" target="_blank" rel="noopener"><b>"${esc(ch.title || "Sơn Tùng M-TP Official")}"</b> ↗</a><br>Tổng số lượng MV: <b>${fmt(ch.mv_count)}</b>`, "photo-cap.jpg", "Khung hình MV", "r")}
    ${ch.checked_at ? `<div class="grid g4 dense">
      <div class="card kpi"><small>Subscribers · YouTube công bố</small><div class="v num">${fmt(ch.subs)}</div><div class="d faint">YouTube chỉ công bố 3 chữ số đầu: <b>${shortVi(ch.subs)}</b></div>
        ${isNum(ch.subs_next) ? toward(subsDone, ch.subs_next, `tối đa <b class="num">${fmt(ch.subs_next - ch.subs)}</b>`) : ""}</div>
      ${liveSubs}
      <div class="card kpi"><small>Cập nhật</small><div class="v" style="font-size:20px">${fmtDT(ch.checked_at)}</div><div class="d faint">Tự động ~15 phút/lần</div></div>
      <div class="card kpi"><small>Tổng lượt xem (không tính Shorts)</small><div class="v num">${fmt(ch.total)}</div><div class="d">${gainNote(ch.total_gain_24h, ch.total_span)}</div>
        ${isNum(ch.total_next) ? toward(totalDone, ch.total_next, `<b class="num">${fmt(ch.total_next - ch.total)}</b> lượt xem`) : ""}
        <button type="button" id="ytHistory" class="history-link" aria-haspopup="dialog">Xem theo ngày <span aria-hidden="true">→</span></button>${shareBtn(ytTotalItem(ch))}
      </div>
      <div class="card kpi"><small>Lượt xem ${fmt(ch.mv_count)} MV</small><div class="v num">${fmt(ch.mv_views)}</div><div class="d">${gainNote(ch.mv_gain_24h, Math.max(0, ...data.videos.map((v) => v.gain_span || 0)))}</div></div>
      <div class="card kpi"><small>Video dài trên kênh</small><div class="v num">${fmt(ch.long_count)}</div><div class="d faint">${fmt(ch.mv_count)} MV · không tính ${isNum(ch.video_count) ? fmt(ch.video_count - ch.long_count) : "các"} Shorts</div></div>
      <div class="card kpi"><small>Bộ đếm của kênh</small><div class="v num">${fmt(ch.views_all)}</div><div class="d faint">Gồm cả Shorts và video đã ẩn/xoá</div></div>
    </div>` : `<div class="card"><div class="empty">Đang đọc kênh YouTube lần đầu — số liệu sẽ có sau lần cập nhật kế tiếp (~15 phút).</div></div>`}
    <div class="section">${ytUpcomingCard(data)}</div>
    <div class="section">
      <div class="row toolbar">
        <input class="input" id="ytSearch" placeholder="Tìm MV…" value="${esc(S.yt.q)}" style="max-width:280px">
        <div class="seg" id="ytSort">${[["views", "Nhiều view"], ["gain", "Tăng mạnh"], ["next", "Sắp chạm mốc"], ["date", "Mới nhất"], ["likes", "Nhiều like"]].map(([k, v]) => `<button data-v="${k}" class="${S.yt.sort === k ? "on" : ""}">${v}</button>`).join("")}</div>
        <span class="spacer"></span>
        <button class="btn ghost sm" id="ytCompare" ${S.yt.sel.size ? "" : "disabled"}>So sánh ${S.yt.sel.size || ""} MV đã chọn</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th></th><th>#</th><th>MV</th><th>Đăng ngày</th><th class="r">Lượt xem</th><th class="r">Tăng 24h</th><th class="r">Lượt thích</th><th class="r">Bình luận</th><th>Mốc kế tiếp</th><th>Nguồn</th></tr></thead>
        <tbody>${vids.map((v, i) => ytRow(v, i)).join("") || `<tr><td colspan="10"><div class="empty">${data.videos.length ? "Không có MV khớp từ khoá." : "Đang đọc danh sách MV…"}</div></td></tr>`}</tbody>
      </table></div>
      ${src([["YouTube · " + (ch.title || "Sơn Tùng M-TP Official"), ch.url || "https://www.youtube.com/@Sontungmtp"], ["Đối chiếu: kworb.net", "https://kworb.net/youtube/"]])}
      ${methodNote("Cách tính:", [
        "Lượt xem, lượt thích, bình luận lấy trực tiếp từ trang video trên YouTube — số đầy đủ, không làm tròn.",
        `Bình luận trên 1 triệu: trang video chỉ hiện dạng “1,2 Tr”, nên lấy số đầy đủ từ nguồn số liệu chính thức của YouTube${approx ? " (tạm hiện số trên trang video, có dấu ≥)" : ""}.`,
        "Tổng lượt xem = cộng mọi video dài trên kênh, <b>không tính Shorts</b>. Bộ đếm của kênh còn gồm Shorts và video đã ẩn/xoá nên lớn hơn.",
        "Subscribers: YouTube chỉ công bố 3 chữ số đầu (VD 11,9 triệu), kể cả ở nguồn số liệu chính thức. Bộ đếm trực tiếp là <b>ước tính</b> của Livecounts.io, chỉ để tham khảo; thông báo mốc subscribers vẫn theo số YouTube công bố.",
        "\"Bình luận nhắc nhiều\": 3 từ khoá đứng đầu của MV, bấm vào MV để xem đủ. Tính trên tối đa 500 bình luận mỗi MV; MV mới đọc lại mỗi ngày trong tuần đầu, sau đó thưa dần.",
        "Chỉ tính MV: MV chính thức, Visualizer, Remix và các phiên bản (softer, piano, karaoke…). Không tính teaser, trailer, hậu trường, stage, livestream, quảng cáo, Shorts.",
      ])}
      <div class="card" id="ytCmpCard" style="margin-top:18px" ${S.yt.sel.size ? "" : "hidden"}>
        <h3 class="card-title">So sánh lượt xem <span class="faint">${fmtDT(ch.checked_at)} · cột cao hơn = nhiều view hơn</span></h3>
        <div class="chart-box"><canvas id="ytCmpBar"></canvas></div>
        <h3 class="card-title" style="margin-top:22px">Lượt xem tăng mỗi ngày</h3>
        <div class="chart-box" id="ytCmpDayBox"><canvas id="ytCmpDay"></canvas></div>
        <div class="chart-empty-static" id="ytCmpEmpty" hidden></div>
      </div>
    </div>
  </section>`;
}
function ytRow(v, i) {
  return `<tr class="clickable" data-yt="${v.id}">
    <td><input type="checkbox" class="yt-sel" data-id="${v.id}" ${S.yt.sel.has(v.id) ? "checked" : ""}></td>
    <td><span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span></td>
    <td><div class="song-cell yt-cell">${v.thumb ? `<img class="yt-thumb" src="${esc(v.thumb)}" alt="" loading="lazy">` : ""}<div><b>${esc(v.song)} <span class="tag kind">${YT_KIND[v.kind] || "MV"}</span></b><small>${esc(v.title)}</small>${talkLine(v.talk)}</div></div></td>
    <td class="num">${v.upcoming ? `<span class="tag kind">Sắp ra mắt</span>` : isoDate(v.published)}</td>
    <td class="r num"><b>${fmt(v.views)}</b></td>
    <td class="r num">${ytGain(v)}</td>
    <td class="r num">${fmt(v.likes)}</td>
    <td class="r num">${ytComments(v)}</td>
    <td>${ytMilestone(v)}</td>
    <td><a class="src-link" href="${ytWatch(v.id)}" target="_blank" rel="noopener">YouTube ↗</a></td>
  </tr>`;
}
// The live subscriber counter fills ~86% of its card's inner width (1.1× to 2.3× the embed's own size).
let liveFit = null;
function fitLiveCounter() {
  if (liveFit) liveFit.disconnect();
  const card = $(".live-subs"), frame = card && $(".lc-frame", card);
  if (!frame) return;
  const w = parseFloat(getComputedStyle(frame).getPropertyValue("--w")) || 191.7;
  liveFit = new ResizeObserver(([e]) => frame.style.setProperty("--s", Math.min(2.3, Math.max(1.1, (e.contentRect.width * 0.86 - 2) / w)).toFixed(3)));
  liveFit.observe(card);
}
async function afterYoutube() {
  fitLiveCounter();
  const history = $("#ytHistory");
  if (history) history.onclick = () => openViewHistory(S.ytData.channel, history);
  const inp = $("#ytSearch");
  if (inp) inp.oninput = debounce(() => { S.yt.q = inp.value; render(true, "#ytSearch"); }, 250);
  $$("#ytSort button").forEach((b) => (b.onclick = () => { S.yt.sort = b.dataset.v; render(true); }));
  $$(".yt-sel").forEach((c) => {
    c.onclick = (e) => e.stopPropagation();
    c.onchange = () => { c.checked ? S.yt.sel.add(c.dataset.id) : S.yt.sel.delete(c.dataset.id); render(true); };
  });
  const cmpBtn = $("#ytCompare");
  if (cmpBtn) cmpBtn.onclick = () => $("#ytCmpCard").scrollIntoView({ behavior: "smooth" });
  if (S.yt.sel.size && $("#ytCmpBar")) await ytCompareCharts([...S.yt.sel]);
  tickCountdown();
}
async function ytCompareCharts(ids) {
  const byId = new Map(S.ytData.videos.map((v) => [v.id, v]));
  const colorOf = new Map(ids.map((id, i) => [id, SONG_COLORS[i % SONG_COLORS.length]]));
  const picked = ids.map((id) => byId.get(id)).filter(Boolean);
  barChart($("#ytCmpBar"), picked.filter((v) => isNum(v.views))
    .map((v) => ({ name: v.song, value: v.views, color: colorOf.get(v.id) }))
    .sort((a, b) => b.value - a.value), { wrap: 16 });
  const res = await api(`/api/series?metric=daily&entities=${ids.map((i) => "y:" + i).join(",")}`);
  if (!$("#ytCmpDay")) return;
  const series = res.series.filter((s) => s.points.length).map((s) => ({ ...s, color: colorOf.get(s.entity.slice(2)) }));
  if (Math.max(0, ...series.map((s) => s.points.length)) >= 2) return lineChart($("#ytCmpDay"), series);
  // Under two days of history: compare the latest 24 hours (or what has been counted so far).
  const rows = picked.filter((v) => isNum(v.gain_24h)).map((v) => ({ name: v.song, value: v.gain_24h, color: colorOf.get(v.id),
    note: v.gain_span < 86000 ? ` trong ${spanText(v.gain_span)} theo dõi` : " trong 24 giờ" })).sort((a, b) => b.value - a.value);
  if (rows.length) return barChart($("#ytCmpDay"), rows, { wrap: 16, signed: true });
  $("#ytCmpDayBox").hidden = true;
  const empty = $("#ytCmpEmpty");
  empty.hidden = false;
  empty.innerHTML = `📈 Đang đếm: sau vài lần cập nhật (mỗi ~15 phút) sẽ có số lượt xem tăng của từng MV.`;
}
async function openVideo(id) {
  const d = await api(`/api/youtube/${id}`);
  const v = d.video;
  const pts = d.points.views || [];
  const likePts = d.points.likes || [], comPts = d.points.comments || [];
  const at = (arr, ts) => { let val = null; for (const p of arr) { if (p[0] <= ts) val = p[1]; else break; } return val; };
  const hist = pts.slice().reverse().slice(0, 60);
  openModal(`
    <div class="song-cell yt-cell" style="gap:16px">${v.thumb ? `<img class="yt-thumb lg" src="${esc(v.thumb)}" alt="">` : ""}
      <div><div class="eyebrow" style="margin:0">YouTube · ${YT_KIND[v.kind] || "MV"}</div><h2 class="h2" style="font-size:34px">${esc(v.song)}</h2>
      <div class="muted">${esc(v.title)}<br>${v.upcoming ? "Sắp ra mắt" : `Đăng ${isoDate(v.published)}`}${v.duration_s ? ` · ${Math.floor(v.duration_s / 60)}:${pad(v.duration_s % 60)}` : ""}</div></div></div>
    <div class="grid g3" style="margin-top:18px">
      <div class="card card-red kpi"><small>Lượt xem</small><div class="v num">${fmt(v.views)}</div><div class="d">${ytGain(v)}</div>${shareBtn(videoItem(v))}</div>
      <div class="card kpi"><small>Lượt thích</small><div class="v num">${fmt(v.likes)}</div><div class="d faint">${isNum(v.likes) && isNum(v.views) && v.views ? `${pct(v.likes / v.views, 2)} người xem bấm thích` : ""}</div></div>
      <div class="card kpi"><small>Bình luận</small><div class="v num">${ytComments(v)}</div><div class="d faint">${v.comments_exact ? "Số chính xác" : "Tạm hiện số làm tròn trên trang video"}</div></div>
      <div class="card kpi"><small>Mốc kế tiếp</small><div class="v num">${fmt(v.next_milestone)}</div><div class="d">còn ${fmt(v.to_next)}${v.next_eta_at ? ` · ~${fmtDate(v.next_eta_at)}` : ""}</div>${isNum(v.views) ? shareBtn(videoGoal(v)) : ""}</div>
      <div class="card kpi"><small>View / ngày</small><div class="v num">${isNum(v.rate) ? fmt(v.rate) : "—"}</div><div class="d faint">${isNum(v.rate) && v.gain_span < 86000 ? `ước theo ${spanText(v.gain_span)} theo dõi` : "trong 24 giờ qua"}</div></div>
      <div class="card kpi"><small>Theo dõi từ</small><div class="v" style="font-size:20px">${fmtDT(v.first_seen_at)}</div><div class="d faint">Cập nhật ${fmtDT(v.last_checked_at, true)}</div></div>
    </div>
    ${v.upcoming ? "" : talkBox(v.talk, "App đọc tối đa 500 bình luận mà YouTube xếp lên đầu ở mỗi MV, không phải tất cả, và không tính phần trả lời bên dưới từng bình luận.")}
    <h3 class="h3" style="margin:18px 0 8px">Lượt xem tăng mỗi ngày</h3>
    <div class="chart-box sm" id="ytDayBox"><canvas id="ytDay"></canvas></div>
    <div class="chart-empty-static" id="ytDayEmpty" hidden>📈 Đang đếm — sau vài lần cập nhật (mỗi ~15 phút) sẽ có số lượt xem tăng theo ngày.</div>
    <div class="chart-box sm" id="ytTotBox" style="margin-top:12px"><canvas id="ytChart"></canvas></div>
    <h3 class="h3" style="margin:18px 0 10px">Lịch sử ghi nhận</h3>
    <div class="table-wrap"><table><thead><tr><th>Thời gian</th><th class="r">Lượt xem</th><th class="r">Tăng thêm</th><th class="r">Lượt thích</th><th class="r">Bình luận</th></tr></thead><tbody>
      ${hist.map((p, i) => `<tr><td>${fmtFull(p[0])}</td><td class="r num"><b>${fmt(p[1])}</b></td><td class="r num">${i < hist.length - 1 ? `<span class="up">${signed(p[1] - hist[i + 1][1])}</span>` : pts.length > hist.length ? "" : `<span class="faint">lần đầu</span>`}</td><td class="r num">${fmt(at(likePts, p[0]))}</td><td class="r num">${fmt(at(comPts, p[0]))}</td></tr>`).join("")}
    </tbody></table></div>
    <div class="row" style="margin-top:14px">${csvButton("y:" + v.id, "views", "Tải CSV lượt xem")}<a class="btn ghost sm" href="${ytWatch(v.id)}" target="_blank" rel="noopener">Mở trên YouTube</a></div>`);
  placeCloud();
  const days = (d.daily || []).slice(-30);
  if (days.length) {
    barChart($("#ytDay"), days.map(([ts, g, partial]) => ({ name: fmtDate(ts).slice(0, 5), value: g, main: !partial,
      color: "#e50914", note: partial ? " (chưa trọn ngày)" : "" })));
  } else { $("#ytDayBox").hidden = true; $("#ytDayEmpty").hidden = false; }
  if (new Set(pts.map((p) => p[1])).size > 1) lineChart($("#ytChart"), [{ name: "Lượt xem", points: pts.map((p) => [p[0], p[1]]), color: "#e50914", main: true }]);
  else $("#ytTotBox").hidden = true;
}

/* ============================================================ new songs */
// One release at a time (config "upcoming"): a countdown, then its first 15 days on YouTube and Spotify (the campaign).
// Its logo comes as assets/logo-<name>-white.png (dark theme) and -black.png (light theme).
const REGION_VI = (() => { try { return new Intl.DisplayNames(["vi"], { type: "region" }); } catch (e) { return null; } })();
function countryName(code, fallback = "") {
  if (code === "global" || code === "worldwide") return "Toàn cầu";
  try { return (REGION_VI && REGION_VI.of(String(code).toUpperCase())) || fallback || String(code).toUpperCase(); }
  catch (e) { return fallback || String(code).toUpperCase(); }
}
const flagOf = (code) => (/^[a-z]{2}$/i.test(code || "") ? String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1a5 + c.charCodeAt(0))) : "🌐");
// "41 phút", "2 giờ 5 phút", "3 ngày 4 giờ"
function spanVi(sec) {
  if (!isNum(sec)) return "—";
  if (sec < 60) return "chưa tới 1 phút";
  const m = Math.floor(sec / 60), d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
  if (d) return h ? `${d} ngày ${h} giờ` : `${d} ngày`;
  return h ? (mm ? `${h} giờ ${mm} phút` : `${h} giờ`) : `${mm} phút`;
}
const fmtWD = (ts) => (ts ? `${WD[new Date(ts * 1000).getDay()]}, ${fmtDT(ts)}` : "—");
// Release time like on the poster, always in Vietnam time: "20:00 — 03.12.2026"
const VN_TIME = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Ho_Chi_Minh", hourCycle: "h23", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" });
function fmtRelease(ts) {
  const p = Object.fromEntries(VN_TIME.formatToParts(new Date(ts * 1000)).map((x) => [x.type, x.value]));
  return `${p.hour}:${p.minute} — ${p.day}.${p.month}.${p.year}`;
}
// Value of a steadily growing counter at ts, between the two samples around it.
function valueAt(pts, ts) {
  if (!pts.length || ts < pts[0][0] || ts > pts[pts.length - 1][0]) return null;
  const i = pts.findIndex((p) => p[0] >= ts);
  if (i === 0 || pts[i][0] === ts) return pts[i][1];
  const [t0, v0] = pts[i - 1], [t1, v1] = pts[i];
  return v0 + ((v1 - v0) * (ts - t0)) / (t1 - t0);
}
// A premiere starts at 0 views: when counting began within 30 minutes of the release, start the curve there.
function nsSeries(d) {
  const pts = ((d.youtube && d.youtube.points) || []).filter((p) => p[0] >= d.release_at);
  if (pts.length && pts[0][0] > d.release_at && pts[0][0] - d.release_at <= 1800) pts.unshift([d.release_at, 0]);
  return pts;
}
function nsTitle(d) {
  return d.logo
    ? `<h1 class="ns-logo"><img class="logo-dark" src="assets/logo-${esc(d.logo)}-white.png" alt="${esc(d.title)}"><img class="logo-light" src="assets/logo-${esc(d.logo)}-black.png" alt="" aria-hidden="true"></h1>`
    : `<h1 class="display ns-title" data-fit="110" data-min="30"><span class="line">${esc(d.title)}</span></h1>`;
}
// The cyclo covers the last 7 days before the release: the road keeps rolling, the cyclo moves up with the
// clock and reaches the finish line at the release time. Sprite: 4 frames of the wheels turning.
// The road starts at midnight (Vietnam time) 7 days before the release day, so every date on the timeline marks
// the start of that day (00:00) and the last mark is the release itself (e.g. 20:00 03/12).
const ROAD_DAYS = 7, VN_OFFSET = 7 * 3600;
const vnMidnight = (ts) => ts - ((((ts + VN_OFFSET) % 86400) + 86400) % 86400);
const vnDay = (ts) => { const d = new Date((ts + VN_OFFSET) * 1000); return `${pad(d.getUTCDate())}/${pad(d.getUTCMonth() + 1)}`; };
const vnHM = (ts) => { const d = new Date((ts + VN_OFFSET) * 1000); return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`; };
const roadStart = (rel) => vnMidnight(rel - ROAD_DAYS * 86400);
const roadProgress = (rel, t = nowSec()) => Math.max(0, Math.min(1, (t - roadStart(rel)) / (rel - roadStart(rel))));
function nsRace(d, arrived = false) {
  const rel = d.release_at, from = roadStart(rel);
  const days = [];
  for (let ts = from; ts < rel; ts += 86400) days.push(ts);
  // Day marks: every other one is left unlabeled on narrow phones; the release day's own date sits next to the
  // release mark, so phones only show the release mark there.
  const mark = (ts, cls, label) => `<span class="${cls}" style="--x:${((ts - from) / (rel - from)).toFixed(4)}"><b>${label}</b></span>`;
  const ticks = days.map((ts, i) => mark(ts, [i % 2 ? "alt" : "", rel - ts < 86400 ? "rel-day" : ""].join(" ").trim(), vnDay(ts)))
    .concat(mark(rel, "rel", `${vnHM(rel)} ${vnDay(rel)}`));
  return `<div class="ns-raceway${arrived ? " arrived" : ""}" id="nsRace" data-at="${rel}" style="--p:${arrived ? 1 : roadProgress(rel).toFixed(5)}">
    <div class="ns-race">
      <div class="ns-sky"><i></i></div>
      <div class="ns-road"><i class="ns-curb"></i><i class="ns-lane"></i></div>
      <div class="ns-finish"><span>MV "${esc(d.title)}"</span></div>
      <div class="ns-cyclo" role="img" aria-label="Xích lô ${esc(d.title)} ${arrived ? "đã về đích" : "đang lăn bánh về đích"}"><i></i></div>
    </div>
    <div class="ns-ruler">${ticks.join("")}</div>
  </div>`;
}
function nsWait() {
  // Desktop: the shrug sits next to Tùng's arm, just below his shoulder (placed on the photo); phones: under the title.
  // The lines are centred on each other; "STREAM ĐÊ !!" opens Tùng's Spotify.
  const spotify = tungSpotify();
  const shrug = (cls) => `<div class="ns-shrug ${cls}"><span>CÒN CHỪNG NÀO CÓ THÌ ..</span><span class="hl">HÊN XUI 🙃</span>
    <a class="ns-stream" href="${spotify}" target="_blank" rel="noopener" title="Nghe Sơn Tùng M-TP trên Spotify">STREAM ĐÊ !!</a></div>`;
  return `<div class="ns-stage ns-wait">
    <div class="ns-wait-photo"><img class="ns-wait-img" src="assets/newsong-wait.jpg" alt="Sơn Tùng M-TP">${shrug("desk")}</div>
    <div class="ns-wait-text">
      <div class="eyebrow">New Songs</div>
      <h1 class="display ns-wait-title" data-fit="58" data-min="16"><span class="line">CÙNG ĐÓN CHỜ SẢN PHẨM KẾ TIẾP</span><span class="line">CỦA <span class="hl">"TẤM THÂN NHỎ BÉ"</span> NHÉ !!</span></h1>
      ${shrug("mob")}
    </div>
  </div>`;
}
// Not counted yet: "N/A"; explanations go underneath in small grey text, and every table says where its numbers come from.
const NA = "N/A";
const na = (n, f = fmt) => (isNum(n) ? f(n) : NA);
// The daily global chart: kworb's 500 most viewed music videos worldwide in the past 24 hours (made a few times a
// day). YouTube's own daily chart only opens in a browser (reCAPTCHA): linked for checking by hand.
const KW_DAILY_URL = "https://kworb.net/youtube/";
// Music videos trending worldwide: kworb adds up every country's YouTube trending list.
const KW_WORLD_URL = "https://kworb.net/youtube/trending.html";
const YT_DAILY_URL = "https://charts.youtube.com/charts/TopVideos/global/daily";
const YT_WORD = `<span class="c-yt">YouTube</span>`, SP_WORD = `<span class="c-sp">Spotify</span>`;
const AM_WORD = `<span class="c-am">Apple Music</span>`;
const nsNotes = (items) => `<div class="ns-notes">${bulletList(items)}</div>`;
const nsEmpty = (note) => `<div class="ns-empty"><b>${NA}</b><span>${note}</span></div>`;
// How often the app reads kworb's trending ranks and 24-hour chart: every 5 minutes in the release's first 24 hours.
const nsKworbPace = (d, later) => (Date.now() / 1000 < d.release_at + 86400 ? "mỗi 5 phút (24 giờ đầu)" : later);
// When kworb made the trending lists (else when the app last read them).
const nsTrendTime = (tr, at) => (tr.at ? `kworb cập nhật ${fmtDT(tr.at)}` : `kiểm tra ${fmtDT(at)}`);
// "Nguồn: …" under a table: [name, url, what it gives] or plain text.
const nsSrc = (parts) => `<div class="src ns-src">Nguồn: ${parts.filter(Boolean).map((p) => (typeof p === "string" ? p
  : `<a href="${esc(p[1])}" target="_blank" rel="noopener">${esc(p[0])} ↗</a>${p[2] ? ` (${p[2]})` : ""}`)).join(" · ")}</div>`;
const YT_CHANNEL = "https://www.youtube.com/@Sontungmtp";
// One metric box: the same boxes before and after the release, "N/A" until there is a number.
const nsKpi = (label, value, note = "", { red = false, faint = true, id = "" } = {}) =>
  `<div ${id ? `id="${id}" ` : ""}class="card ${red ? "card-red " : ""}kpi"><small>${label}</small><div class="v num">${value}</div><div class="d${faint ? " faint" : ""}">${note}</div></div>`;
const nsMarkList = (d, kind) => (d.marks && d.marks[kind]) || [];
const tungSpotify = () => spotifyArtist((S.state && S.state.main && S.state.main.id) || "5dfZ5uSmzR7VQK0udbAVpf");
function nsCountdown(d) {
  return `<div class="ns-head">
      <div class="eyebrow">New Songs · Sắp ra mắt</div>
      ${nsTitle(d)}
      <div class="ns-cd num" id="nsCountdown" data-at="${d.release_at}"></div>
      <p class="ns-when">Ra mắt lúc <b>${fmtRelease(d.release_at)}</b> (giờ Việt Nam)</p>
    </div>
    ${nsRace(d)}
    <div class="grid g3">
      ${card(`🎬 ${YT_WORD}`, `<p class="ns-status muted">Coming soon.</p>`)}
      ${card(`🎧 ${SP_WORD}`, `<p class="ns-status muted">Coming soon.</p>`)}
      ${card(`🎵 ${AM_WORD}`, `<p class="ns-status muted">Coming soon.</p>`)}
    </div>
    <div class="section"><h2 class="h3 ns-sec c-yt">YouTube</h2>${nsYoutube(d)}</div>
    <div class="section"><h2 class="h3 ns-sec c-sp">Spotify</h2>${nsSpotify(d)}</div>
    <div class="section"><h2 class="h3 ns-sec c-am">Apple Music</h2>${nsApple(d)}</div>`;
}
// People watching the premiere at the same time (counted every 10 seconds while it runs): the peak.
function nsPremiere(y) {
  const p = (y && y.premiere) || {}, id = { id: "nsPeakKpi" };
  if (isNum(p.peak)) return nsKpi("Peak công chiếu", fmt(p.peak), `người xem cùng lúc · ${p.peak_note ? esc(p.peak_note) : fmtDT(p.peak_at, true)}${p.status === "live" ? " · đang công chiếu" : ""}`, id);
  return nsKpi("Peak công chiếu", NA, p.status === "none" ? "MV ra mắt không qua công chiếu"
    : p.status === "missed" ? "Không đếm được lúc công chiếu"
    : isNum(p.waiting) ? `<b class="num">${fmt(p.waiting)}</b> người đang chờ · ${fmtDT(p.waiting_at)}`
    : "Người xem cùng lúc cao nhất khi MV công chiếu", id);
}
// The views charts: always drawn — empty frames (N/A) until the MV is out, then filled in (afterNewSong).
// On phones each chart keeps a readable width and scrolls sideways instead of squeezing its labels.
const nsChart = (id, cls, min) => `<div class="chart-scroll"><div class="chart-box ${cls}" style="--chart-min:${min}px"><canvas id="${id}"></canvas></div></div>
    <div class="chart-hint">↔ Kéo ngang để xem hết</div>`;
const nsViewsCard = (d, watch, updated = "") => `<div class="card" style="margin-top:18px">
    <h3 class="card-title">Lượt xem từ lúc ra mắt${updated ? ` <span class="faint">cập nhật ${updated}</span>` : ""}</h3>
    ${nsChart("nsViews", "", 760)}
    <h3 class="card-title" style="margin-top:22px">Lượt xem mỗi giờ · 24 giờ đầu</h3>
    ${nsChart("nsHours", "sm", 1240)}
    <h3 class="card-title" style="margin-top:22px">Lượt xem mỗi 24 giờ · ${d.days || 15} ngày đầu</h3>
    ${nsChart("nsDays", "sm", 1000)}
    ${nsSrc([["YouTube", watch, "app tự đếm lượt xem"]])}
  </div>`;
// Live on YouTube, side by side: views jumping every 2–3 seconds (Livecounts.io's official embed, from the release on)
// and the premiere's waiting room, then the people watching it at the same time (counted by the app).
function nsLiveRow(d, v) {
  if (!v) return "";
  const y = d.youtube || {}, p = y.premiere || {}, rel = d.release_at, on = nowSec() >= rel;
  const lcPage = `https://livecounts.io/youtube-live-view-counter/${encodeURIComponent(v.id)}`;
  const counter = on ? `<div class="lc-frame" data-keep="lcv:${esc(v.id)}"><span class="lc-wait">Đang tải…</span><iframe src="https://livecounts.io/embed/youtube-live-view-counter/${encodeURIComponent(v.id)}" title="Lượt xem trực tiếp — Livecounts.io" scrolling="no" loading="lazy" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"></iframe></div>`
    : `<div class="ns-lc-off"><b>${NA}</b><span>Bộ đếm bật lúc <b>${fmtDT(rel)}</b>, khi MV công chiếu</span></div>`;
  const live = p.status === "live", after = ["over", "missed", "none"].includes(p.status);
  const head = live ? ["Người xem cùng lúc", p.now, p.now_at] : after ? ["Peak công chiếu", p.peak, p.peak_at] : ["Người đang chờ công chiếu", p.waiting, p.waiting_at];
  // Before the premiere new counts reach this card with the website (~15 minutes); from 25 minutes before it they
  // come live, a second after the app reads YouTube (liveOpen) — the website itself also every ~3–6 minutes.
  const t = nowSec(), lead = fmtDT(rel - 1500).slice(0, 5), day = fmtDate(rel).slice(0, 5);
  const every = after || t >= rel - 1500 ? "" : "~15 phút/lần";
  return `<div class="grid g2" style="margin-top:18px">
      <div class="card card-red live-subs ns-lc">
        <h3 class="card-title"><i class="live-dot"></i>Lượt xem trực tiếp <span class="faint">nhảy số mỗi 2–3 giây</span></h3>
        <div class="ls-row">${counter}</div>
        ${nsNotes([`Lượt xem công khai trên YouTube, do <a href="${lcPage}" target="_blank" rel="noopener">Livecounts.io ↗</a> đọc liên tục — để xem số chạy trực tiếp.`,
          "YouTube đôi lúc tạm dừng bộ đếm để kiểm tra lượt xem: số đứng yên rồi nhảy vọt.",
          "Ô “Lượt xem” và các mốc là số app tự đếm trên trang video (mỗi phút trong 6 giờ đầu)."])}
      </div>
      <div class="card ns-prem" id="nsPrem">
        <h3 class="card-title">🎬 Phòng chờ &amp; công chiếu <span class="faint ns-prem-at">${head[2] ? `cập nhật ${fmtDT(head[2], true)}${every ? ` · ${every}` : ""}` : ""}</span></h3>
        <div class="ns-prem-now"><b class="num">${na(head[1])}</b><span>${head[0]}</span></div>
        <div class="ns-prem-peak faint">${live && isNum(p.peak) ? `Peak <b class="num">${fmt(p.peak)}</b> người xem cùng lúc · ${fmtDT(p.peak_at, true)}` : after && p.peak_note ? esc(p.peak_note) : ""}</div>
        <div class="chart-box sm"><canvas id="nsPremiereChart"></canvas></div>
        ${nsNotes([`Từ ${lead} ngày ${day} số ở ô này chạy <b>trực tiếp</b>: app đọc YouTube đúng nhịp trang YouTube tự cập nhật — người đang chờ ~30 giây/lần, người xem cùng lúc ~5 giây/lần — và gửi ngay tới trang này (~1 giây sau). Trước đó: ~15 phút/lần.`,
          "Người đang chờ: số người trong phòng chờ công chiếu trên YouTube. Người xem cùng lúc: số người xem cùng lúc khi MV công chiếu; peak là số cao nhất.",
          "Số trực tiếp có chữ ký số của app: trang chỉ hiện số đúng do app gửi."])}
        ${nsSrc([["YouTube", ytWatch(v.id), "trang chờ công chiếu"]])}
      </div>
    </div>`;
}
// Spotify: the same 8 boxes before and after the release. Spotify mostly tells its story in the first 7 days
// (Peak 24h, best rank, streams), then the milestones go on until the campaign ends (day 15).
function nsSpotifyKpis(d, sp) {
  const t = sp && sp.track, ch = sp && sp.charts, wk = sp && sp.week, p7 = sp && sp.plays_7d;
  // Spotify shows a new song's plays as 0 until its first public count (its daily update, usually 2–6 a.m.).
  const pub = !!(t && t.playcount > 0), SP_WHEN = "Spotify cập nhật 1 lần/ngày, thường 2–6 giờ sáng";
  const next = nsMarkList(d, "spotify").find((m) => m > ((t && t.playcount) || 0));
  const vn = ch && (ch.countries || []).find((r) => r.code === "vn");
  const dm = (iso) => isoDate(iso).slice(0, 5);
  const weekDone = wk && ch && ch.date >= wk.to;
  return `<div class="grid g4">
      ${nsKpi("Stream trên Spotify", pub ? fmt(t.playcount) : NA, pub ? `Spotify cập nhật ${fmtDT(t.last_change_at || t.last_checked_at)}` : t ? `Spotify chưa công bố số công khai · ${SP_WHEN}` : "Spotify cập nhật ~1 lần/ngày", { red: true })}
      ${nsKpi("Tăng lần gần nhất", t && isNum(t.last_delta) ? signed(t.last_delta) : NA, t && isNum(t.last_delta) ? `Spotify cập nhật ${fmtDT(t.last_delta_at)}` : `Chờ Spotify cập nhật (${SP_WHEN})`)}
      ${nsKpi("Mốc kế tiếp", na(next), pub && isNum(next) ? `còn <b class="num">${fmt(next - t.playcount)}</b> stream` : "Mốc đầu tiên sau khi ra mắt", { faint: !pub })}
      ${nsKpi("BXH Spotify Việt Nam", vn ? `#${vn.pos}` : NA, vn ? `ngày ${isoDate(ch.date)} · cao nhất #${vn.peak_pos}` : ch ? "Chưa vào Top 200 Việt Nam" : "Top 200 hằng ngày")}
      ${nsKpi("Stream 7 ngày đầu", p7 ? fmt(p7.plays) : NA, p7 ? `Spotify hiện số lúc ${fmtDT(p7.at)}` : `Có số sau ${fmtDT(d.release_at + 7 * 86400)}`)}
      ${nsKpi("Peak 24h · 7 ngày đầu", wk ? fmt(wk.peak.streams) : NA, wk ? `ngày ${isoDate(wk.peak.date)} · hạng #${wk.peak.pos}` : "Ngày nhiều stream nhất tại Việt Nam")}
      ${nsKpi("Peak BXH · 7 ngày đầu", wk ? `#${wk.best.pos}` : NA, wk ? `hạng cao nhất, ngày ${isoDate(wk.best.date)} · ${fmt(wk.best.streams)} stream` : "Hạng cao nhất BXH Spotify Việt Nam")}
      ${nsKpi("Stream VN · 7 ngày đầu", wk ? fmt(wk.streams) : NA, wk ? (weekDone ? `BXH ngày ${dm(wk.from)} – ${dm(wk.to)}` : `${wk.days} ngày BXH, tới ${isoDate(wk.last)}`) : "Cộng 7 ngày BXH Spotify Việt Nam")}
    </div>`;
}
// "≈": the mark was passed between two counts more than 2 minutes apart; "≤": before the first count.
const nsAfter = (m) => `${m.upper ? "≤ " : m.within > 120 ? "≈ " : ""}${spanVi(m.after)}`;
function nsMarks(list, current, marks, unit, { spotify = false } = {}) {
  const next = (marks || []).find((m) => m > (current || 0));
  const rows = (list || []).map((m) => `<tr>
      <td class="num"><b>${fmt(m.mark)}</b></td>
      <td>${spotify ? fmtWD(m.seen) : `${m.upper ? "trước " : ""}${fmtWD(m.at)}`}</td>
      <td class="r num"><b class="red">${spotify ? spanVi(m.seen - m.at + m.after) : nsAfter(m)}</b></td></tr>`);
  if (isNum(next)) rows.push(`<tr class="ns-next"><td class="num">${fmt(next)}</td><td class="faint">còn <b class="num">${fmt(next - (current || 0))}</b> ${unit}</td><td class="r"><b>${NA}</b></td></tr>`);
  return `<div class="table-wrap"><table><thead><tr><th>Mốc</th><th>${spotify ? "Spotify hiện số lúc" : "Đạt lúc"}</th><th class="r">Sau khi ra mắt</th></tr></thead>
    <tbody>${rows.join("")}</tbody></table></div>`;
}
function nsTrendList(rows) {
  if (!rows.length) return nsEmpty("Chưa có trong danh sách thịnh hành của quốc gia nào.");
  const name = (r) => countryName(r.code, r.country);
  return `<ol class="ns-trend">${rows.slice()
    .sort((a, b) => (b.code === "vn") - (a.code === "vn") || a.pos - b.pos || name(a).localeCompare(name(b), "vi"))
    .map((r) => `<li class="${r.code === "vn" ? "vn" : ""}"><b class="ns-pos num">#${r.pos}</b><span class="ns-flag">${flagOf(r.code)}</span><span>${esc(name(r))}</span></li>`).join("")}</ol>`;
}
// Before the numbers exist (countdown, or the MV / song not found yet): the same boxes and tables, all N/A.
const nsTodoRows = (marks) => marks.map((m) => `<tr><td class="num"><b>${fmt(m)}</b></td><td><b>${NA}</b></td><td class="r"><b>${NA}</b></td></tr>`).join("");
function nsYoutubeTodo(d) {
  const y = d.youtube, v = y && y.video; // the premiere may already be scheduled
  const marks = nsMarkList(d, "youtube").slice(0, 5);
  const watch = v ? ytWatch(v.id) : YT_CHANNEL;
  const vn = `<ol class="ns-trend"><li class="vn"><b class="ns-pos num">${NA}</b><span class="ns-flag">${flagOf("vn")}</span><span>${esc(countryName("vn"))}</span></li></ol>`;
  return `${v ? `<div class="ns-video">
      ${v.thumb ? `<a class="ns-thumb" href="${watch}" target="_blank" rel="noopener"><img src="${esc(v.thumb)}" alt="" loading="lazy"></a>` : ""}
      <div><b class="ns-vtitle">${esc(v.title)}</b><div class="muted">Premiere đã lên lịch trên kênh YouTube</div>
      <a class="src-link" href="${watch}" target="_blank" rel="noopener">Mở trang chờ ↗</a></div>
    </div>` : ""}
    <div class="grid ns-kpis">
      ${nsKpi("Lượt xem", NA, `Trong 1 giờ qua: ${NA}`, { red: true })}
      ${nsKpi("Lượt thích", na(v && v.likes), v && isNum(v.likes) ? "Trên trang chờ công chiếu · số chính xác" : `Tỉ lệ người xem bấm thích: ${NA}`)}
      ${nsKpi("Bình luận", NA, "Số đầy đủ, không làm tròn")}
      ${nsKpi("Mốc kế tiếp", na(marks[0]), "Mốc đầu tiên sau khi ra mắt")}
      ${nsPremiere(y)}
      ${nsKpi("Lượt xem 24 giờ đầu", NA, `Có số lúc ${fmtDT(d.release_at + 86400)}`)}
      ${nsKpi("Thịnh hành Việt Nam", NA, "kworb.net · 24 giờ đầu: app kiểm tra mỗi 5 phút")}
      ${nsKpi("Thịnh hành toàn cầu", NA, "kworb.net · 24 giờ đầu: app kiểm tra mỗi 5 phút")}
      ${nsKpi("Most viewed 24 giờ · toàn cầu", NA, "Top 500 MV toàn cầu · lượt xem 24 giờ qua")}
    </div>
    ${nsSrc([["YouTube", watch, "lượt xem, lượt thích, bình luận, người xem công chiếu"], ["kworb.net", "https://kworb.net/youtube/trending/vn.html", "thịnh hành"],
      ["kworb.net", KW_WORLD_URL, "thịnh hành toàn cầu"], ["kworb.net", KW_DAILY_URL, "most viewed 24 giờ toàn cầu"], ["YouTube Charts", YT_DAILY_URL, "BXH chính thức hằng ngày"]])}
    ${nsLiveRow(d, v)}
    <div class="grid g2" style="margin-top:18px">
      ${card(`🏁 Các mốc lượt xem <span class="faint">tính từ ${fmtDT(d.release_at)}</span>`, `<div class="table-wrap"><table><thead><tr><th>Mốc</th><th>Đạt lúc</th><th class="r">Sau khi ra mắt</th></tr></thead>
        <tbody>${nsTodoRows(marks)}</tbody></table></div>`
        + nsSrc([["YouTube", watch, "app tự đếm lượt xem: mỗi phút trong 6 giờ đầu, sau đó ~15 phút/lần"]]))}
      ${card(`🔥 Thịnh hành ${YT_WORD}`, `<div class="ns-trends"><div><h4>Tất cả video</h4>${vn}</div><div><h4>Âm nhạc</h4>${vn}</div></div>`
        + nsNotes(["Các quốc gia khác hiện ở đây khi MV vào danh sách thịnh hành của nước đó."])
        + nsSrc([["kworb.net", "https://kworb.net/youtube/trending/vn.html", "danh sách thịnh hành YouTube của từng quốc gia"]]))}
    </div>
    ${nsViewsCard(d, watch)}`;
}
function nsSpotifyTodo(d) {
  const marks = nsMarkList(d, "spotify").slice(0, 5);
  const artist = tungSpotify();
  const row = (code, cls = "") => `<tr class="${cls}"><td class="ns-country"><span class="ns-flag">${flagOf(code)}</span> ${esc(countryName(code))}</td><td class="r num"><b>${NA}</b></td><td class="r num">${NA}</td><td class="r num">${NA}</td></tr>`;
  return `${nsSpotifyKpis(d, null)}
    ${nsSrc([["Spotify", artist, "số stream"], ["kworb.net", "https://kworb.net/spotify/country/vn_daily.html", "BXH Spotify Việt Nam hằng ngày: hạng, stream mỗi ngày"]])}
    <div class="grid g2" style="margin-top:18px">
      ${card(`🏁 Các mốc stream <span class="faint">tính từ ${fmtDT(d.release_at)}</span>`, `<div class="table-wrap"><table><thead><tr><th>Mốc</th><th>Spotify hiện số lúc</th><th class="r">Sau khi ra mắt</th></tr></thead>
        <tbody>${nsTodoRows(marks)}</tbody></table></div>`
        + nsSrc([["Spotify", artist, "số stream Spotify hiển thị, cập nhật ~1 lần/ngày"]]))}
      ${card(`🌏 BXH ${SP_WORD} hằng ngày`, `<div class="table-wrap ns-charts"><table><thead><tr><th>Quốc gia</th><th class="r">Hạng</th><th class="r">Stream trong ngày</th><th class="r">Hạng cao nhất</th></tr></thead>
        <tbody>${row("vn", "ns-vn")}${row("global")}</tbody></table></div>`
        + nsNotes(["Các quốc gia khác hiện ở đây khi bài vào BXH Spotify hằng ngày của nước đó."])
        + nsSrc([["Spotify Charts", "https://charts.spotify.com/", "Top 200 hằng ngày của từng quốc gia"], ["kworb.net", "https://kworb.net/spotify/country/vn_daily.html"]]))}
    </div>`;
}
function nsYoutube(d) {
  const y = d.youtube;
  if (!y || !y.video || y.video.upcoming || !isNum(y.video.views)) return nsYoutubeTodo(d);
  const v = y.video, st = y.stats || null, tr = y.trending, yc = y.chart, yw = y.world;
  const marks = nsMarkList(d, "youtube");
  const next = marks.find((m) => m > v.views);
  const f24 = y.first24h;
  const vn = tr && (tr.overall || []).concat(tr.music || []).filter((r) => r.code === "vn").sort((a, b) => a.pos - b.pos)[0];
  const watch = ytWatch(v.id), kwVideo = `https://kworb.net/youtube/video/${v.id}.html`, kwTrend = `https://kworb.net/youtube/trending/video/${v.id}.html`;
  const chartNote = yc ? [
    yc.pos ? `Top ${yc.size} · ${fmt(yc.views)} lượt xem 24 giờ qua` : `Chưa vào Top ${yc.size} MV toàn cầu 24 giờ qua`,
    yc.best && yc.best !== yc.pos ? `cao nhất #${yc.best}` : "",
    yc.at ? `kworb cập nhật ${fmtDT(yc.at)}` : "",
  ].filter(Boolean).join(" · ") : "Top 500 MV toàn cầu · lượt xem 24 giờ qua";
  const worldNote = yw ? [
    yw.pos ? `thịnh hành ở ${yw.countries} quốc gia` : `Chưa vào Top ${yw.size} MV thịnh hành toàn cầu`,
    yw.best && yw.best !== yw.pos ? `cao nhất #${yw.best}` : "",
    yw.at ? `kworb cập nhật ${fmtDT(yw.at)}` : "",
  ].filter(Boolean).join(" · ") : "Đang chờ kworb.net";
  return `<div class="ns-video">
      ${v.thumb ? `<a class="ns-thumb" href="${watch}" target="_blank" rel="noopener"><img src="${esc(v.thumb)}" alt="" loading="lazy"></a>` : ""}
      <div><b class="ns-vtitle">${esc(v.title)}</b><div class="muted">Cập nhật lần cuối: <b>${fmtDT(v.last_checked_at, true)}</b></div>
      <a class="src-link" href="${watch}" target="_blank" rel="noopener">Xem trên YouTube ↗</a></div>
    </div>
    <div class="grid ns-kpis">
      <div class="card card-red kpi"><small>Lượt xem</small><div class="v num">${fmt(v.views)}</div><div class="d">${isNum(y.gain_1h) ? `<span class="up">${signed(y.gain_1h)}</span> <span class="faint">trong 1 giờ qua</span>` : `<span class="faint">Trong 1 giờ qua: ${NA}</span>`}</div></div>
      <div class="card kpi"><small>Lượt thích</small><div class="v num">${na(v.likes)}</div><div class="d faint">${isNum(v.likes) && v.views ? `${pct(v.likes / v.views, 2)} người xem bấm thích` : ""}</div></div>
      <div class="card kpi"><small>Bình luận</small><div class="v num">${isNum(v.comments) ? ytComments(v) : NA}</div><div class="d faint">${!isNum(v.comments) ? "" : v.comments_exact ? "Số chính xác" : "Tạm hiện số làm tròn trên trang video"}</div></div>
      <div class="card kpi"><small>Mốc kế tiếp</small><div class="v num">${na(next)}</div><div class="d">${isNum(next) ? `còn <b class="num">${fmt(next - v.views)}</b> lượt xem` : ""}</div></div>
      ${nsPremiere(y)}
      <div class="card kpi"><small>Lượt xem 24 giờ đầu</small><div class="v num">${f24 ? `${f24.within > 120 ? "≈ " : ""}${fmt(f24.views)}` : NA}</div><div class="d faint">${f24 ? `tới ${fmtDT(d.release_at + 86400)}` : `Có số lúc ${fmtDT(d.release_at + 86400)}`}</div></div>
      <div class="card kpi"><small>Thịnh hành Việt Nam</small><div class="v num">${vn ? `#${vn.pos}` : NA}</div><div class="d faint">${tr ? `${vn ? "" : "Chưa vào danh sách · "}${nsTrendTime(tr, y.trending_at)}` : "Đang chờ kworb.net"}</div></div>
      <div class="card kpi"${yw && yw.top ? ` title="${esc(yw.top)}"` : ""}><small>Thịnh hành toàn cầu</small><div class="v num">${yw && yw.pos ? `#${yw.pos}` : NA}</div><div class="d faint">${worldNote}</div></div>
      <div class="card kpi"><small>Most viewed 24 giờ · toàn cầu</small><div class="v num">${yc && yc.pos ? `#${yc.pos}` : NA}</div><div class="d faint">${chartNote}</div></div>
    </div>
    ${nsSrc([["YouTube", watch, "lượt xem, lượt thích, bình luận, người xem công chiếu"], ["kworb.net", kwTrend, "thịnh hành"], ["kworb.net", kwVideo, "BXH"],
      ["kworb.net", KW_WORLD_URL, "thịnh hành toàn cầu"], ["kworb.net", KW_DAILY_URL, "most viewed 24 giờ toàn cầu"], ["YouTube Charts", YT_DAILY_URL, "BXH chính thức hằng ngày"]])}
    ${nsLiveRow(d, v)}
    <div class="grid g2" style="margin-top:18px">
      ${card(`🏁 Các mốc lượt xem <span class="faint">tính từ ${fmtDT(d.release_at)}</span>`, nsMarks(y.milestones, v.views, marks, "lượt xem")
        + nsSrc([["YouTube", watch, "app tự đếm lượt xem: mỗi phút trong 6 giờ đầu, sau đó ~15 phút/lần"]]))}
      ${card(`🔥 Thịnh hành ${YT_WORD} <span class="faint">${tr ? nsTrendTime(tr, y.trending_at) : ""}</span>`, (tr
        ? `<div class="ns-trends"><div><h4>Tất cả video</h4>${nsTrendList(tr.overall || [])}</div><div><h4>Âm nhạc</h4>${nsTrendList(tr.music || [])}</div></div>`
        : nsEmpty(`Đang chờ kworb.net cập nhật (app kiểm tra ${nsKworbPace(d, "mỗi giờ")}).`))
        + nsSrc([["kworb.net", kwTrend, `danh sách thịnh hành YouTube của từng quốc gia · app kiểm tra ${nsKworbPace(d, "mỗi giờ")}${tr ? ` · lần cuối ${fmtDT(y.trending_at)}` : ""}`]]))}
    </div>
    ${nsViewsCard(d, watch, fmtDT(v.last_checked_at))}`;
}
function nsSpotify(d) {
  const sp = d.spotify;
  if (!sp || !sp.track) return nsSpotifyTodo(d);
  const t = sp.track, ch = sp.charts;
  const marks = nsMarkList(d, "spotify");
  const rows = ch ? ch.countries.slice().sort((a, b) => (b.code === "vn") - (a.code === "vn") || a.pos - b.pos) : [];
  const kwTrack = `https://kworb.net/spotify/track/${t.id}.html`;
  return `${nsSpotifyKpis(d, sp)}
    ${nsSrc([["Spotify", spotifyTrack(t.id), "số stream"], ["kworb.net", kwTrack, "BXH Spotify Việt Nam hằng ngày: hạng, stream mỗi ngày"]])}
    <div class="grid g2" style="margin-top:18px">
      ${card(`🏁 Các mốc stream <span class="faint">tính từ ${fmtDT(d.release_at)}</span>`, nsMarks(sp.milestones, t.playcount, marks, "stream", { spotify: true })
        + nsSrc([["Spotify", spotifyTrack(t.id), "số stream Spotify hiển thị, cập nhật ~1 lần/ngày"]]))}
      ${card(`🌏 BXH ${SP_WORD} hằng ngày <span class="faint">${ch && ch.date ? `ngày ${isoDate(ch.date)}` : ""}</span>`, (rows.length
        ? `<div class="table-wrap ns-charts"><table><thead><tr><th>Quốc gia</th><th class="r">Hạng</th><th class="r">Stream trong ngày</th><th class="r">Hạng cao nhất</th></tr></thead><tbody>
          ${rows.map((r) => `<tr class="${r.code === "vn" ? "ns-vn" : ""}"><td class="ns-country"><span class="ns-flag">${flagOf(r.code)}</span> ${esc(countryName(r.code))}</td><td class="r num"><b>#${r.pos}</b></td><td class="r num">${na(r.streams)}</td><td class="r num">${isNum(r.peak_pos) ? `#${r.peak_pos}` : NA}${isNum(r.peak_streams) ? `<div class="faint" style="font-size:12px">${fmt(r.peak_streams)} stream</div>` : ""}</td></tr>`).join("")}
        </tbody></table></div>`
        : nsEmpty(ch ? "Chưa vào bảng xếp hạng Spotify hằng ngày của quốc gia nào." : "Đang chờ kworb.net cập nhật (app kiểm tra mỗi 3 giờ)."))
        + nsSrc([["Spotify Charts", "https://charts.spotify.com/", "Top 200 hằng ngày của từng quốc gia"], ["kworb.net", kwTrack]]))}
    </div>`;
}
function nsLive(d) {
  return `<div class="ns-head">
      <div class="eyebrow"><i class="live-dot"></i>New Songs · Đang theo dõi</div>
      ${nsTitle(d)}
      <p class="ns-when">Ra mắt lúc <b>${fmtRelease(d.release_at)}</b> (giờ Việt Nam)<br>Đã ra mắt được <b class="num" id="nsSince" data-at="${d.release_at}"></b></p>
    </div>
    ${nsRace(d, true)}
    <div class="section"><h2 class="h3 ns-sec c-yt">YouTube</h2>${nsYoutube(d)}</div>
    <div class="section"><h2 class="h3 ns-sec c-sp">Spotify</h2>${nsSpotify(d)}</div>
    <div class="section"><h2 class="h3 ns-sec c-am">Apple Music</h2>${nsApple(d)}</div>
    ${methodNote("Cách tính:", [
      "Lượt xem, lượt thích, bình luận lấy trực tiếp từ trang video trên YouTube — số đầy đủ, không làm tròn.",
      "6 giờ đầu sau khi ra mắt: app đếm lượt xem <b>mỗi phút</b> để biết chính xác mất bao lâu đạt từng mốc. Sau đó đếm ~15 phút/lần.",
      "Trang web cập nhật số mới ~15 phút/lần.",
      ["Thời điểm đạt mốc lượt xem:", [
        "nội suy giữa 2 lần đếm ngay trước và ngay sau mốc",
        "<b>≈</b>: 2 lần đếm đó cách nhau hơn 2 phút",
        "<b>≤</b>: đã vượt mốc trước lần đếm đầu tiên",
      ]],
      "Lượt xem mỗi giờ / mỗi 24 giờ: tính từ đúng giờ ra mắt, nội suy giữa các lần đếm.",
      "Peak công chiếu: số người xem cùng lúc cao nhất khi MV công chiếu (Premiere) trên YouTube — app đếm <b>mỗi 5 giây</b> trong lúc công chiếu.",
      "Thịnh hành YouTube (từng quốc gia) lấy từ <b>kworb.net</b>. kworb tự cập nhật vài lần mỗi ngày (giờ không cố định); app kiểm tra <b>mỗi 5 phút trong 24 giờ đầu</b> sau khi ra mắt (thứ hạng đổi là lên web ngay), sau đó mỗi giờ.",
      "Thịnh hành toàn cầu: hạng của MV trong danh sách <b>MV thịnh hành toàn thế giới</b> của kworb.net (gộp danh sách thịnh hành YouTube của từng quốc gia; kèm số quốc gia MV đang thịnh hành), kworb làm lại ~30 phút/lần; app kiểm tra mỗi 5 phút trong 24 giờ đầu, sau đó mỗi giờ.",
      "Most viewed 24 giờ (toàn cầu): hạng của MV trong <b>500 MV được xem nhiều nhất thế giới 24 giờ qua</b> (kworb.net làm lại nhiều lần mỗi ngày; app kiểm tra mỗi 5 phút trong 24 giờ đầu, sau đó mỗi 3 giờ), kèm hạng cao nhất. BXH chính thức hằng ngày của YouTube Charts chỉ mở được bằng trình duyệt (YouTube chặn đọc tự động bằng reCAPTCHA) — có link trong phần Nguồn.",
      "Spotify chỉ cập nhật số stream ~1 lần/ngày, nên mốc stream (mỗi 1.000.000) tính theo lúc Spotify hiện số mới.",
      ["Spotify 7 ngày đầu:", [
        "<b>Stream 7 ngày đầu</b>: số stream Spotify hiện lần đầu sau đủ 7 ngày kể từ giờ ra mắt",
        "<b>Peak 24h</b> (ngày nhiều stream nhất), <b>Peak BXH</b> (hạng cao nhất), <b>Stream VN</b>: 7 ngày BXH Spotify Việt Nam hằng ngày, tính từ ngày ra mắt",
      ]],
      "BXH Spotify từng quốc gia: bảng Top 200 hằng ngày của Spotify, lấy qua <b>kworb.net</b> (app kiểm tra mỗi 3 giờ).",
      "Apple Music không công khai số lượt nghe: theo dõi thứ hạng BXH Top Songs hằng ngày ở 18 quốc gia, lấy qua <b>kworb.net</b> (app kiểm tra mỗi 3 giờ).",
      "<b>N/A</b>: chưa có số liệu.",
      `Tab theo dõi bài mới trong <b>${d.days || 15} ngày đầu</b> kể từ khi ra mắt; sau đó bài được theo dõi như mọi bài khác (tab Bài hát, YouTube), còn số liệu ${d.days || 15} ngày đầu được giữ lại ở phần <b>Tổng kết</b>.`,
    ])}`;
}
async function pageNewSong() {
  const d = await api("/api/newsong");
  S.nsData = d;
  // Release time reached before the next data update: switch to the "released" layout right away.
  const state = d.state === "countdown" && nowSec() >= d.release_at ? "live" : d.state;
  const body = state === "countdown" ? nsCountdown(d) : state === "live" ? nsLive(d) : nsWait();
  return `<section class="page ns-page ns-${state}">
    ${body}
    ${recapHtml(d)}
    <figure class="ns-stage ns-end" aria-hidden="true"><img src="assets/newsong-end.jpg" alt="" loading="lazy"></figure>
  </section>`;
}
/* ------------------------------------------------ recaps: the first 15 days of every release */
// Kept by the app when a song's 15 days end (tracker/recap.py), so the next release never erases them. Each song is a
// closed box that opens its numbers; with two songs or more, ticking at least two compares them, like the Bài hát and
// YouTube tabs. #/tong-ket opens the newest song's box, #/tong-ket/<song> that song's.
const recapsOf = (d) => (d && d.recaps) || [];
const recapNow = (d) => recapsOf(d).find((r) => r.release_at === S.recap); // the song whose box is open, if any
const isoDM = (iso) => iso.split("-").slice(1).reverse().join("/");
const recapTrend = (r) => { const t = ((r.youtube || {}).trending || {}); return Object.entries(t.overall || {}).map(([code, pos]) => ({ code: amCode(code), pos })); };
const recapVnTrend = (r) => (recapTrend(r).find((t) => t.code === "vn") || {}).pos;
const rankText = (n) => (isNum(n) ? `#${n}` : NA);
// [label, value of a recap, text, true when a smaller number is better]
const RECAP_ROWS = [
  ["Lượt xem YouTube 15&nbsp;ngày&nbsp;đầu", (r) => r.youtube?.views, fmt],
  ["Lượt xem 1 giờ đầu", (r) => r.youtube?.first_hour, fmt],
  ["Lượt xem 24 giờ đầu", (r) => r.youtube?.first24h, fmt],
  ["Lượt xem 7 ngày đầu", (r) => r.youtube?.first7d, fmt],
  ["Peak công chiếu", (r) => r.youtube?.premiere?.peak, fmt],
  ["Lượt thích", (r) => r.youtube?.likes, fmt],
  ["Bình luận", (r) => r.youtube?.comments, fmt],
  ["Thời gian đạt 1 triệu lượt xem", (r) => r.youtube?.milestones.find((m) => m.mark === 1e6)?.after, spanVi, true],
  ["Thời gian đạt 10 triệu lượt xem", (r) => r.youtube?.milestones.find((m) => m.mark === 1e7)?.after, spanVi, true],
  ["Thịnh hành YouTube Việt Nam", recapVnTrend, rankText, true],
  ["Stream Spotify 15&nbsp;ngày&nbsp;đầu", (r) => r.spotify?.plays?.plays, fmt],
  ["Stream Spotify 7&nbsp;ngày&nbsp;đầu", (r) => r.spotify?.plays_7d?.plays, fmt],
  ["Hạng cao nhất Spotify Việt Nam", (r) => r.spotify?.vn?.best.pos, rankText, true],
  ["Hạng cao nhất Apple Music Việt Nam", (r) => r.apple?.vn?.best.pos, rankText, true],
];
const recapItem = (r) => ({ ...VIEW, type: "recap", key: `recap:${r.release_at}`, name: r.title, label: "tong-ket-15-ngay", value: r.youtube?.views, from: r.release_at, at: r.end_at,
  plays: r.spotify?.plays?.plays, playsAt: r.spotify?.plays?.at, first24h: r.youtube?.first24h, peak: r.youtube?.premiere?.peak, trend: recapVnTrend(r), spotify: r.spotify?.vn?.best.pos, apple: r.apple?.vn?.best.pos });
const recapPicked = (d) => recapsOf(d).filter((r) => S.recapSel.has(r.release_at));
function recapCompare(d) {
  const all = recapPicked(d);
  if (all.length < 2) return "";
  const rows = RECAP_ROWS.map(([label, get, text, low]) => {
    const vals = all.map(get), known = vals.filter(isNum), best = new Set(known).size > 1 ? Math[low ? "min" : "max"](...known) : NaN;
    return `<tr><td>${label}</td>${vals.map((v) => `<td class="r num">${v === best ? `<b class="red">${text(v)}</b>` : isNum(v) ? text(v) : NA}</td>`).join("")}</tr>`;
  });
  return `<div class="section" id="nrCompare"><h3 class="h3 ns-sec">So sánh ${all.length} bài</h3>
    <div class="card"><h4 class="card-title">Lượt xem YouTube cộng dồn <span class="faint">tính từ giờ ra mắt của từng bài</span></h4>${nsChart("nrCurves", "", 640)}</div>
    <div class="table-wrap nr-cmp" style="margin-top:18px"><table><thead><tr><th>15 ngày đầu</th>${all.map((x) => `<th class="r">${esc(x.title)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
    ${nsNotes(["Chữ đỏ: số tốt nhất trong các bài đã&nbsp;chọn."])}</div>`;
}
function recapDays(r) {
  const sp = r.spotify, days = Object.fromEntries(((sp && sp.vn_days) || []).map((x) => [x[0], x])), am = (r.apple && r.apple.vn_days) || {};
  const off = `<span class="faint">–</span>`;
  const cell = (pos, best) => (pos === best ? `<b class="red">#${pos}</b>` : `<b>#${pos}</b>`);
  return `<div class="table-wrap nr-days"><table><thead><tr><th>Ngày</th><th class="r">${SP_WORD}</th><th class="r">Stream</th><th class="r">${AM_WORD}</th></tr></thead><tbody>
    ${r.dates.map((iso, k) => {
      const s = days[iso], known = sp && sp.read && !(sp.pending && iso > ((sp.vn_days[sp.vn_days.length - 1] || [])[0] || ""));
      return `<tr><td><b>${isoDM(iso)}</b> <span class="faint nr-k">ngày ${k + 1}</span></td><td class="r num">${s ? cell(s[1], sp.vn.best.pos) : known ? off : NA}</td>
        <td class="r num">${s && isNum(s[2]) ? fmt(s[2]) : known ? off : NA}</td>
        <td class="r num">${isNum(am[iso]) ? cell(am[iso], r.apple.vn.best.pos) : iso in am ? off : NA}</td></tr>`;
    }).join("")}</tbody></table></div>`;
}
function recapHtml(d) {
  const all = recapsOf(d), several = all.length > 1, picked = recapPicked(d).length;
  if (!all.length) return "";
  return `<div class="section nr" id="nsRecap">
    <div class="nr-head"><div class="eyebrow">New Songs</div>
      <h2 class="h2" data-fit="60" data-min="18"><span class="line">Tổng kết <span class="hl">15 ngày đầu.</span></span></h2>
      ${several ? `<div class="row nr-tools"><button type="button" class="btn ghost sm" id="nrCmpBtn" ${picked > 1 ? "" : "disabled"}>So sánh ${picked || ""} bài đã chọn</button>
        ${picked > 1 ? "" : `<span class="faint">Chọn từ 2 bài để so&nbsp;sánh.</span>`}</div>` : ""}</div>
    ${all.map((r) => {
      const on = r.release_at === S.recap, thumb = (r.youtube && r.youtube.thumb) || (r.spotify && r.spotify.cover), id = `nr-${r.release_at}`;
      return `<div class="nr-item${on ? " open" : ""}" data-rel="${r.release_at}">
        <div class="nr-bar">${several ? `<label class="nr-pick"><input type="checkbox" class="nr-sel" data-rel="${r.release_at}" ${S.recapSel.has(r.release_at) ? "checked" : ""} aria-label="Chọn ${esc(r.title)} để so sánh"></label>` : ""}
          <h3><button type="button" class="nr-open" aria-expanded="${on}" aria-controls="${id}">
            ${thumb ? `<img src="${esc(thumb)}" alt="" loading="lazy">` : ""}
            <span class="nr-what"><span class="nr-name">${esc(r.title)}</span><span class="nr-date">Phát hành <span class="nb">${vnDate(r.release_at)}</span></span></span>
            <svg class="nr-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button></h3></div>
        <div class="nr-body" id="${id}"${on ? "" : " hidden"}>${on ? recapBody(r) : ""}</div></div>`;
    }).join("")}
    ${recapCompare(d)}
  </div>`;
}
function recapBody(r) {
  const y = r.youtube, sp = r.spotify, am = r.apple, v = y || {}, pr = v.premiere || {};
  const range = `${vnHM(r.release_at)} ${vnDate(r.release_at)}`, end = `${vnHM(r.end_at)} ${vnDate(r.end_at)}`;
  const trend = recapTrend(r), music = Object.entries((v.trending || {}).music || {}).map(([code, pos]) => ({ code: amCode(code), pos }));
  const firsts = trend.filter((t) => t.pos === 1), vnPos = recapVnTrend(r), most = v.world_countries;
  const watch = v.id && ytWatch(v.id), of = (am && am.of) || 18;
  const big = (label, value, note, cls) => `<div class="kpi nr-big"><small class="${cls}">${label}</small><div class="v num">${value}</div><div class="d">${note}</div></div>`;
  return `<div class="nr-top"><p class="muted nr-range"><span class="nb">Từ <b>${range}</b></span> <span class="nb">đến <b>${end}</b></span></p>
      ${shareBtn(recapItem(r), "btn", "Tạo ảnh tổng kết")}</div>
    <div class="nr-bigs">
      ${big("Lượt xem YouTube", na(v.views), "sau 15 ngày", "c-yt")}
      ${big("Stream Spotify", na(sp?.plays?.plays), sp?.plays ? `số Spotify hiện lúc ${vnHM(sp.plays.at)}&nbsp;${vnDay(sp.plays.at)}` : "chờ Spotify cập&nbsp;nhật", "c-sp")}
      ${big("Thịnh hành Việt Nam", rankText(vnPos), "hạng cao nhất trên&nbsp;YouTube", "c-yt")}
    </div>
    <h3 class="h3 ns-sec c-yt nr-sec">YouTube</h3>
    <div class="grid g4">
      ${nsKpi("Lượt xem 1 giờ đầu", na(v.first_hour), `tới ${vnHM(r.release_at + 3600)} ${vnDay(r.release_at + 3600)}`)}
      ${nsKpi("Lượt xem 24 giờ đầu", na(v.first24h), `tới ${vnHM(r.release_at + 86400)} ${vnDay(r.release_at + 86400)}`)}
      ${nsKpi("Lượt xem 7 ngày đầu", na(v.first7d), `tới ${vnHM(r.release_at + 7 * 86400)} ${vnDay(r.release_at + 7 * 86400)}`)}
      ${nsKpi("Peak công chiếu", na(pr.peak), isNum(pr.peak) ? "người xem cùng lúc" : pr.status === "none" ? "MV không qua công chiếu" : "không có số liệu")}
      ${nsKpi("Lượt thích", na(v.likes), "sau 15 ngày")}
      ${nsKpi("Bình luận", na(v.comments), "sau 15 ngày")}
      ${nsKpi("Thịnh hành toàn cầu", rankText(v.world_best), isNum(v.world_best) ? "hạng cao nhất" : "không có số liệu")}
      ${nsKpi("Most viewed 24 giờ", rankText(v.chart_best), isNum(v.chart_best) ? "hạng cao nhất toàn cầu" : "chưa vào Top 500 toàn cầu")}
    </div>
    <div class="card" style="margin-top:18px"><h4 class="card-title">Lượt xem mỗi 24 giờ <span class="faint">tính từ giờ ra&nbsp;mắt</span></h4>${nsChart("nrDays", "sm", 1000)}</div>
    <div class="grid g2" style="margin-top:18px">
      <div class="nr-stack">
        ${card("🏁 Các mốc lượt xem", (v.milestones?.length ? nsMarks(v.milestones, 0, [], "lượt xem") : nsEmpty(y ? "Chưa chạm 1 triệu lượt xem trong 15&nbsp;ngày." : "Không có số&nbsp;liệu."))
          + nsNotes([v.milestones?.some((m) => m.within > 120) && "<b>≈</b>: tính theo hai lần đếm gần nhất trước và sau&nbsp;mốc.", isNum(pr.peak) && pr.peak_note && `Peak công chiếu: ${esc(pr.peak_note)}.`]))}
        ${card("🏁 Các mốc stream", sp?.milestones.length ? nsMarks(sp.milestones, 0, [], "stream", { spotify: true }) : nsEmpty(sp ? "Chưa chạm 1 triệu stream trong 15&nbsp;ngày." : "Không có số&nbsp;liệu."))}
      </div>
      ${card("🔥 Hạng thịnh hành cao nhất", (trend.length || music.length
        ? `${firsts.length ? `<p class="nr-firsts"><b>#1</b> tại ${firsts.sort((a, b) => (b.code === "vn") - (a.code === "vn")).map((t) => `<span class="nb">${esc(countryName(t.code))}</span>`).join(", ")}${isNum(most) ? `, <span class="nb">có lúc thịnh hành ở ${most}&nbsp;quốc&nbsp;gia</span>` : ""}.</p>` : ""}
          <div class="ns-trends"><div><h4>Tất cả video</h4>${nsTrendList(trend)}</div><div><h4>Âm nhạc</h4>${nsTrendList(music)}</div></div>` : nsEmpty("Không có số&nbsp;liệu.")))}
    </div>
    <h3 class="h3 ns-sec c-sp nr-sec">Spotify</h3>
    <div class="grid g4">
      ${nsKpi("Stream 7 ngày đầu", na(sp?.plays_7d?.plays), sp?.plays_7d ? `số Spotify hiện lúc ${vnHM(sp.plays_7d.at)}&nbsp;${vnDay(sp.plays_7d.at)}` : "không có số liệu")}
      ${nsKpi("Hạng cao nhất Việt Nam", rankText(sp?.vn?.best.pos), sp?.vn ? `BXH ngày ${isoDM(sp.vn.best.date)}` : "BXH Spotify Việt Nam")}
      ${nsKpi("Peak 24h tại Việt Nam", na(sp?.vn?.peak?.streams), sp?.vn?.peak ? `stream trong ngày ${isoDM(sp.vn.peak.date)}` : "không có số liệu")}
      ${nsKpi("Số ngày trên BXH Việt Nam", na(sp?.vn?.days), sp?.pending ? "chưa có BXH ngày cuối" : "trong 15 ngày đầu")}
    </div>
    <h3 class="h3 ns-sec c-am nr-sec">Apple Music</h3>
    <div class="grid g4">
      ${nsKpi("Hạng cao nhất Việt Nam", rankText(am?.vn?.best.pos), am?.vn ? `lần đầu ngày ${isoDM(am.vn.best.date)}` : "BXH Apple Music Việt Nam")}
      ${nsKpi("Giữ hạng cao nhất", am?.vn ? `${am.vn.best_days} ngày` : NA, am?.vn ? `ở hạng #${am.vn.best.pos}` : "không có số liệu")}
      ${nsKpi("Số ngày trên BXH Việt Nam", na(am?.vn?.days), "trong 15 ngày đầu")}
      ${nsKpi("Số quốc gia vào BXH", na(am?.countries.length), `trong ${of} quốc gia app theo&nbsp;dõi`)}
    </div>
    <div class="card" style="margin-top:18px"><h4 class="card-title">Hạng từng ngày tại Việt Nam</h4>${recapDays(r)}
      ${nsNotes(["Stream: số stream Spotify tại Việt Nam trong ngày&nbsp;đó.", "Chữ đỏ: hạng cao nhất của&nbsp;bài.", "<b>–</b>: ngoài Top&nbsp;200.", "<b>N/A</b>: ngày đó không có số&nbsp;liệu."])}</div>
    ${nsSrc([watch && ["YouTube", watch], sp && ["Spotify", spotifyTrack(sp.id)], ["kworb.net", "https://kworb.net/", "thịnh hành, BXH Spotify và Apple&nbsp;Music"]])}`;
}
// One box open at a time; only the boxes are redrawn, the rest of the page stays as it is.
function openRecap(d, rel) {
  S.recap = rel;
  S.charts = S.charts.filter((c) => {
    if (!c.canvas || !c.canvas.closest(".nr-body")) return true;
    c.destroy();
    return false;
  });
  $$(".nr-item").forEach((el) => {
    const r = recapsOf(d).find((x) => x.release_at === Number(el.dataset.rel)), on = r.release_at === rel, body = $(".nr-body", el);
    el.classList.toggle("open", on);
    $(".nr-open", el).setAttribute("aria-expanded", String(on));
    body.hidden = !on;
    body.innerHTML = on ? recapBody(r) : "";
  });
  recapDaysChart(d);
  fitNumbers($("#nsRecap"));
}
function recapDaysChart(d) {
  const r = recapNow(d);
  if (!r || !$("#nrDays")) return;
  const days = (r.youtube && r.youtube.days) || Array(15).fill(null);
  barChart($("#nrDays"), days.map((value, k) => ({ name: `Ngày ${k + 1}`, value, main: true,
    note: ` · ${vnHM(r.release_at)} ${vnDay(r.release_at + k * 86400)} – ${vnDay(r.release_at + (k + 1) * 86400)}` })), { emptyMax: 1000000 });
}
function afterRecap(d) {
  $$(".nr-open").forEach((b) => (b.onclick = () => {
    const item = b.closest(".nr-item"), rel = Number(item.dataset.rel);
    openRecap(d, S.recap === rel ? null : rel);
    if (item.getBoundingClientRect().top < 0) item.scrollIntoView(); // a longer box above it has just closed
  }));
  $$(".nr-sel").forEach((c) => (c.onchange = () => { S.recapSel[c.checked ? "add" : "delete"](Number(c.dataset.rel)); render(true); }));
  const cmp = $("#nrCmpBtn");
  if (cmp) cmp.onclick = () => $("#nrCompare").scrollIntoView({ behavior: "smooth" });
  recapDaysChart(d);
  if (!$("#nrCurves")) return;
  lineChart($("#nrCurves"), recapPicked(d).filter((x) => x.youtube).map((x, i) => ({ name: x.title, points: x.youtube.curve, main: !i, color: SONG_COLORS[i % SONG_COLORS.length] })),
    { frame: { min: 0, max: 15 * 86400, step: 3 * 86400 }, xText: (s) => (s % 86400 ? `Sau ${spanVi(s)}` : `${s / 86400} ngày`) });
}
/* Live counts of the premiere. From 25 minutes before it, the update run reads YouTube at YouTube's own pace
   (people waiting every 30 seconds, people watching every 5 seconds) and sends each count, signed, through ntfy.sh
   (publish.LiveFeed). The New Songs page listens only then and shows each count about a second after it was read;
   the Ed25519 signature (public key in config.js) proves it comes from the app. */
const LIVE = { es: null, vid: null, key: null, rec: null, pts: { waiting: [], watching: [] }, chart: null, framed: false };
const PREMIERE_OVER = ["over", "missed", "none"];
const b64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (s.length % 4)) % 4)), (c) => c.charCodeAt(0));
function liveWindow(d) {
  const y = d && d.youtube, v = y && y.video, p = (y && y.premiere) || {}, t = nowSec();
  return !!(CFG.live && v && d.release_at && t >= d.release_at - 1500 && t < d.release_at + 1800
    && !PREMIERE_OVER.includes(p.status) && !(LIVE.rec && LIVE.vid === v.id && PREMIERE_OVER.includes(LIVE.rec.s)));
}
async function liveOpen(d) {
  const vid = d.youtube.video.id;
  if (LIVE.es && LIVE.vid === vid) return;
  liveClose();
  try {
    LIVE.key = LIVE.key || await crypto.subtle.importKey("raw", b64u(CFG.live.key), { name: "Ed25519" }, false, ["verify"]);
  } catch (e) {
    return; // this browser can't check the signatures: the website's own updates only
  }
  if (LIVE.vid !== vid) Object.assign(LIVE, { vid, rec: null, pts: { waiting: [], watching: [] } });
  const since = Math.max(d.release_at - 1800, nowSec() - 3600); // the counts already sent, then the new ones
  LIVE.es = new EventSource(`https://ntfy.sh/${encodeURIComponent(CFG.live.topic)}/sse?since=${since}`);
  LIVE.es.onmessage = (e) => liveMessage(e.data);
}
function liveClose() {
  if (LIVE.es) LIVE.es.close();
  LIVE.es = null;
}
async function liveMessage(data) {
  let r;
  try {
    const m = JSON.parse(data);
    if (m.event !== "message" || !LIVE.key) return;
    const signed = JSON.parse(m.message);
    if (!(await crypto.subtle.verify({ name: "Ed25519" }, LIVE.key, b64u(signed.s), new TextEncoder().encode(signed.m)))) return;
    r = JSON.parse(signed.m);
  } catch (e) {
    return; // not a count signed by the app: ignored
  }
  if (r.v !== LIVE.vid || !isNum(r.t) || (LIVE.rec && r.t <= LIVE.rec.t)) return;
  LIVE.rec = r;
  if (isNum(r.n) && (r.s === "scheduled" || r.s === "live")) LIVE.pts[r.s === "live" ? "watching" : "waiting"].push([r.t, r.n]);
  if (PREMIERE_OVER.includes(r.s)) liveClose();
  liveShow();
}
// The waiting room and the premiere on one chart: the website's counts plus the live ones received since. Once the
// premiere runs, it zooms in from 30 minutes before it: the waiting room filling up, then the viewers.
function premiereSeries(d) {
  const pp = (d.youtube && d.youtube.premiere_points) || {}, mine = LIVE.vid === (d.youtube.video || {}).id;
  const merge = (a, b) => {
    const seen = new Set(a.map((p) => p[0]));
    return a.concat(mine ? b.filter((p) => !seen.has(p[0])) : []).sort((x, y) => x[0] - y[0]);
  };
  const watching = merge(pp.watching || [], LIVE.pts.watching);
  const waiting = merge(pp.waiting || [], LIVE.pts.waiting).filter((p) => !watching.length || p[0] >= d.release_at - 1800);
  return [{ name: "Người đang chờ", points: waiting, color: "#8a8a93" },
    { name: "Người xem cùng lúc", points: watching, color: "#e50914", main: true }];
}
// Put the latest live count on the page (the premiere card, the Peak box, the chart) when it is newer than the
// website's own numbers.
function liveShow() {
  const r = LIVE.rec, d = S.nsData, card = $("#nsPrem");
  if (!r || !d || !card || r.v !== ((d.youtube || {}).video || {}).id) return;
  const p = d.youtube.premiere || {};
  if (r.t <= Math.max(p.now_at || 0, p.waiting_at || 0, p.peak_at || 0, p.ended_at || 0)) return;
  const live = r.s === "live", over = PREMIERE_OVER.includes(r.s);
  card.querySelector(".ns-prem-now b").textContent = na(r.n);
  card.querySelector(".ns-prem-now span").textContent = live ? "Người xem cùng lúc" : over ? "Peak công chiếu" : "Người đang chờ công chiếu";
  card.querySelector(".ns-prem-at").innerHTML = over ? `cập nhật ${fmtDT(r.t, true)}` : `<i class="live-dot"></i>trực tiếp · số lúc ${fmtDT(r.t, true)}`;
  card.querySelector(".ns-prem-peak").innerHTML = live && isNum(r.p) ? `Peak <b class="num">${fmt(r.p)}</b> người xem cùng lúc · ${fmtDT(r.pt, true)}` : "";
  const kpi = $("#nsPeakKpi");
  if (kpi) {
    kpi.querySelector(".v").textContent = (live || over) && isNum(r.p) ? fmt(r.p) : NA;
    kpi.querySelector(".d").innerHTML = (live || over) && isNum(r.p) ? `người xem cùng lúc · ${fmtDT(r.pt, true)}${live ? " · đang công chiếu" : ""}`
      : isNum(r.n) && !over ? `<b class="num">${fmt(r.n)}</b> người đang chờ · ${fmtDT(r.t)}` : kpi.querySelector(".d").innerHTML;
  }
  const ch = LIVE.chart, series = premiereSeries(d);
  if (!ch || !ch.canvas || !ch.canvas.isConnected) return;
  if (LIVE.framed && series[0].points.length + series[1].points.length >= 2) {
    S.charts = S.charts.filter((c) => c !== ch); // enough counts for a real chart now: draw it instead of the frame
    ch.destroy();
    LIVE.chart = lineChart($("#nsPremiereChart"), series);
    LIVE.framed = false;
  } else if (!LIVE.framed) {
    series.forEach((s, i) => { ch.data.datasets[i].data = s.points.map((p) => ({ x: p[0] * 1000, y: p[1] })); });
    ch.update("none");
  }
}
function afterNewSong() {
  tickCountdown();
  const d = S.nsData;
  if ($(".ns-lc")) fitLiveCounter();
  const pc = $("#nsPremiereChart");
  LIVE.chart = null;
  if (pc && d && d.youtube && d.youtube.premiere_points) {
    const series = premiereSeries(d);
    LIVE.framed = series[0].points.length + series[1].points.length < 2;
    LIVE.chart = !LIVE.framed ? lineChart(pc, series)
      : lineChart(pc, series.map((x) => ({ ...x, points: [] })), { frame: { min: d.release_at - 6 * 3600, max: d.release_at + 1800, step: 3600, yMax: 10000 } });
  }
  if (liveWindow(d)) liveOpen(d);
  else liveClose();
  liveShow();
  afterRecap(d);
  if (!d || !$("#nsViews")) return;
  // Before the first numbers the charts are empty frames: the first 24 hours, 24 hourly and 15 daily slots.
  const pts = nsSeries(d), rel = d.release_at;
  if (pts.length >= 2) lineChart($("#nsViews"), [{ name: "Lượt xem", points: pts, color: "#e50914", main: true }]);
  else lineChart($("#nsViews"), [{ name: "Lượt xem", points: [], color: "#e50914", main: true }],
    { frame: { min: rel, max: rel + 86400, step: 3 * 3600, yMax: 10000000 } });
  const last = pts.length ? pts[pts.length - 1][0] : rel;
  // One column per hour / per 24 hours from the release; the one still running is grey, later ones empty.
  const slots = (size, count, label) => Array.from({ length: count }, (_, k) => {
    const from = rel + k * size, end = Math.min(from + size, last);
    const a = from < last ? valueAt(pts, from) : null, b = from < last ? valueAt(pts, end) : null;
    if (a == null || b == null) return { name: label(k), value: null };
    const partial = end < from + size;
    return { name: label(k), value: Math.round(b - a), main: !partial, color: "#8a8a93",
      note: partial ? ` (đang đếm, tới ${fmtDT(end)})` : ` · ${fmtDT(from)} – ${fmtDT(end)}` };
  });
  barChart($("#nsHours"), slots(3600, 24, (k) => fmtDT(rel + k * 3600).slice(0, 5)), { emptyMax: 1000000 });
  barChart($("#nsDays"), slots(86400, d.days || 15, (k) => `Ngày ${k + 1}`), { emptyMax: 10000000 });
}
// Apple Music doesn't publish plays: the new song's place on the daily Top Songs chart of a few countries (via kworb).
const AM_ARTIST = "https://music.apple.com/us/artist/s%C6%A1n-t%C3%B9ng-m-tp/705007874";
const amKworb = (cc = "vn") => `https://kworb.net/charts/apple_s/${cc}.html`;
const amCode = (cc) => (cc === "uk" ? "gb" : cc); // kworb says "uk"
function amChange(c) {
  if (!c || c === "=") return `<span class="faint">=</span>`;
  if (/^[+-]\d+$/.test(c)) return `<span class="${c[0] === "+" ? "up" : "down"}">${c[0] === "+" ? "▲" : "▼"} ${c.slice(1)}</span>`;
  return `<span class="tag kind">${esc(c)}</span>`;
}
// Apple Music, laid out like Spotify: the same 8 boxes before and after the release (N/A until there is a number),
// then the day-by-day rank in Vietnam beside the daily chart of every country.
const vnIso = (ts) => new Date((ts + VN_OFFSET) * 1000).toISOString().slice(0, 10);
function nsAppleDays(d, ch) {
  const rel = d.release_at, days = (ch && ch.vn_days) || {};
  const n = Math.min(d.days || 15, Math.max(7, Math.floor((nowSec() - rel) / 86400) + 1));
  let prev = null;
  return Array.from({ length: n }, (_, k) => {
    const ts = rel + k * 86400, iso = vnIso(ts), seen = Object.prototype.hasOwnProperty.call(days, iso), pos = days[iso];
    const change = isNum(pos) ? (isNum(prev) ? (pos < prev ? `+${prev - pos}` : pos > prev ? `-${pos - prev}` : "=") : "NEW") : null;
    prev = isNum(pos) ? pos : null;
    return { k, ts, iso, seen, pos, change };
  });
}
function nsAppleKpis(d, a) {
  const ch = a.charts, rows = (ch && ch.countries) || [];
  const live = rows.filter((r) => isNum(r.pos)), vn = rows.find((r) => r.code === "vn");
  const of = (ch && ch.of) || (a.countries || []).length || 18;
  const days = nsAppleDays(d, ch), onChart = days.filter((x) => isNum(x.pos));
  const week = onChart.filter((x) => x.k < 7).sort((p, q) => p.pos - q.pos)[0];
  const bestDay = onChart.slice().sort((p, q) => p.pos - q.pos)[0];
  const top = rows.filter((r) => isNum(r.best)).sort((p, q) => p.best - q.best)[0];
  const weekDone = nowSec() >= d.release_at + 7 * 86400;
  return `<div class="grid g4">
      ${nsKpi("BXH Apple Music Việt Nam", vn && isNum(vn.pos) ? `#${vn.pos}` : NA, vn && isNum(vn.pos) ? `Top Songs hằng ngày · kiểm tra ${fmtDT(a.charts_at)}` : ch ? "Chưa vào Top 200 Việt Nam" : "Top Songs hằng ngày (Top 200)", { red: true })}
      ${nsKpi("Thay đổi so với hôm trước", vn && isNum(vn.pos) ? amChange(vn.change) : NA, "So với BXH ngày trước đó")}
      ${nsKpi("Hạng cao nhất tại Việt Nam", vn && isNum(vn.best) ? `#${vn.best}` : NA, bestDay ? `ngày ${fmtDate(bestDay.ts)}` : "Từ khi ra mắt")}
      ${nsKpi("Số ngày trên BXH Việt Nam", ch ? fmt(onChart.length) : NA, `Trong ${d.days || 15} ngày đầu`)}
      ${nsKpi("Peak BXH · 7 ngày đầu", week ? `#${week.pos}` : NA, week ? `hạng cao nhất, ngày ${fmtDate(week.ts)}${weekDone ? "" : " (chưa đủ 7 ngày)"}` : "Hạng cao nhất BXH Apple Music Việt Nam")}
      ${nsKpi("Số quốc gia đang có mặt", ch ? fmt(live.length) : NA, `Trong ${of} quốc gia app theo dõi`)}
      ${nsKpi("Hạng cao nhất mọi quốc gia", top ? `#${top.best}` : NA, top ? `${flagOf(amCode(top.code))} ${esc(countryName(amCode(top.code)))}` : "Trong các quốc gia app theo dõi")}
      ${nsKpi("Kiểm tra lần cuối", a.charts_at ? fmtDT(a.charts_at) : NA, "App kiểm tra mỗi 3 giờ")}
    </div>`;
}
function nsApple(d) {
  const a = d.apple || {}, ch = a.charts, rows = (ch && ch.countries) || [];
  const of = (ch && ch.of) || (a.countries || []).length || 18;
  const row = (r) => `<tr class="${r.code === "vn" ? "ns-vn" : ""}"><td class="ns-country"><span class="ns-flag">${flagOf(amCode(r.code))}</span> ${esc(countryName(amCode(r.code)))}</td>
    <td class="r num"><b>${isNum(r.pos) ? `#${r.pos}` : NA}</b></td><td class="r">${isNum(r.pos) ? amChange(r.change) : r.best ? `<span class="faint">rời BXH</span>` : NA}</td><td class="r num">${isNum(r.best) ? `#${r.best}` : NA}</td></tr>`;
  const table = rows.length ? rows.map(row).join("") : row({ code: "vn" });
  const now = nowSec();
  const dayRows = nsAppleDays(d, ch).map((x) => `<tr>
      <td><b>Ngày ${x.k + 1}</b> <span class="faint">· ${fmtDate(x.ts)}</span></td>
      <td class="r num"><b>${isNum(x.pos) ? `#${x.pos}` : x.seen ? `<span class="faint">Ngoài Top 200</span>` : NA}</b></td>
      <td class="r">${x.change ? amChange(x.change) : x.ts > now ? NA : `<span class="faint">—</span>`}</td></tr>`).join("");
  return `${nsAppleKpis(d, a)}
    ${nsSrc([["Apple Music", AM_ARTIST, "trang nghệ sĩ"], ["kworb.net", amKworb("vn"), "BXH Apple Music Top Songs hằng ngày của từng quốc gia"]])}
    <div class="grid g2" style="margin-top:18px">
      ${card(`📅 Hạng mỗi ngày tại Việt Nam <span class="faint">tính từ ${fmtDT(d.release_at)}</span>`,
        `<div class="table-wrap"><table><thead><tr><th>Ngày</th><th class="r">Hạng</th><th class="r">Thay đổi</th></tr></thead><tbody>${dayRows}</tbody></table></div>`
        + nsNotes(["Hạng trên BXH Apple Music Việt Nam (Top 200 hằng ngày) mà app ghi nhận trong ngày đó.", "BXH ra 1 lần/ngày; bài mới thường vào BXH từ ngày thứ 2."])
        + nsSrc([["kworb.net", amKworb("vn"), "Apple Music Top Songs Việt Nam"]]))}
      ${card(`🏆 BXH Apple Music hằng ngày <span class="faint">${ch && ch.updated ? `kworb cập nhật ${esc(ch.updated)}` : ""}</span>`,
        `<div class="table-wrap ns-charts"><table><thead><tr><th>Quốc gia</th><th class="r">Hạng</th><th class="r">Thay đổi</th><th class="r">Cao nhất</th></tr></thead>
          <tbody>${table}</tbody></table></div>`
        + nsNotes(["Apple Music không công khai số lượt nghe — chỉ theo dõi được thứ hạng trên BXH.", `Các quốc gia khác hiện ở đây khi bài vào BXH Apple Music của nước đó (app theo dõi ${of} quốc gia).`])
        + nsSrc([["Apple Music", "https://music.apple.com/vn/browse", "BXH Top Songs từng quốc gia"], ["kworb.net", amKworb("vn")]]))}
    </div>`;
}

/* =============================================================== social */
const SO = {
  facebook: { name: "Facebook", color: "#1877f2", cls: "c-fb" }, instagram: { name: "Instagram", color: "#e1306c", cls: "c-ig" },
  tiktok: { name: "TikTok", color: "#25f4ee", cls: "c-tt" }, x: { name: "X", color: "#a1a1aa", cls: "c-x" },
  threads: { name: "Threads", color: "#d4d4d8", cls: "c-th" },
  youtube: { name: "YouTube", color: "#ff0033" }, spotify: { name: "Spotify", color: "#1ed760" },
};
// Platform logos (Simple Icons, CC0 licence): tap one to show that platform's numbers.
const SO_ICON = {"facebook":"M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z","instagram":"M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077","tiktok":"M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z","x":"M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 13.343L.258 24H2.33l8.016-9.318L16.749 24h6.993zm-2.837 3.299-.929-1.329L3.076 1.56h3.182l5.965 8.532.929 1.329 7.754 11.09h-3.182z","apple":"M23.994 6.124a9.23 9.23 0 00-.24-2.19c-.317-1.31-1.062-2.31-2.18-3.043a5.022 5.022 0 00-1.877-.726 10.496 10.496 0 00-1.564-.15c-.04-.003-.083-.01-.124-.013H5.986c-.152.01-.303.017-.455.026-.747.043-1.49.123-2.193.4-1.336.53-2.3 1.452-2.865 2.78-.192.448-.292.925-.363 1.408-.056.392-.088.785-.1 1.18 0 .032-.007.062-.01.093v12.223c.01.14.017.283.027.424.05.815.154 1.624.497 2.373.65 1.42 1.738 2.353 3.234 2.801.42.127.856.187 1.293.228.555.053 1.11.06 1.667.06h11.03a12.5 12.5 0 001.57-.1c.822-.106 1.596-.35 2.295-.81a5.046 5.046 0 001.88-2.207c.186-.42.293-.87.37-1.324.113-.675.138-1.358.137-2.04-.002-3.8 0-7.595-.003-11.393zm-6.423 3.99v5.712c0 .417-.058.827-.244 1.206-.29.59-.76.962-1.388 1.14-.35.1-.706.157-1.07.173-.95.045-1.773-.6-1.943-1.536a1.88 1.88 0 011.038-2.022c.323-.16.67-.25 1.018-.324.378-.082.758-.153 1.134-.24.274-.063.457-.23.51-.516a.904.904 0 00.02-.193c0-1.815 0-3.63-.002-5.443a.725.725 0 00-.026-.185c-.04-.15-.15-.243-.304-.234-.16.01-.318.035-.475.066-.76.15-1.52.303-2.28.456l-2.325.47-1.374.278c-.016.003-.032.01-.048.013-.277.077-.377.203-.39.49-.002.042 0 .086 0 .13-.002 2.602 0 5.204-.003 7.805 0 .42-.047.836-.215 1.227-.278.64-.77 1.04-1.434 1.233-.35.1-.71.16-1.075.172-.96.036-1.755-.6-1.92-1.544-.14-.812.23-1.685 1.154-2.075.357-.15.73-.232 1.108-.31.287-.06.575-.116.86-.177.383-.083.583-.323.6-.714v-.15c0-2.96 0-5.922.002-8.882 0-.123.013-.25.042-.37.07-.285.273-.448.546-.518.255-.066.515-.112.774-.165.733-.15 1.466-.296 2.2-.444l2.27-.46c.67-.134 1.34-.27 2.01-.403.22-.043.442-.088.663-.106.31-.025.523.17.554.482.008.073.012.148.012.223.002 1.91.002 3.822 0 5.732z","threads":"M18.263 11.097c-.03-3.486-1.92-5.586-5.111-5.586-2.13 0-3.922.963-4.863 2.499l2.062 1.438c.535-.843 1.272-1.543 2.628-1.543 1.528 0 2.318.85 2.544 2.431a15 15 0 0 0-2.236-.173c-4.125 0-6.068 1.867-6.068 4.336s1.943 3.99 4.804 3.99c3.139 0 5.013-2.115 5.781-4.735.798.361 1.348 1.204 1.348 2.47 0 3.387-3.907 5.232-7.22 5.232-4.885 0-8.077-3.207-8.077-8.424 0-6.392 4.223-10.487 9.9-10.487 3.808 0 5.69 1.671 6.97 3.914l2.108-1.475C21.44 2.078 18.331 0 13.663 0 6.227 0 1.168 5.277 1.168 12.934c0 7 4.953 11.066 10.856 11.066 4.878 0 9.809-2.846 9.809-7.716 0-2.545-1.46-4.231-3.569-5.187m-6.33 4.855c-1.077 0-2.026-.512-2.026-1.453 0-1.483 1.822-1.934 3.606-1.934.678 0 1.34.045 1.927.173-.422 1.927-1.671 3.215-3.508 3.214Z"};
// What a post's interactions are on each network (engagement rate = interactions ÷ followers).
const SO_COLS = {
  facebook: [["reactions", "Cảm xúc"], ["comments", "Bình luận"], ["shares", "Chia sẻ"]],
  instagram: [["likes", "Lượt thích"], ["comments", "Bình luận"]],
  tiktok: [["views", "Lượt xem"], ["likes", "Lượt thích"], ["comments", "Bình luận"], ["shares", "Chia sẻ"], ["saves", "Lưu"]],
  x: [["views", "Lượt xem"], ["likes", "Lượt thích"], ["reposts", "Đăng lại"], ["replies", "Trả lời"], ["quotes", "Trích dẫn"], ["bookmarks", "Lưu"]],
  threads: [["likes", "Lượt thích"], ["replies", "Trả lời"], ["reposts", "Đăng lại"], ["quotes", "Trích dẫn"], ["shares", "Chia sẻ"]],
};
// Facebook and TikTok round some numbers for visitors (71,4K): those are shown with "≈".
const isApprox = (v, rounded) => rounded && isNum(v) && v >= 1000 && v % 100 === 0;
const soNum = (v, rounded) => (isNum(v) ? `${isApprox(v, rounded) ? "≈ " : ""}${fmt(v)}` : NA);
// ER rating in 5 levels. Each network has its own normal range (Facebook far below Instagram and TikTok), so each
// gets its own thresholds, set for big accounts (hundreds of thousands to millions of followers).
const ER_SCALE = { facebook: [0.0005, 0.0015, 0.004, 0.01], instagram: [0.005, 0.01, 0.02, 0.035], tiktok: [0.005, 0.01, 0.03, 0.06], x: [0.0003, 0.001, 0.003, 0.006], threads: [0.005, 0.01, 0.025, 0.05] };
const ER_LABEL = ["Low", "Average", "Good", "Very good", "Excellent"];
const erLevel = (key, er) => (ER_SCALE[key] && isNum(er) ? ER_SCALE[key].filter((t) => er >= t).length : null);
function erTag(key, er) {
  const l = erLevel(key, er);
  return l === null ? "" : `<span class="tag er er-${l + 1}">${ER_LABEL[l]}</span>`;
}
const erPct = (x) => `${NF.format(Math.round(x * 10000) / 100)}%`;
function erScale(key) {
  const s = ER_SCALE[key];
  return s ? `Xếp loại ER ${SO[key].name}: ${ER_LABEL.map((l, i) => `<b>${l}</b> ${i === 0 ? `dưới ${erPct(s[0])}` : i === 4 ? `từ ${erPct(s[3])}` : `${erPct(s[i - 1])} – ${erPct(s[i])}`}`).join(" · ")}.` : "";
}
// Facebook's "2d", "5h" (relative to when the list was read) in Vietnamese; dates are shown anyway.
function fbAge(a) {
  const m = /^(\d+)\s?(m|min|mins|h|hr|hrs|d|w)$/i.exec(String(a || "").trim());
  if (m) return `${m[1]} ${{ m: "phút", min: "phút", mins: "phút", h: "giờ", hr: "giờ", hrs: "giờ", d: "ngày", w: "tuần" }[m[2].toLowerCase()]} trước`;
  return /^just now/i.test(a || "") ? "vừa đăng" : /^yesterday/i.test(a || "") ? "hôm qua" : "";
}
// "8.1M" (Instagram's own rounding without a login) -> 8100000
function shortNum(t) {
  const m = /^([\d.,]+)\s*([KMB]?)$/i.exec(String(t || "").trim());
  return m ? Math.round(parseFloat(m[1].replace(",", ".")) * { "": 1, K: 1e3, M: 1e6, B: 1e9 }[m[2].toUpperCase()]) : null;
}
const soWord = (key) => `<span class="${(SO[key] || {}).cls || ""}">${SO[key].name}</span>`;
function soSwitch(keys, sel) {
  return `<div class="so-switch" role="tablist" aria-label="Chọn nền tảng" style="--n:${keys.length}">${keys.map((k) => `<button type="button" role="tab" class="so-logo so-${k}${k === sel ? " on" : ""}" data-net="${k}" aria-selected="${k === sel}" title="${k === "apple" ? "Apple Music" : SO[k].name}">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${SO_ICON[k]}"/></svg><span>${k === "apple" ? "Apple Music" : SO[k].name}</span></button>`).join("")}</div>`;
}
const soStale = (n) => `Số cũ từ ${fmtDate(n.checked_at)}`;
function soGain(g, span, full, n) {
  if (n.stale) return [NA, soStale(n)];
  if (!isNum(g)) return [NA, "Có số sau 2 lần cập nhật"];
  return [`<span class="${g > 0 ? "up" : g < 0 ? "down" : "faint"}">${signed(g)}</span>`, span < full - 1800 ? `trong ${spanVi(span)} (mới bắt đầu theo dõi)` : ""];
}
const soAvg = (n) => { const v = n.latest.map((p) => p.interactions).filter(isNum); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
const soFollowers = (n) => (isNum(n.followers) ? fmt(n.followers) : n.followers_text ? `≈ ${shortVi(shortNum(n.followers_text))}` : NA);
const soCount = (n) => (n.latest.length && n.latest.length < 5 ? n.latest.length : 5);
function soKpis(n) {
  const [g24, n24] = soGain(n.gain_24h, n.span_24h, 86400, n), [g7, n7] = soGain(n.gain_7d, n.span_7d, 7 * 86400, n);
  const avg = soAvg(n), newest = n.latest[0];
  const approxEr = n.rounded && n.latest.some((p) => SO_COLS[n.key] && SO_COLS[n.key].some(([f]) => isApprox(p[f], p.rounded)));
  const when = (p) => (p ? (n.key === "facebook" ? `≈ ${fmtDate(p.at)}` : fmtDT(p.at)) : NA);
  const extra = {
    facebook: [nsKpi("Đang nói về trang", na(n.talking), "Người tương tác với trang trong 7 ngày qua · Facebook công bố"),
      nsKpi("Bài mới nhất", when(newest), newest ? `${fmt(newest.interactions)} tương tác` : "")],
    instagram: [nsKpi("Bài đăng", na(n.posts), "Tổng số bài trên trang cá nhân"),
      nsKpi("Bài mới nhất", when(newest), newest ? `${fmt(newest.interactions)} tương tác` : "")],
    tiktok: [nsKpi("Video", na(n.posts), isNum(n.likes) ? `Tổng số video · <b class="num">${fmt(n.likes)}</b> lượt thích cả kênh` : "Tổng số video trên kênh"),
      nsKpi("Bài mới nhất", when(newest), newest ? `${SO_COLS.tiktok.some(([f]) => isApprox(newest[f], newest.rounded)) ? "≈ " : ""}${fmt(newest.interactions)} tương tác${isNum(newest.views) ? ` · ${isApprox(newest.views, newest.rounded) ? "≈ " : ""}${fmt(newest.views)} lượt xem` : ""}` : "")],
    threads: [nsKpi("Bài đăng", na(n.posts), "Tổng số thread trên trang · Threads công bố"),
      nsKpi("Bài mới nhất", when(newest), newest ? `${fmt(newest.interactions)} tương tác` : "")],
    x: [nsKpi("Bài đăng", na(n.posts), "Gồm cả trả lời và đăng lại"),
      nsKpi("Bài mới nhất", when(newest), newest ? `${fmt(newest.interactions)} tương tác` : "")],
  }[n.key];
  const noPosts = "Chờ lần đọc bài đăng kế tiếp";
  return `<div class="grid g4">
    ${nsKpi("Follower", soFollowers(n), n.stale ? soStale(n) : n.exact ? `${SO[n.key].name} công bố · số chính xác` : n.followers_text ? `${SO[n.key].name} làm tròn số này` : "", { red: true })}
    ${nsKpi("Tăng 24 giờ", g24, n24)}
    ${nsKpi("Tăng 7 ngày", g7, n7)}
    ${nsKpi(`ER · ${soCount(n)} bài gần nhất`, isNum(n.er) ? `${approxEr ? "≈ " : ""}${pct(n.er, 2)}` : NA, isNum(n.er) ? `${erTag(n.key, n.er)} ${n.stale ? `${soStale(n)} · ` : ""}Trung bình ${n.er_posts} bài · tương tác ÷ follower` : noPosts)}
    ${nsKpi("Tương tác TB mỗi bài", isNum(avg) ? `${approxEr ? "≈ " : ""}${fmt(avg)}` : NA, isNum(avg) ? `${n.latest.length} bài gần nhất` : noPosts)}
    ${extra.join("")}
    ${nsKpi("Cập nhật", n.checked_at ? fmtDT(n.checked_at) : NA, n.stale || n.error ? `Lần gần nhất chưa đọc được · giữ số cũ` : "Tự động ~15 phút/lần")}
  </div>`;
}
function soPostTags(n, p) {
  const t = [];
  if (p.pinned) t.push("Ghim");
  if (p.collab) t.push("Collab");
  if (p.reel) t.push("Reel");
  else if (p.kind === "video" && n.key !== "tiktok") t.push("Video");
  else if (p.kind === "album") t.push("Nhiều ảnh");
  return t.map((x) => `<span class="tag kind">${x}</span>`).join("");
}
function soPosts(n) {
  const cols = SO_COLS[n.key];
  if (!n.latest.length) return nsEmpty(n.source === "embed" ? "Cần đăng nhập Instagram để xem số liệu từng bài." : "Đang chờ lần đọc bài đăng đầu tiên.");
  const head = cols.map(([, label]) => `<th class="r">${label}</th>`).join("");
  const rows = n.latest.map((p) => {
    const cap = String(p.text || "").split("\n").map((s) => s.trim()).filter(Boolean)[0] || "";
    const approxRow = cols.some(([f]) => isApprox(p[f], p.rounded));
    const at = n.key === "facebook" ? `≈ ${fmtDate(p.at)}<div class="faint so-sub">${fbAge(p.age)}</div>` : `${fmtDate(p.at)}<div class="faint so-sub">${p.at ? fmtDT(p.at).slice(0, 5) : ""}</div>`;
    return `<tr>
      <td class="num">${at}</td>
      <td class="so-post">${soPostTags(n, p)}<div class="cap">${cap ? esc(cap) : `<span class="faint">(không có chú thích)</span>`}</div>${p.url ? `<a class="src-link" href="${esc(p.url)}" target="_blank" rel="noopener">Xem bài ↗</a>` : ""}</td>
      ${cols.map(([f]) => `<td class="r num">${soNum(p[f], p.rounded)}</td>`).join("")}
      <td class="r num"><b>${isNum(p.interactions) ? `${approxRow ? "≈ " : ""}${fmt(p.interactions)}` : NA}</b></td>
      <td class="r num"><b class="red">${isNum(p.er) ? `${approxRow ? "≈ " : ""}${pct(p.er, 2)}` : NA}</b>${isNum(p.er) ? `<div>${erTag(n.key, p.er)}</div>` : ""}</td>
    </tr>`;
  }).join("");
  return `<div class="table-wrap so-table"><table><thead><tr><th>Đăng lúc</th><th>Bài đăng</th>${head}<th class="r">Tương tác</th><th class="r">ER</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="chart-hint">↔ Kéo ngang để xem hết</div>`;
}
function soNotes(n) {
  const notes = [];
  if (n.key === "facebook") notes.push("Facebook làm tròn số của các bài cũ hơn (VD 71,4K) — hiện kèm dấu ≈; bài mới nhất có số chính xác.", "Ngày đăng là gần đúng: Facebook chỉ hiện “2 ngày trước”.", "Danh sách bài cập nhật mỗi 30 phút; bài mới hiện ngay ở lần cập nhật kế tiếp (~15 phút).");
  if (n.key === "tiktok") notes.push("Lượt xem, lượt thích, chia sẻ: TikTok làm tròn (VD 154,3K) — hiện kèm dấu ≈. Bình luận và lượt lưu là số chính xác.", "Danh sách video cập nhật mỗi 30 phút; tổng tương tác = lượt thích + bình luận + chia sẻ.");
  if (n.key === "instagram") notes.push(n.source === "embed" ? "Chưa đọc được bằng tài khoản đăng nhập: follower là số Instagram làm tròn." : "Số chính xác, cập nhật ~15 phút/lần; tổng tương tác = lượt thích + bình luận.", "Collab: bài đăng chung với tài khoản khác, có hiện trên trang của Sơn Tùng. Ghim: bài được ghim đầu trang.");
  if (n.key === "threads") notes.push(`Số chính xác, cập nhật ~15 phút/lần${n.latest.length && n.latest.length < 5 ? `; Threads chỉ hiện ${n.latest.length} bài gần nhất cho người xem chưa đăng nhập` : ""}.`, "Tổng tương tác = lượt thích + trả lời + đăng lại + trích dẫn + chia sẻ.");
  if (n.key === "x") notes.push("Số chính xác; danh sách bài cập nhật mỗi 30 phút (không tính bài đăng lại và bài trả lời).", "Tổng tương tác = lượt thích + đăng lại + trả lời + trích dẫn. Lượt lưu và lượt xem không tính vào ER.");
  if (n.posts_error && n.latest.length) notes.push("Lần đọc bài đăng gần nhất chưa thành công — đang hiện số của lần trước.");
  notes.push(erScale(n.key));
  return nsNotes(notes.filter(Boolean));
}
function soSection(n) {
  const sources = { x: [["FxTwitter", "https://github.com/FxEmbed/FxEmbed", "số liệu hồ sơ X"]] }[n.key] || [];
  return `<div class="section" id="so-${n.key}">
    <h2 class="h3 ns-sec ${SO[n.key].cls}">${SO[n.key].name} <a class="so-handle" href="${esc(n.url)}" target="_blank" rel="noopener">@${esc(n.handle)} ↗</a></h2>
    ${soKpis(n)}
    ${nsSrc([[`${SO[n.key].name} · @${n.handle}`, n.url], ...sources])}
    <div class="card" style="margin-top:18px">
      <h3 class="card-title">Follower theo thời gian${n.since ? ` <span class="faint">từ ${fmtDT(n.since)}</span>` : ""}</h3>
      <div class="chart-box sm"><canvas id="soChart-${n.key}"></canvas></div>
    </div>
    <div class="card" style="margin-top:18px">
      <h3 class="card-title">${soCount(n)} bài gần nhất${n.posts_at ? ` <span class="faint">cập nhật ${fmtDT(n.posts_at)}</span>` : ""}</h3>
      ${soPosts(n)}
      ${soNotes(n)}
      ${nsSrc([[`${SO[n.key].name} · @${n.handle}`, n.url]])}
    </div>
    ${n.key === "tiktok" ? `<p class="faint" style="margin-top:14px">Mọi video của kênh có ở <a class="src-link" href="#/tiktok">tab TikTok</a>.</p>` : soHistory(n, S.soPosts && S.soPosts.network === n.key ? S.soPosts : null)}
  </div>`;
}
// Every post kept so far, also those that dropped out of the latest five (tracker/posts.py).
const SO_KEEP_PAGE = 10;
const soPostTitle = (p) => String(p.text || "").split("\n").map((s) => s.trim()).filter(Boolean)[0] || "";
function soHistory(n, h) {
  if (!h) return "";
  const cols = SO_COLS[n.key], all = h.posts || [], shown = all.slice(0, S.soMore || SO_KEEP_PAGE);
  const rows = shown.map((p) => `<tr class="clickable" data-post="${esc(p.id)}">
      <td class="num">${n.key === "facebook" ? "≈ " : ""}${fmtDate(p.at)}</td>
      <td class="so-post">${soPostTags(n, p)}<div class="cap">${esc(soPostTitle(p)) || `<span class="faint">(không có chú thích)</span>`}</div>${talkLine(p.talk)}</td>
      ${cols.map(([f]) => `<td class="r num">${soNum(p[f], p.rounded)}</td>`).join("")}
      <td class="r num"><b>${isNum(p.interactions) ? `${cols.some(([f]) => isApprox(p[f], p.rounded)) ? "≈ " : ""}${fmt(p.interactions)}` : NA}</b></td>
      <td class="r num">${isNum(p.er) ? pct(p.er, 2) : NA}</td>
      <td class="num" style="white-space:nowrap">${fmtDT(p.seen)}</td></tr>`).join("");
  return `<div class="card" id="soHistory" style="margin-top:18px">
    <h3 class="card-title">Lịch sử tương tác từng bài <span class="faint">${fmt(all.length)} bài đã lưu</span></h3>
    ${all.length ? `<div class="table-wrap so-table"><table><thead><tr><th>Đăng ngày</th><th>Bài đăng</th>${cols.map(([, label]) => `<th class="r">${label}</th>`).join("")}<th class="r">Tương tác</th><th class="r">ER</th><th>Đọc lần cuối</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="chart-hint">↔ Kéo ngang để xem hết</div>
    ${all.length > shown.length ? `<div class="row" style="margin-top:12px"><button class="btn ghost sm" id="soMore">Xem thêm ${fmt(Math.min(SO_KEEP_PAGE, all.length - shown.length))} bài</button></div>` : ""}` : nsEmpty("Bài đăng sẽ được lưu từ lần cập nhật kế tiếp.")}
    ${nsNotes([`Bài không còn trong danh sách gần nhất mà ${SO[n.key].name} hiện ra thì giữ số của lần đọc cuối, không tăng thêm.`, "Bấm vào một bài để xem số từng ngày. ER tính theo số follower lúc đọc lần cuối."])}
  </div>`;
}
// The networks whose comments the app reads, and how much of them.
const SO_TALK = {
  facebook: "Facebook chỉ hiện 10 bình luận đứng đầu của mỗi bài cho người xem chưa đăng nhập, nên từ khoá chỉ để tham khảo.",
  x: "App đọc các câu trả lời công khai dưới bài (qua FxTwitter), tối đa khoảng 70 câu mỗi bài.",
};
function openPost(key, p) {
  const cols = SO_COLS[key], order = S.soPosts.fields, at = (row, f) => row[order.indexOf(f) + 1];
  const days = p.days.slice().reverse();
  const rows = days.map((d, i) => `<tr><td>${isoDate(d[0])}</td>${cols.map(([f]) => {
    const v = at(d, f), prev = days[i + 1] ? at(days[i + 1], f) : null;
    return `<td class="r num"><b>${soNum(v, p.rounded)}</b>${isNum(v) && isNum(prev) && v !== prev ? `<div class="${v > prev ? "up" : "down"}" style="font-size:12px">${signed(v - prev)}</div>` : ""}</td>`;
  }).join("")}</tr>`).join("");
  openModal(`<div class="eyebrow" style="margin:0">${SO[key].name} · đăng ${key === "facebook" ? "≈ " : ""}${fmtDate(p.at)}</div>
    <h3 class="h3" style="margin:8px 0 14px;overflow-wrap:anywhere">${esc(soPostTitle(p)) || "(không có chú thích)"}</h3>
    ${SO_TALK[key] ? talkBox(p.talk, SO_TALK[key]) : ""}
    <div class="table-wrap"><table><thead><tr><th>Ngày</th>${cols.map(([, label]) => `<th class="r">${label}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="faint" style="font-size:12.5px">Số cuối cùng đọc được trong mỗi ngày (giờ Việt Nam). Dòng nhỏ là chênh lệch so với lần ghi trước. App bắt đầu lưu từ ${isoDate(p.days[0][0])}.${p.rounded ? " ≈: số nền tảng đã làm tròn, nên chênh lệch chỉ là gần đúng." : ""}</p>
    ${p.url ? `<a class="btn ghost sm" href="${esc(p.url)}" target="_blank" rel="noopener">Xem bài ↗</a>` : ""}`);
  placeCloud();
}
function soApple(a) {
  const rows = a.songs || [];
  const body = rows.length ? rows.map((r) => `<tr><td class="num"><b>#${r.pos}</b></td><td><b>${esc(r.title)}</b>${r.artist && r.artist !== "Sơn Tùng M-TP" ? `<div class="faint" style="font-size:12.5px">${esc(r.artist)}</div>` : ""}</td>
      <td class="r">${amChange(r.change)}</td><td class="r num">${isNum(r.best) ? `#${r.best}` : NA}</td></tr>`).join("")
    : `<tr><td colspan="4">${nsEmpty(a.checked_at ? "Hôm nay chưa có bài nào của Sơn Tùng M-TP trong Top 200." : "Đang chờ lần đọc BXH đầu tiên.")}</td></tr>`;
  return `<div class="section" id="so-apple">
    <h2 class="h3 ns-sec c-am">Apple Music <a class="so-handle" href="${AM_ARTIST}" target="_blank" rel="noopener">Sơn Tùng M-TP ↗</a></h2>
    <div class="grid g4">
      ${nsKpi("Bài trong Top 200 Việt Nam", a.checked_at ? fmt(rows.length) : NA, "BXH Top Songs hằng ngày", { red: true })}
      ${nsKpi("Hạng cao nhất hôm nay", rows.length ? `#${rows[0].pos}` : NA, rows.length ? esc(rows[0].title) : "")}
      ${nsKpi("BXH cập nhật", a.updated ? esc(a.updated) : NA, "Giờ kworb.net ghi nhận (giờ Mỹ)")}
      ${nsKpi("App kiểm tra lúc", a.checked_at ? fmtDT(a.checked_at) : NA, "Mỗi 3 giờ")}
    </div>
    <div class="card" style="margin-top:18px">
      <h3 class="card-title">🏆 Sơn Tùng M-TP trên BXH Apple Music Việt Nam</h3>
      <div class="table-wrap"><table><thead><tr><th>Hạng</th><th>Bài hát</th><th class="r">Thay đổi</th><th class="r">Cao nhất</th></tr></thead><tbody>${body}</tbody></table></div>
      ${nsNotes(["Apple Music không công khai số lượt nghe — theo dõi thứ hạng trên BXH Top Songs hằng ngày (Top 200).", "Thay đổi: so với BXH hôm trước. Cao nhất: hạng tốt nhất từ khi app bắt đầu theo dõi."])}
      ${nsSrc([["Apple Music", AM_ARTIST, "trang nghệ sĩ"], ["kworb.net", amKworb("vn"), "BXH Apple Music Việt Nam hằng ngày"]])}
    </div>
  </div>`;
}
async function pageSocial() {
  const d = await api("/api/social");
  S.soData = d;
  const nets = d.networks || [];
  const keys = nets.map((n) => n.key).concat("apple");
  const sel = keys.includes(S.soNet) ? S.soNet : keys[0];
  S.soPosts = sel === "apple" || sel === "tiktok" ? null : await api(`/api/posts/${sel}`).catch(() => null);
  const sumRow = (n) => {
    const [g24] = soGain(n.gain_24h, n.span_24h, 86400, n), [g7] = soGain(n.gain_7d, n.span_7d, 7 * 86400, n);
    return `<tr class="clickable" data-so="${n.key}"><td><b>${soWord(n.key)}</b> <span class="faint">@${esc(n.handle)}</span></td>
      <td class="r num"><b>${soFollowers(n)}</b></td><td class="r num">${g24}</td><td class="r num">${g7}</td>
      <td class="r num">${isNum(n.er) ? `${pct(n.er, 2)} ${erTag(n.key, n.er)}` : NA}</td><td class="num" style="white-space:nowrap">${n.checked_at ? fmtDT(n.checked_at) : NA}${n.stale ? `<div class="so-old">${soStale(n)}</div>` : ""}</td></tr>`;
  };
  return `<section class="page so-page">
    ${pageHead("Mạng", "xã hội.", `Tracking follower &amp; tương tác của Sơn Tùng M-TP trên ${soWord("facebook")}, ${soWord("instagram")}, ${soWord("tiktok")}, ${soWord("x")}, ${soWord("threads")} và BXH <span class="c-am">Apple Music</span>.<br>Tự động cập nhật ~15 phút/lần`, "photo-social.jpg", "Sơn Tùng M-TP", "r")}
    <div class="card">
      <h3 class="card-title">Tổng quan</h3>
      <div class="table-wrap"><table><thead><tr><th>Nền tảng</th><th class="r">Follower</th><th class="r">Tăng 24 giờ</th><th class="r">Tăng 7 ngày</th><th class="r">ER · 5 bài gần nhất</th><th>Cập nhật</th></tr></thead>
        <tbody>${nets.map(sumRow).join("") || `<tr><td colspan="6"><div class="empty">Đang đọc số liệu lần đầu — có sau lần cập nhật kế tiếp (~15 phút).</div></td></tr>`}</tbody></table></div>
      <div class="chart-hint">↔ Kéo ngang để xem hết</div>
      ${nsSrc(nets.map((n) => [SO[n.key].name, n.url]))}
    </div>
    <div class="card" style="margin-top:18px">
      <h3 class="card-title">So sánh follower giữa các nền tảng <span class="faint">cột cao hơn = nhiều follower hơn</span></h3>
      <div class="chart-scroll"><div class="chart-box" style="--chart-min:560px"><canvas id="soCompare"></canvas></div></div>
      <div class="chart-hint">↔ Kéo ngang để xem hết</div>
      ${nsNotes([...nets.filter((n) => n.stale).map((n) => `${SO[n.key].name}: ${soStale(n).toLowerCase()}, chưa đọc được số mới.`), "YouTube chỉ công bố 3 chữ số đầu của số subscribers (VD 11,9 triệu).", "Spotify: số người theo dõi nghệ sĩ trên Spotify."])}
    </div>
    ${soSwitch(keys, sel)}
    ${sel === "apple" ? soApple(d.apple || {}) : soSection(nets.find((n) => n.key === sel))}
    ${methodNote("Cách tính:", [
      "Follower: số do từng nền tảng công bố, app đọc ~15 phút/lần; biểu đồ giữ 1 điểm mỗi giờ.",
      "Tăng 24 giờ / 7 ngày: so với số follower 24 giờ / 7 ngày trước (nội suy giữa các lần đọc). Mới theo dõi thì tính từ lần đọc đầu tiên.",
      ["ER (engagement rate) mỗi bài = tổng tương tác ÷ số follower hiện tại. ER trung bình = trung bình của 5 bài gần nhất.", [
        "Facebook: cảm xúc + bình luận + chia sẻ",
        "Instagram: lượt thích + bình luận",
        "TikTok: lượt thích + bình luận + chia sẻ",
        "X: lượt thích + đăng lại + trả lời + trích dẫn",
        "Threads: lượt thích + trả lời + đăng lại + trích dẫn + chia sẻ",
      ]],
      ["Xếp loại ER theo 5 mức: <b>Low</b> · <b>Average</b> · <b>Good</b> · <b>Very good</b> · <b>Excellent</b>.", [
        "Mỗi nền tảng có mức tương tác bình thường khác nhau (Facebook, X thấp hơn nhiều so với Instagram, TikTok), nên mỗi nền tảng có ngưỡng riêng",
        "Ngưỡng dành cho tài khoản lớn, hàng trăm nghìn tới hàng triệu follower (tài khoản càng lớn, ER bình thường càng thấp)",
        ...Object.keys(ER_SCALE).map(erScale),
      ]],
      "5 bài gần nhất: tính theo thời gian đăng (bài ghim cũ hơn không tính). Bài mới: Facebook, TikTok, Instagram, Threads hiện ở lần cập nhật kế tiếp (~15 phút); X mỗi 30 phút. Số của từng bài: Facebook, X, TikTok mỗi 30 phút; Instagram, Threads ~15 phút/lần.",
      "<b>≈</b>: số đã được nền tảng làm tròn. <b>N/A</b>: chưa có số liệu, hoặc hơn 12 giờ chưa đọc được số mới (khi đó ghi “Số cũ từ …”).",
    ])}
  </section>`;
}
function afterSocial() {
  const d = S.soData;
  if (!d) return;
  // A logo (or a row of the overview) shows that platform's numbers below the logos.
  const pick = (key, scroll) => {
    S.soNet = key;
    S.soMore = 0;
    render(true).then(() => {
      const el = $(".so-switch"), nav = $("#tabs");
      if (scroll && el) window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - (nav ? nav.getBoundingClientRect().height : 0) - 14, behavior: "smooth" });
    });
  };
  $$(".so-logo").forEach((b) => (b.onclick = () => { if (!b.classList.contains("on")) pick(b.dataset.net, false); }));
  $$("[data-so]").forEach((tr) => (tr.onclick = () => pick(tr.dataset.so, true)));
  const more = $("#soMore");
  if (more) more.onclick = () => { S.soMore = (S.soMore || SO_KEEP_PAGE) + SO_KEEP_PAGE; render(true); };
  $$("[data-post]").forEach((tr) => (tr.onclick = () => {
    const p = S.soPosts && S.soPosts.posts.find((x) => x.id === tr.dataset.post);
    if (p) openPost(S.soPosts.network, p);
  }));
  const rows = (d.summary || []).map((r) => ({ key: r.key, value: isNum(r.followers) ? r.followers : shortNum(r.text) }))
    .filter((r) => isNum(r.value)).sort((a, b) => b.value - a.value)
    .map((r) => ({ name: SO[r.key].name, value: r.value, color: SO[r.key].color }));
  if ($("#soCompare")) barChart($("#soCompare"), rows, { emptyMax: 10000000 });
  const t = nowSec();
  for (const n of d.networks || []) {
    const cv = $(`#soChart-${n.key}`);
    if (!cv) continue;
    const series = [{ name: "Follower", points: n.points || [], color: SO[n.key].color, main: true }];
    if ((n.points || []).length >= 2) lineChart(cv, series);
    else lineChart(cv, [{ ...series[0], points: [] }], { frame: { min: t - 86400, max: t, step: 3 * 3600, yMax: n.followers || 10000000 } });
  }
}

/* =============================================================== rivals */
async function pageRivals() {
  const st = S.state;
  const set = st.settings;
  return `<section class="page">
    ${pageHead("Đường", "đua.", `${STATIC ? "" : "Thêm nhiều đối thủ cùng lúc, "}so khoảng cách với ${esc(st.main ? st.main.name : "nghệ sĩ chính")} theo thời gian thực.`, "photo-track.jpg", "Trên đường đua", "r")}
    <div class="grid ${STATIC ? "" : "g2"}">
      ${STATIC ? "" : `<div class="card">
        <h3 class="card-title">Thêm đối thủ (nhiều người một lúc)</h3>
        <p class="muted" style="margin-top:-6px;font-size:13.5px">Mỗi dòng một người: link Spotify nghệ sĩ, link bài hát, hoặc gõ tên (VD: <i>tlinh</i>).</p>
        <textarea class="input" id="rivalInput" placeholder="https://open.spotify.com/artist/...&#10;Hoàng Dũng&#10;Low G"></textarea>
        <div class="row" style="margin-top:10px"><button class="btn" id="rivalAdd">Thêm đối thủ</button><span class="faint" id="rivalMsg" style="font-size:13px"></span></div>
        <div style="margin-top:14px"><input class="input" id="rivalSearch" placeholder="Hoặc tìm nhanh trên Spotify…"><div class="list" id="rivalResults"></div></div>
      </div>`}
      <div class="card">
        <h3 class="card-title">Quy tắc cảnh báo</h3>
        <div class="list">
          <div class="list-item"><span class="tag overtaken">ĐÃ VƯỢT MẶT</span><div class="t" style="white-space:normal">Đối thủ có nhiều stream hơn</div><span></span></div>
          <div class="list-item"><span class="tag danger">NGUY HIỂM</span><div class="t" style="white-space:normal">Khoảng cách ≤ <b class="num">${fmt(set.danger_gap)}</b></div><span></span></div>
          <div class="list-item"><span class="tag potential">TIỀM NĂNG</span><div class="t" style="white-space:normal">Khoảng cách ${fmt(set.danger_gap)} – ${fmt(set.potential_gap)}</div><span></span></div>
          <div class="list-item"><span class="tag safe">CHƯA CÓ VẤN ĐỀ</span><div class="t" style="white-space:normal">Khoảng cách &gt; <b class="num">${fmt(set.potential_gap)}</b></div><span></span></div>
        </div>
        <p class="faint" style="font-size:12.5px;margin-bottom:0">Danh sách đối thủ = <b>Top ${set.auto_rival_top} Vpop theo tổng stream mới nhất</b> (tự cập nhật mỗi lần quét) + bất kỳ ai cách ≤ ${fmt(set.potential_gap)} + người bạn tự thêm. Người bạn xoá sẽ không tự quay lại. ${STATIC ? "Ai vào vùng nguy hiểm/vượt mặt, bạn nhận thông báo riêng ngay." : `Đổi ngưỡng trong <a href="#/cai-dat">Cài đặt</a>; ai vào vùng nguy hiểm/vượt mặt, app báo ngay.`}</p>
      </div>
    </div>
    <div class="section"><div class="table-wrap"><table>
      <thead><tr><th>Đối thủ</th><th class="r">Tổng stream</th><th class="r">Đứng tên đầu</th><th class="r">Khoảng cách</th><th>Vùng</th><th class="r">Monthly listeners</th><th class="r">Stream/ngày</th><th>Dự kiến vượt</th><th>Đối chiếu</th>${STATIC ? "" : "<th></th>"}</tr></thead>
      <tbody>${st.rivals.map((r) => `<tr class="clickable" data-artist="${r.id}">
        <td><div class="song-cell" style="min-width:190px">${avatar(r.image, r.name)}<div><b>${esc(r.name)}</b><small><i style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${r.color}"></i> ${r.track_count ? fmt(r.track_count) + " bài" : "đang đếm…"} · ${r.auto ? "Top " + st.settings.auto_rival_top + " tự động" : "bạn thêm"} · ${fmtDT(r.last_checked_at)}</small>${rivalHistoryButton(r)}</div></div></td>
        <td class="r num"><b>${fmt(r.total)}</b></td>
        <td class="r num">${fmt(r.lead)}</td>
        <td class="r num">${isNum(r.gap) ? (r.gap < 0 ? `<span class="down">vượt ${fmt(-r.gap)}</span>` : fmt(r.gap)) : "—"}</td>
        <td>${zoneTag(r.zone)}</td>
        <td class="r num">${fmt(r.monthly_listeners)}</td>
        <td class="r num">${isNum(r.rate) ? fmt(r.rate) : "—"}</td>
        <td>${r.overtake_at ? `<span class="down">~${fmtDate(r.overtake_at)}</span>` : `<span class="faint">—</span>`}</td>
        <td>${refLinks(r)}</td>
        ${STATIC ? "" : `<td style="white-space:nowrap"><button class="btn ghost sm" data-main="${r.id}" title="Đặt làm nghệ sĩ chính">★</button> <button class="btn ghost sm" data-remove="${r.id}">Xoá</button></td>`}
      </tr>`).join("") || `<tr><td colspan="10"><div class="empty">Chưa có đối thủ nào.</div></td></tr>`}</tbody>
    </table></div>
    ${src([["Spotify (từng nghệ sĩ)", "https://open.spotify.com/"], ["Đối chiếu: app.artist.tools", artistTools()]])}</div>
  </section>`;
}
function afterRivals() {
  const add = $("#rivalAdd");
  if (!add) return;
  add.onclick = async () => {
    const v = $("#rivalInput").value.trim();
    if (!v) return;
    add.disabled = true;
    $("#rivalMsg").textContent = "Đang tìm trên Spotify…";
    try {
      const r = await api("/api/artists", { method: "POST", body: { input: v, role: "rival" } });
      $("#rivalMsg").textContent = `Đã thêm ${r.added.length}${r.errors.length ? ` · lỗi: ${r.errors.map((e) => e.input + " (" + e.error + ")").join("; ")}` : ""}`;
      if (r.added.length) { toast({ title: `Đã thêm: ${r.added.map((a) => a.name).join(", ")}`, body: "Đang đếm stream, vài phút sẽ có số liệu.", level: "success" }); await refreshState(); }
    } catch (e) { $("#rivalMsg").textContent = e.message; }
    add.disabled = false;
  };
  const search = $("#rivalSearch");
  search.oninput = debounce(async () => {
    const q = search.value.trim();
    if (q.length < 2) { $("#rivalResults").innerHTML = ""; return; }
    try {
      const r = await api(`/api/search?q=${encodeURIComponent(q)}`);
      $("#rivalResults").innerHTML = r.results.map((a) => `<div class="list-item">${avatar(a.image)}<div class="t">${esc(a.name)}</div><button class="btn sm" data-addid="${a.id}">+ Theo dõi</button></div>`).join("") || `<div class="empty">Không thấy</div>`;
      $$("[data-addid]").forEach((b) => (b.onclick = async () => {
        b.disabled = true;
        await api("/api/artists", { method: "POST", body: { inputs: [b.dataset.addid], role: "rival" } });
        toast({ title: "Đã thêm đối thủ", level: "success" });
        await refreshState();
      }));
    } catch (e) { $("#rivalResults").innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  }, 400);
  $$("[data-remove]").forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation();
    if (!confirm("Bỏ theo dõi đối thủ này?")) return;
    await api(`/api/artists/${b.dataset.remove}`, { method: "DELETE" });
    await refreshState();
  }));
  $$("[data-main]").forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation();
    if (!confirm("Đặt người này làm nghệ sĩ chính?")) return;
    await api(`/api/artists/${b.dataset.main}/main`, { method: "POST" });
    await refreshState();
  }));
}

/* ============================================================ top vpop */
async function pageTop() {
  const data = await api("/api/leaderboard");
  const rows = data.rows;
  const top = rows.filter((r) => isNum(r.value)).slice(0, 5);
  return `<section class="page">
    ${pageHead("Top 5", "Vpop.", "Nghệ sĩ Vpop có tổng stream Spotify cao nhất.", "photo-stadium.jpg", "Khán đài chờ đợi")}
    <div class="podium">${top.map((r, i) => `<div class="pod ${i === 0 ? "first" : ""} clickable" data-artist="${r.id}"><div class="place">${i + 1}</div>${r.image ? `<img src="${esc(r.image)}" alt="">` : ""}<b>${esc(r.name)}</b><div class="v num">${fmt(r.value)}</div><div class="faint" style="font-size:12px">stream</div></div>`).join("") || `<div class="empty">Đang đếm…</div>`}</div>
    <div class="section">
      <div class="row" style="margin-bottom:12px"><h3 class="h3">Bảng đầy đủ</h3><span class="spacer"></span>
        ${STATIC ? "" : `<input class="input" id="poolInput" placeholder="Thêm nghệ sĩ Vpop vào bảng (link/tên)" style="max-width:320px"><button class="btn sm" id="poolAdd">Thêm</button>`}</div>
      <div class="table-wrap"><table><thead><tr><th>#</th><th>Nghệ sĩ</th><th class="r">Tổng stream</th><th class="r">Monthly listeners</th><th class="r">Bài hát</th><th>Đếm lúc</th>${STATIC ? "" : "<th></th>"}</tr></thead>
      <tbody>${rows.map((r) => `<tr class="clickable" data-artist="${r.id}">
        <td><span class="rank ${r.rank && r.rank <= 5 ? "top" : ""}">${r.rank || "—"}</span></td>
        <td><div class="song-cell" style="min-width:160px">${avatar(r.image)}<b>${esc(r.name)}</b>${r.is_main ? ` <span class="tag overtaken">GOAT</span>` : r.role === "rival" && !NEUTRAL ? ` <span class="pill">Đối thủ</span>` : ""}</div></td>
        <td class="r num"><b>${isNum(r.value) ? fmt(r.value) : r.scan_state === "skipped" ? `<span class="faint">≥ ${fmt(r.top10_sum)}</span>` : "đang đếm…"}</b></td>
        <td class="r num">${fmt(r.monthly_listeners)}</td><td class="r num">${fmt(r.track_count)}</td>
        <td class="faint" style="font-size:12.5px;white-space:nowrap">${fmtDT(r.last_scan_at)}</td>
        ${STATIC ? "" : `<td>${r.role === "pool" ? `<button class="btn ghost sm" data-track="${r.id}">+ Đối thủ</button>` : ""}</td>`}</tr>`).join("")}</tbody></table></div>
      ${src([["Spotify (từng nghệ sĩ)", "https://open.spotify.com/"], ["Đối chiếu: app.artist.tools", artistTools()]])}
    </div>
  </section>`;
}
function afterTop() {
  $$("[data-track]").forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation();
    b.disabled = true;
    await api("/api/artists", { method: "POST", body: { inputs: [b.dataset.track], role: "rival" } });
    toast({ title: "Đã thêm vào danh sách đối thủ", level: "success" });
    await refreshState();
  }));
  const add = $("#poolAdd");
  if (!add) return;
  add.onclick = async () => {
    const v = $("#poolInput").value.trim();
    if (!v) return;
    add.disabled = true;
    try {
      const r = await api("/api/artists", { method: "POST", body: { input: v, role: "pool" } });
      toast({ title: `Đã thêm ${r.added.map((a) => a.name).join(", ") || "0 nghệ sĩ"} vào bảng Top Vpop`, body: r.errors.map((e) => e.error).join("; "), level: r.added.length ? "success" : "warning" });
      render(true);
    } catch (e) { toast({ title: e.message, level: "warning" }); }
    add.disabled = false;
  };
}

/* ============================================================== records */
async function pageRecords() {
  let data;
  try { data = await api("/api/records"); } catch (e) { data = null; }
  // Every row: name + 2 one-line details, so all rows (and side-by-side boards) have the same height.
  const board = (title, rows, valueKey, sub, emptyText = "Đang thu thập dữ liệu…") => card(title, rows && rows.length ? `<div class="list board">${rows.map((r, i) => `
    <div class="list-item ${r.artist_id || r.track_id ? "clickable" : ""}" ${r.track_id ? `data-song="${r.track_id}"` : r.artist_id ? `data-artist="${r.artist_id}"` : ""}>
      <span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span>
      <div class="board-who">${r.image ? `<img class="avatar" src="${esc(r.image)}" alt="" loading="lazy">` : `<span class="avatar"></span>`}<div style="min-width:0"><div class="t">${esc(r.name)}</div>${sub(r).map((line) => `<div class="s">${line}</div>`).join("")}</div></div>
      <b class="num">${fmt(r[valueKey])}</b></div>`).join("")}</div>` : `<div class="empty">${emptyText}</div>`);
  const d = data || {};
  const srcLine = (name, url) => `nguồn: ${url ? `<a class="src-link" href="${esc(url)}" target="_blank" rel="noopener">${esc(name)} ↗</a>` : esc(name)}`;
  const lbl = (word) => `<span class="lbl">${word} </span>`; // hidden on phones so the full date fits
  const peakSub = (r) => [r.when ? "đạt " + esc(r.when) : r.ts ? (r.manual ? "ngày " + fmtDate(r.ts) : "đạt " + fmtDT(r.ts)) : "không rõ ngày", srcLine(r.source, r.source_url)];
  const people = [S.state.main, ...S.state.rivals].filter(Boolean);
  const wait24 = "Chờ Spotify cập nhật lượt nghe (thường 1 lần/ngày) — sau đó bảng tự có số.";
  return `<section class="page">
    ${pageHead("Kỷ lục", "Vpop.", "Top 5 các chỉ số lớn nhất của Vpop trên Spotify.", "photo-collage.jpg", "Những mảnh ghép")}
    ${noteBox([
      "Spotify chỉ công bố số <b>hiện tại</b>.",
      ["<b>Peak monthly listeners</b> = số cao nhất trong:", [
        "số đỉnh do <b>kworb.net</b> ghi nhận hằng ngày từ Spotify (từ 03/2023, đối chiếu ảnh lưu trang Spotify trên Wayback Machine)",
        `lịch sử 28 ngày của MusicMetricsVault${d.ml_history_since ? ` (từ ${fmtDate(d.ml_history_since)})` : ""}`,
        `số app tự ghi nhận (từ ${fmtDT(d.since)})`,
        STATIC ? "" : "kỷ lục bạn nhập ở ô bên dưới",
      ]],
      "Thời điểm đạt peak monthly listeners là ước tính theo tháng.",
      "<b>Stream 24h qua</b> tính từ các lần Spotify cập nhật kể từ khi app chạy.",
      `<b>Peak 24h stream</b> = số stream cao nhất mà mỗi bài Vpop từng đạt trong 1 ngày tại Việt Nam, theo bảng xếp hạng Spotify Top 200 Việt Nam hằng ngày${d.peak24_chart_to ? ` (tới ngày ${isoDate(d.peak24_chart_to)})` : ""}, kèm ngày đạt đỉnh.`,
    ])}
    <div class="grid g2" style="margin-top:18px">
      ${board("🎧 Top 5 Monthly Listeners hiện tại", d.ml_now, "value", (r) => [`${lbl("cập nhật")}${fmtDT(r.ts)}`, srcLine("Spotify", spotifyArtist(r.artist_id))])}
      ${board("👑 Peak Monthly Listeners", d.ml_peak, "value", peakSub)}
      ${board("🔥 Nghệ sĩ nhiều stream nhất", d.artists_total, "value", (r) => [`${fmt(r.track_count)} bài trên Spotify`, `${lbl("đếm lúc")}${fmtDT(r.ts)}`])}
      ${board("💿 Bài hát nhiều stream nhất Spotify", d.songs_total, "value", (r) => [esc(r.artist_names || ""), `${lbl("cập nhật")}${fmtDT(r.ts)}`])}
      ${board("⚡ Stream cao nhất trong 24h qua", d.songs_24h, "value", (r) => [esc(r.artist_names || ""), `${lbl("cập nhật")}${fmtDT(r.ts)}`], wait24)}
      ${board("🏆 Peak 24h stream", d.songs_peak24, "value", (r) => [esc(r.artist_names || ""), r.date ? `${lbl("đạt đỉnh")}ngày ${isoDate(r.date)}` : `<span class="faint">chưa rõ ngày đạt đỉnh</span>`], "Đang lấy kỷ lục từ bảng xếp hạng Spotify Việt Nam…")}
    </div>
    ${STATIC ? "" : `<div class="card" style="margin-top:18px">
      <h3 class="card-title">Nhập kỷ lục monthly listeners từ nguồn khác</h3>
      <div class="grid g4" style="align-items:end">
        <div class="field"><label>Nghệ sĩ</label><select class="input" id="pkArtist">${people.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select></div>
        <div class="field"><label>Peak (số chính xác)</label><input class="input num" id="pkValue" placeholder="VD 2.485.123" inputmode="numeric"></div>
        <div class="field"><label>Ngày đạt</label><input class="input" id="pkDate" type="date"></div>
        <div class="field"><label>Nguồn</label><input class="input" id="pkSource" value="app.artist.tools"></div>
      </div>
      <div class="row" style="margin-top:12px"><button class="btn" id="pkSave">Lưu kỷ lục</button><button class="btn ghost" id="pkClear">Xoá kỷ lục đã nhập</button><span class="faint" id="pkMsg" style="font-size:13px"></span></div>
    </div>`}
    ${src([["Spotify (monthly listeners & playcount)", "https://open.spotify.com/"], ["kworb.net (đỉnh monthly listeners)", "https://kworb.net/spotify/listeners.html"], ["MusicMetricsVault (lịch sử ML)", "https://www.musicmetricsvault.com/"], ["Spotify Charts Việt Nam (Peak 24h)", "https://charts.spotify.com/charts/view/regional-vn-daily/latest"], ["kworb.net (Peak 24h)", "https://kworb.net/spotify/country/vn_daily_totals.html"], ["Đối chiếu: app.artist.tools", artistTools()]])}
  </section>`;
}
function afterRecords() {
  if (!$("#pkSave")) return;
  const send = async (value) => {
    const id = $("#pkArtist").value;
    try {
      await api(`/api/artists/${id}/peak`, { method: "POST", body: { value, date: $("#pkDate").value, source: $("#pkSource").value } });
      toast({ title: value ? "Đã lưu kỷ lục peak" : "Đã xoá kỷ lục đã nhập", level: "success" });
      render(true);
    } catch (e) { $("#pkMsg").textContent = e.message; }
  };
  $("#pkSave").onclick = () => {
    const v = $("#pkValue").value.replace(/[^\d]/g, "");
    if (!v) { $("#pkMsg").textContent = "Nhập số monthly listeners nhé"; return; }
    send(v);
  };
  $("#pkClear").onclick = () => send("");
}

/* ============================================================= TikTok */
const TT_ROOT = "https://www.tiktok.com", TT_OWN = "capyboiii_7";
const TT_ICON = {
  works: "M4 5h11a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Zm12 5 5-3v10l-5-3", accounts: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 8c0-4 4-6 8-6s8 2 8 6",
  views: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", likes: "M12 20S3 14.5 3 8.8A4.8 4.8 0 0 1 12 6.500a4.8 4.8 0 0 1 9 2.300C21 14.5 12 20 12 20Z",
  comments: "M12 4c5 0 9 3.2 9 7.500S17 19 12 19c-1 0-2-.1-3-.4L4 21l1-4c-1.3-1.4-2-3.3-2-5.500C3 7.2 7 4 12 4Z", shares: "M13 5l8 7-8 7v-4c-5 0-8 1.5-10 4 .5-5 4-9 10-10V5Z", saves: "M6 3h12v18l-6-5-6 5V3Z",
};
const ttIcon = (k) => `<svg class="tt-ico tt-${k}" viewBox="0 0 24 24" aria-hidden="true"><path d="${TT_ICON[k]}"/></svg>`;
const TT_FIELDS = { views: "Lượt xem", likes: "Lượt thích", comments: "Bình luận", shares: "Chia sẻ", saves: "Lượt lưu" };
const TT_SORT = { at: "Mới nhất", gain: "Tăng view 24 giờ", ...TT_FIELDS };
const TT_PAGE = 24;
let ttHours = 24, ttTopic = "", ttSort = "at", ttLimit = TT_PAGE, ttAds = false, ttTalkAll = false;
const TT_TALK = 12, TT_TALK_MAX = 30; // posts about him: shown at first, after "Xem thêm"
const ttUrl = (v) => `${TT_ROOT}/@${encodeURIComponent(v.handle)}/video/${encodeURIComponent(v.id)}`;
const ttTagUrl = (name) => `${TT_ROOT}/tag/${encodeURIComponent(name)}`;
const ttLink = (url, label) => `<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">${label}</a>`;
const ttTime = (v) => (isNum(v.duration) ? `${pad(Math.floor(v.duration / 60))}:${pad(v.duration % 60)}` : "");
const ttInter = (v) => (v.likes || 0) + (v.comments || 0) + (v.shares || 0);
const ttFold = (s) => s.normalize("NFD").toLowerCase().replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/[^a-z0-9]/g, "");
// TikTok rounds views, likes and shares; comments and saves are exact.
const ttApprox = (v, k) => k !== "comments" && k !== "saves" && isApprox(v[k], v.rounded);
const ttNum = (v, k) => (isNum(v[k]) ? `${ttApprox(v, k) ? "≈ " : ""}${fmt(v[k])}` : NA);
const ttGain = (n, approx = false) => (isNum(n) && n !== 0 ? `<span class="${n > 0 ? "up" : "down"}">${approx ? "≈ " : ""}${signed(n)}</span>` : "");
const ttSum = (rows, k) => rows.reduce((n, v) => n + (v[k] || 0), 0);

function ttTotals(rows, extra = "") {
  const cell = (k, label, value) => `<div>${ttIcon(k)}<span><small>${label}</small><b class="num">${value}</b></span></div>`;
  return `<div class="tt-totals">${cell("works", "Số video", fmt(rows.length))}${extra}${Object.entries(TT_FIELDS).map(([k, label]) =>
    cell(k, label, rows.length ? `${rows.some((v) => ttApprox(v, k)) ? "≈ " : ""}${fmt(ttSum(rows, k))}` : NA)).join("")}</div>`;
}
// How many of the channel's videos reached a million, out of TikTok's own count of videos (some have no readable numbers).
function ttMillions(own, closed, total) {
  const hidden = total - own.length - closed, out = [closed && `${fmt(closed)} video chưa đọc được số`, hidden > 0 && `${fmt(hidden)} video TikTok có đếm nhưng không có trong danh sách công khai`].filter(Boolean);
  const cell = (k, label) => {
    const n = own.filter((v) => v[k] >= 1e6).length, share = total ? n / total * 100 : 0;
    return `<div class="tt-mark">${ttIcon(k)}<span><small>${label}</small><b class="num">${fmt(n)}<em> / ${fmt(total)} video</em></b>
      <i class="tt-share" aria-hidden="true"><i style="width:${share.toFixed(1)}%"></i></i><small class="num">${share.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}% tổng số video</small></span></div>`;
  };
  return `<div class="tt-marks">${cell("likes", "Số lượng video <span>trên 1M tim</span>")}${cell("views", "Số lượng video <span>trên 1M view</span>")}</div>
    ${out.length ? `<p class="faint tt-when">Chưa tính vào hai mốc trên: ${out.join(" và ")}.</p>` : ""}`;
}
function ttPoster(v, inside) {
  return `<span class="tt-poster">${v.cover ? `<img src="${esc(v.cover)}" alt="" loading="lazy">` : ""}${inside}</span>`;
}
function ttCard(v, { who = false, rank = 0 } = {}) {
  const g = v.gain || {};
  const gains = [["views", "view"], ["likes", "thích"], ["comments", "bình luận"]].filter(([k]) => g[k] > 0)
    .map(([k, label]) => `${ttGain(g[k], ttApprox(v, k))} ${label}`);
  return `<a class="tt-clip" href="${esc(ttUrl(v))}" target="_blank" rel="noopener noreferrer" title="${esc(v.text || "")}">
    ${ttPoster(v, `${v.ad ? `<i class="tt-ad">AD</i>` : ""}${rank ? `<i class="tt-rank">#${rank}</i>` : ""}<i class="tt-pill l">${fmtDate(v.at)}</i>${ttTime(v) ? `<i class="tt-pill r">${ttTime(v)}</i>` : ""}`)}
    <span class="tt-body">${who ? `<b class="tt-who">@${esc(v.handle)}</b>` : ""}<span class="tt-line">${esc(v.text || "Không có mô tả")}</span>
      ${v.stance ? `<span class="tt-why"><i class="tt-mood ${v.stance.is}">${v.stance.is}</i>${v.stance.at && VAULT.data ? `<small class="faint">bạn đã chỉnh</small>` : v.stance.why ? `<small class="faint">${esc(v.stance.why)}</small>` : ""}</span>` : ""}
      <span class="tt-stats">${Object.entries(TT_FIELDS).map(([k, label]) => `<span title="${label}">${ttIcon(k)}<span class="num">${ttNum(v, k)}</span></span>`).join("")}</span>
      ${gains.length ? `<small class="tt-gain">${gains.join(" · ")} <em>${v.span >= 86000 ? "trong 24 giờ" : `sau ${spanVi(v.span)}`}</em></small>` : ""}
      <small class="faint">${v.by_hand ? "Số nhập tay, xem trong app TikTok lúc " : ""}${fmtDT(v.checked)}</small></span></a>`;
}
// A video TikTok only opens in Vietnam: in its place in the list, without numbers.
function ttClosed(v) {
  return `<a class="tt-clip" href="${esc(ttUrl(v))}" target="_blank" rel="noopener noreferrer">
    ${ttPoster(v, `<span class="tt-closed"><b>${v.login ? "Phải đăng nhập TikTok mới xem được" : "Chỉ xem được tại Việt Nam"}</b>Bấm để mở trên TikTok ↗</span><i class="tt-pill l">${fmtDate(v.at)}</i>`)}
    <span class="tt-body"><span class="tt-line">${isNum(v.comments) ? "App mới đọc được số bình luận" : "App chưa đọc được số"}</span>
      <span class="tt-stats">${Object.entries(TT_FIELDS).map(([k, label]) => `<span title="${label}">${ttIcon(k)}<span class="${isNum(v[k]) ? "num" : "faint"}">${ttNum(v, k)}</span></span>`).join("")}</span></span></a>`;
}
// What people say most under a video: three words below its card, all of them (bigger = said by more people) in a window.
function ttSaid(v, card) {
  const t = v.talk, w = t?.words || [];
  return `<div class="tt-cell">${card}${w.length ? `<button class="tt-say" data-talk="${esc(v.id)}" title="Xem từ khoá trong bình luận"><small>Bình luận nhắc nhiều ›</small><b>${w.slice(0, 3).map(([x]) => esc(x)).join(" · ")}</b></button>`
    : `<span class="tt-say"><small>Bình luận nhắc nhiều</small><span class="faint">${t ? "Chưa có từ nào lặp lại" : "Đang chờ đọc"}</span></span>`}</div>`;
}
// A word cloud, for every platform: [[word, people]], the most said first. The biggest sits in the exact middle and each
// next word takes the first free place on a spiral around it. Call placeCloud() once the list is on the page.
function wordCloud(words) {
  const max = words[0][1], min = words[words.length - 1][1];
  return `<ul class="tt-cloud">${words.map(([w, n], i) => `<li class="c${i % 5}" style="--k:${max > min ? (((n - min) / (max - min)) ** 0.8).toFixed(3) : 0.5}">${esc(w)}</li>`).join("")}</ul>`;
}
function placeCloud() {
  const box = $(".tt-cloud");
  if (!box) return;
  const W = box.clientWidth - 16, wide = Math.min(2.1, Math.max(0.8, W / 330)), gap = 5, set = [];
  let half = 0;
  $$("li", box).forEach((li, i) => {
    li.style.fontSize = "";
    const fit = W / li.offsetWidth;
    if (fit < 1) li.style.fontSize = `${Math.floor(parseFloat(getComputedStyle(li).fontSize) * fit)}px`;
    const w = li.offsetWidth / 2 + gap, h = li.offsetHeight / 2 + 1;
    let x = 0, y = 0;
    for (let t = 0; t < 4000; t++) {
      const r = t * 0.35, angle = i * 2.4 + t * 0.12; // each word starts on another side
      x = r * wide * Math.cos(angle) / 2; y = r * Math.sin(angle) / 2;
      if (Math.abs(x) + w - gap <= W / 2 && !set.some((o) => Math.abs(o.x - x) < o.w + w && Math.abs(o.y - y) < o.h + h)) break;
    }
    set.push({ x, y, w, h });
    half = Math.max(half, Math.abs(y) + h);
    li.style.left = `calc(50% + ${x.toFixed(1)}px)`;
    li.style.top = `calc(50% + ${y.toFixed(1)}px)`;
  });
  box.style.height = `${Math.ceil(half * 2 + 36)}px`;
}
addEventListener("resize", placeCloud);
// Keywords outside TikTok (tracker/talk.py): one line below a post in a table, the whole cloud in its window.
const talkLine = (t) => (t?.words?.length ? `<span class="talk-line"><span class="faint">Bình luận nhắc nhiều${t.read < 50 ? ` (trong ${fmt(t.read)} bình luận)` : ""}:</span> <b>${t.words.slice(0, 3).map(([x]) => esc(x)).join(" · ")}</b></span>` : "");
function talkBox(t, how) {
  const body = !t ? `<p class="faint">Chưa đọc được bình luận của bài này.</p>`
    : !t.words.length ? `<p class="faint">Chưa có từ nào lặp lại trong ${fmt(t.read)} bình luận đọc được, lúc ${fmtDT(t.at)}.</p>`
    : `${wordCloud(t.words)}
    <p class="faint tt-when">Dựa trên <b class="num">${fmt(t.read)}</b> bình luận đọc được${isNum(t.total) && t.total >= t.read ? ` trong tổng số <b class="num">${fmt(t.total)}</b>` : ""}, lúc ${fmtDT(t.at)}.</p>
    ${methodNote("", ["Từ càng to là càng nhiều người viết; một người viết nhiều lần chỉ tính một.", how,
    "Từ đệm (là, của, thì…), emoji, tên tài khoản và từ tục được bỏ ra. Máy tự gộp cụm từ nên đôi lúc có từ bị tách chưa trọn nghĩa."])}`;
  return `<h3 class="h3 talk-h">Từ khoá bình luận</h3>${body}`;
}
function ttCloud(v) {
  const t = v.talk;
  openModal(`<div class="eyebrow" style="margin:0;padding-right:44px">Từ khoá bình luận · ${fmtDate(v.at)}</div>
    <h3 class="h3 tt-cloud-of">${esc(v.text || "Không có mô tả")}</h3>
    ${wordCloud(t.words)}
    <p class="faint tt-when">Dựa trên <b class="num">${fmt(t.read)}</b> bình luận đọc được${isNum(t.total) ? ` trong tổng số <b class="num">${fmt(t.total)}</b>` : ""}, lúc ${fmtDT(t.at)}.</p>
    ${methodNote("", ["Từ càng to là càng nhiều người viết; một người viết nhiều lần chỉ tính một.",
    "App đọc khoảng 200 bình luận mà TikTok xếp lên đầu ở mỗi video, không phải tất cả, và không tính phần trả lời bên dưới từng bình luận.",
    "Từ đệm (là, của, thì…), emoji, tên tài khoản và từ tục được bỏ ra. Máy tự gộp cụm từ nên đôi lúc có từ bị tách chưa trọn nghĩa."])}
    ${nsSrc([["TikTok", ttUrl(v), "bình luận công khai của video"]])}`);
  placeCloud();
}
function ttBest(rows) {
  const list = ttAds ? rows : rows.filter((v) => !v.ad);
  const row = (ico, html) => `<span>${ico}<b class="num">${html}</b></span>`;
  return `<div class="tt-bar"><h3 class="h3">Video nổi bật nhất</h3>
      <label class="tt-switch"><input type="checkbox" id="ttAds" ${ttAds ? "checked" : ""}><i></i>Gồm video quảng cáo</label></div>
    <div class="tt-best">${[["views", "Nhiều lượt xem nhất"], ["likes", "Nhiều lượt thích nhất"], ["comments", "Nhiều bình luận nhất"], ["shares", "Nhiều chia sẻ nhất"]].map(([k, label]) => {
    const v = [...list].sort((a, b) => (b[k] || 0) - (a[k] || 0))[0];
    if (!v) return "";
    return `<div><h4>${label}</h4><a class="tt-clip" href="${esc(ttUrl(v))}" target="_blank" rel="noopener noreferrer">${ttPoster(v, `${v.ad ? `<i class="tt-ad">AD</i>` : ""}
      <span class="tt-over">${row(ttIcon("views"), ttNum(v, "views"))}${row(ttIcon("likes"), ttNum(v, "likes"))}${k === "comments" || k === "shares" ? row(ttIcon(k), ttNum(v, k)) : ""}
        ${row("<em>ER</em>", v.views ? pct(ttInter(v) / v.views, 1) : NA)}${ttTime(v) ? row("<em>◷</em>", ttTime(v)) : ""}${v.region ? row("<em>⚲</em>", esc(v.region)) : ""}</span>
      <span class="tt-cap"><small>${fmtWD(v.at)}</small><span>${esc(v.text || "")}</span><b>@${esc(v.handle)}</b></span>`)}</a></div>`;
  }).join("")}</div>`;
}
function ttChannel(d, net) {
  const all = d.channel, own = all.filter((v) => isNum(v.views)), closed = all.filter((v) => v.only_vn), login = all.filter((v) => v.login && !isNum(v.views)), vn = own.filter((v) => v.vn), hand = own.filter((v) => v.by_hand);
  const value = (v) => (ttSort === "gain" ? v.gain?.views ?? -1 : v[ttSort] ?? -1);
  const rows = [...own, ...closed, ...login].sort((a, b) => value(b) - value(a) || b.at - a.at);
  const left = rows.length - ttLimit;
  return `<div class="section tt-first" id="ttChannel">
    <div class="tt-bar"><h3 class="h3">Kênh của Sơn Tùng M-TP</h3>
      <span class="muted">${ttLink(`${TT_ROOT}/@${TT_OWN}`, `@${TT_OWN} ↗`)} · <b class="num">${na(net.followers)}</b> follower · <b class="num">${na(net.posts)}</b> video</span></div>
    ${ttTotals(own)}
    ${own.length ? ttMillions(own, closed.length + login.length, Math.max(net.posts || 0, all.length)) : ""}
    <p class="faint tt-when">Cả kênh đọc lúc ${d.full_at ? fmtDT(d.full_at) : NA} · video mới nhất đọc lúc ${d.checked ? fmtDT(d.checked) : NA}</p>
    ${own.length ? `${ttBest(own)}
    <div class="tt-bar"><h3 class="h3">Tất cả video</h3>
      <select class="input" id="ttSort" aria-label="Sắp xếp video">${Object.entries(TT_SORT).map(([k, label]) => `<option value="${k}" ${k === ttSort ? "selected" : ""}>${label}</option>`).join("")}</select></div>
    <div class="tt-grid">${rows.slice(0, ttLimit).map((v) => ttSaid(v, isNum(v.views) ? ttCard(v) : ttClosed(v))).join("")}</div>
    ${left > 0 ? `<div class="tt-more"><button class="btn ghost" id="ttMore">Xem thêm (còn ${fmt(left)} video)</button></div>` : ""}` : `<div class="empty">Chưa đọc được video của kênh.</div>`}
    ${nsSrc([["TikTok", `${TT_ROOT}/@${TT_OWN}`, "trang kênh công khai"]])}
    ${methodNote("", [
    "Bình luận và lượt lưu là số chính xác. Lượt xem, lượt thích, chia sẻ được TikTok làm tròn khi lớn: hiện kèm dấu ≈, nên phần tăng của các số này nhảy theo từng nấc.",
    "\"Bình luận nhắc nhiều\": bấm vào để xem đủ từ khoá của video đó, tính trên khoảng 200 bình luận mỗi video. Video mới đọc lại mỗi ngày trong tuần đầu, sau đó thưa dần.",
    "Video mới nhất cập nhật 30 phút/lần, cả kênh 3 giờ/lần. ER = (lượt thích + bình luận + chia sẻ) / lượt xem.",
    ...(vn.length ? [`${vn.length} video TikTok chỉ cho xem tại Việt Nam được đọc riêng, tối đa 2 lần/ngày: giờ đọc ghi ở từng video.`] : []),
    ...(closed.length ? [`${closed.length} video TikTok chỉ cho xem tại Việt Nam nên máy cập nhật (ở nước ngoài) không đọc được số, chưa tính vào tổng và "Video nổi bật nhất".`] : []),
    ...(hand.length ? [`${hand.length} video phải đăng nhập TikTok mới xem được: các số là số nhập tay từ ứng dụng TikTok (ghi rõ ngày giờ ở video), không tự tăng; riêng số bình luận vẫn tự đọc.`] : []),
    ...(login.length ? [`${login.length} video TikTok gắn nhãn nội dung hạn chế, phải đăng nhập mới xem được nên app không đọc được lượt xem, lượt thích, chưa tính vào tổng.`] : [])])}</div>`;
}

// What each recent post is about: the event, his songs named in it, and its other hashtags.
const TT_COMMON = /^(sontung|sontug|mtp|sky|skymtp|xuhuong|fyp|foryou|viral|trend|tiktok|video|capcut|music$|nhac|amnhac|vpop$|idol|concert$|edit|giaitri|hot$|vietnam$|hanoi$|xh$|yfest|viettelyfest)/;
function ttTopicsOf(v, songs) {
  const text = v.text || "", key = ttFold(text), out = new Map();
  if (key.includes("yfest")) out.set("yfest", "Y-Fest");
  if (key.includes("yfest") && key.includes("hanoi")) out.set("yfesthanoi", "Y-Fest Hà Nội");
  for (const song of songs) { const k = ttFold(song); if (k.length >= 7 && key.includes(k)) out.set(k, song); }
  for (const tag of text.toLowerCase().match(/#[\p{L}\d_]+/gu) || []) {
    const k = ttFold(tag);
    if (k.length > 3 && !TT_COMMON.test(k) && !out.has(k)) out.set(k, tag);
  }
  return out;
}
function ttTopicRows(rows, prior, d) {
  const topics = new Map(), totals = new Map([...d.topics, ...d.tags].filter((t) => isNum(t.videos)).map((t) => [ttFold(t.name), t]));
  for (const v of rows) for (const [k, name] of ttTopicsOf(v, d.songs)) {
    if (!topics.has(k)) topics.set(k, { key: k, name, items: [], before: 0, tag: totals.get(k) });
    topics.get(k).items.push(v);
  }
  for (const v of prior) for (const k of ttTopicsOf(v, d.songs).keys()) if (topics.has(k)) topics.get(k).before++;
  return [...topics.values()].filter((t) => t.items.length > 1 && new Set(t.items.map((v) => v.handle)).size > 1) // not a channel's own hashtag
    .sort((a, b) => b.items.length - a.items.length || ttSum(b.items, "views") - ttSum(a.items, "views")).slice(0, 10);
}
// How posts talk about him. Both pages show the tags; only the private one can change them.
const TT_MOODS = ["negative", "unknown", "neutral", "positive"];
let ttMood = "", ttCopyText = "";
/* The site is static: this device shows a change at once and keeps it until the published data has it. To publish it,
   the page opens GitHub's new-issue form filled in with the changes, encrypted with the private key; the next update
   reads the issue (tracker/tags.py). */
const ttCanTag = () => PRIVATE_PAGE && !!VAULT.data;
const ttPending = () => { try { return JSON.parse(localStorage.getItem("st_tt_tags")) || {}; } catch { return {}; } };
const ttSavePending = (all) => localStorage.setItem("st_tt_tags", JSON.stringify(all));
const TT_ISSUES = "https://github.com/lehanrilee/SonTung-tracking/issues/new";
function ttApplyPending(d) {
  if (!ttCanTag()) return;
  const all = {}, saved = ttPending();
  for (const v of d.videos) {
    const tag = saved[v.id];
    if (!tag || v.stance?.at >= tag.at) continue; // published: no longer waiting
    v.stance = { is: tag.is, at: tag.at };
    all[v.id] = nowSec() - tag.sent > 2700 ? { ...tag, sent: 0 } : tag; // two updates went by without it: ask again
  }
  ttSavePending(all);
}
// The link holds every change still waiting, so one that was not sent goes with the next.
async function ttTagState() {
  const box = $("#ttTagState"), waiting = Object.entries(ttPending()).sort((a, b) => a[1].sent - b[1].sent).slice(0, 60);
  if (!box) return;
  if (!waiting.length) { box.innerHTML = ""; return; }
  const sealed = JSON.stringify(await sealVault(waiting.map(([id, t]) => ({ id, is: t.is, at: t.at })), VAULT.key));
  const url = `${TT_ISSUES}?${new URLSearchParams({ title: "Cập nhật tag TikTok", body: "```\n" + sealed + "\n```" })}`;
  const fresh = waiting.filter(([, t]) => !t.sent).length;
  box.innerHTML = fresh
    ? `<b>${fresh} tag bạn đổi mới lưu trên máy này.</b> <button class="btn sm" id="ttSend">Đưa lên bản public ↗</button><br><span class="faint">Đổi xong hết rồi bấm một lần. Trang GitHub mở ra với nội dung đã mã hoá sẵn, bấm nút <b>Create</b> ở đó là xong.</span>`
    : `⏳ ${waiting.length} tag đang chờ lên bản public (15 đến 20 phút sau khi bấm Create trên GitHub). <button class="btn sm" id="ttSend">Chưa bấm Create? Mở lại ↗</button>`;
  $("#ttSend").onclick = () => ttGate(url, () => {
    const all = ttPending();
    for (const [id, t] of waiting) if (all[id]?.at === t.at) all[id].sent = nowSec();
    ttSavePending(all);
    ttTagState();
  });
}
/* A password before GitHub opens. Only its salted hash is published, inside the encrypted private data (secret
   TAG_PASSWORD; without it there is no question). It is an extra step: what protects the tags is that tracker/tags.py
   only takes issues from the repository's owner and collaborators. One mistake is allowed, the second locks for a while. */
const TT_LOCK = 6 * 3600;
async function ttPassOk(text) {
  const { salt, hash, rounds } = VAULT.data.tag_password;
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(text), "PBKDF2", false, ["deriveBits"]);
  const bits = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", salt: b64bytes(salt), iterations: rounds, hash: "SHA-256" }, k, 256));
  return btoa(String.fromCharCode(...bits)) === hash;
}
function ttWrong() {
  try {
    const w = JSON.parse(localStorage.getItem("st_tt_wrong"));
    if (w && nowSec() - w.at < TT_LOCK) return w;
  } catch { /* unreadable: start again */ }
  return { n: 0, at: 0 };
}
function ttGate(url, opened) {
  const open = () => {
    const tab = window.open(url, "_blank");
    if (tab) { tab.opener = null; opened(); }
    return !!tab;
  };
  if (!VAULT.data.tag_password) { open(); return; }
  const box = document.createElement("dialog");
  box.className = "tt-gate";
  box.setAttribute("aria-label", "Đưa tag lên bản public");
  box.innerHTML = `<form><label>Nhập mật khẩu<input class="input" type="password" autocomplete="off" required></label>
    <p class="tt-gate-no" role="alert"></p>
    <div class="tt-tools"><button class="btn">Tiếp tục</button><button class="btn ghost" type="button" data-leave>Đóng</button></div></form>`;
  const input = $("input", box), go = $("button", box);
  const refuse = () => {
    const w = ttWrong(), locked = w.n > 1;
    const until = new Date((w.at + TT_LOCK) * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    $(".tt-gate-no", box).innerHTML = w.n ? `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 1.8 20.5h20.4z" fill="#fff" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><path d="M12 9.5v5M12 17.6v.1" fill="none" stroke="#d90812" stroke-width="2.4" stroke-linecap="round"/></svg><span>BẠN KHÔNG CÓ QUYỀN CHỈNH SỬA</span> <span>CÁC THÔNG SỐ NÀY!</span>${locked ? `<small>Đã khoá, mở lại lúc ${until}.</small>` : ""}` : "";
    input.disabled = go.disabled = locked;
  };
  const pass = () => {
    box.innerHTML = '<p class="tt-gate-ok" role="status"><span>RILEE ĐÂY RỒI!</span> <span>VÀO THÔI!</span></p>';
    setTimeout(() => {
      if (!box.isConnected) return; // closed meanwhile
      if (open()) { box.close(); return; }
      box.insertAdjacentHTML("beforeend", `<a class="btn" target="_blank" rel="noopener noreferrer" href="${esc(url)}">Mở GitHub ↗</a>`); // the browser stopped the new tab
      $("a", box).onclick = () => setTimeout(() => { opened(); box.close(); }, 300);
    }, 2000);
  };
  $("[data-leave]", box).onclick = () => box.close();
  $("form", box).onsubmit = async (e) => {
    e.preventDefault();
    if (go.disabled) return;
    go.disabled = true;
    if (ttWrong().n < 2) {
      if (await ttPassOk(input.value.trim())) { localStorage.removeItem("st_tt_wrong"); pass(); return; }
      localStorage.setItem("st_tt_wrong", JSON.stringify({ n: ttWrong().n + 1, at: nowSec() }));
    }
    input.value = "";
    refuse();
    input.focus();
  };
  if (ttWrong().n > 1) refuse();
  box.onclose = () => box.remove();
  document.body.append(box);
  box.showModal();
}
async function ttSetTag(id, is) {
  ttSavePending({ ...ttPending(), [id]: { is, at: nowSec(), sent: 0 } });
  await render(true);
  toast({ title: `Đã đổi tag thành ${is}`, body: "Bấm \"Đưa lên bản public\" ở trên khi đổi xong.", level: "success" });
}
const ttTagged = (v, card) => (ttCanTag() && v.stance ? `<div class="tt-cell">${card}<label class="tt-edit">Đổi tag
  <select class="input" data-tag="${esc(v.id)}">${TT_MOODS.map((k) => `<option ${v.stance.is === k ? "selected" : ""}>${k}</option>`).join("")}</select></label></div>` : card);
function ttStances(list) {
  if (!list.some((v) => v.stance)) return "";
  return `<h4 class="tt-sub">Thái độ với Sơn Tùng</h4>
    <div class="tt-moods">${TT_MOODS.map((k) => {
    const rows = list.filter((v) => v.stance?.is === k);
    return `<button data-mood="${k}" class="${ttMood === k ? "on" : ""}" aria-pressed="${ttMood === k}"><i class="tt-mood ${k}">${k}</i><b class="num">${fmt(rows.length)} video</b><small class="num">${rows.some((v) => ttApprox(v, "views")) ? "≈ " : ""}${fmt(ttSum(rows, "views"))} lượt xem</small></button>`;
  }).join("")}</div>
    ${methodNote("", ["Chấm theo lời khen, chê dành cho Sơn Tùng trong caption và hashtag, không tính theo tim hay lượt xem. Chỉ đưa tin, không khen không chê là neutral.",
    "Unknown: giọng đùa, vừa khen vừa chê hoặc caption không đủ chữ, nên tự xem lại. Máy không nghe được lời nói và không đọc được chữ trên hình, nên clip chê mà caption không nói ra có thể nằm ở neutral hoặc unknown.",
    ...(ttCanTag() ? ["Đổi tag ngay dưới từng video. Tag bạn chọn được giữ nguyên ở các lần cập nhật sau và hiện cả trên bản public."] : [])])}${ttCanTag() ? `<p class="tt-state" id="ttTagState" role="status"></p>` : ""}`;
}
/* A one-sheet Excel file, without a library: an uncompressed zip of small XML parts.
   A cell is a text, a number, null, or { v, s: style, href }. Styles: see XLSX_STYLES. */
const XLSX_STYLES = { title: 1, head: 2, num: 3, approx: 4, wrap: 5, link: 6, negative: 7, positive: 8, neutral: 9, unknown: 10 };
function xlsxBlob(sheet, rows, widths, headRow) {
  const x = (s) => String(s).replace(/[^\t\n\r\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const col = (i) => String.fromCharCode(65 + i); // up to 26 columns
  const links = [];
  const body = rows.map((row, r) => `<row r="${r + 1}">${row.map((c, i) => {
    if (c === null || c === undefined || c === "") return "";
    const { v, s, href } = typeof c === "object" ? c : { v: c }, ref = col(i) + (r + 1), st = s ? ` s="${XLSX_STYLES[s]}"` : "";
    if (href) links.push([ref, href]);
    return isNum(v) ? `<c r="${ref}"${st}><v>${v}</v></c>` : `<c r="${ref}"${st} t="inlineStr"><is><t xml:space="preserve">${x(v)}</t></is></c>`;
  }).join("")}</row>`).join("");
  const X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", O = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", P = "http://schemas.openxmlformats.org/package/2006";
  const font = (color, extra = "") => `<font>${extra}<sz val="11"/><color rgb="FF${color}"/><name val="Calibri"/></font>`, fill = (c) => `<fill><patternFill patternType="solid"><fgColor rgb="FF${c}"/></patternFill></fill>`;
  const xf = (f, b, n = 0, more = "") => `<xf numFmtId="${n}" fontId="${f}" fillId="${b}" borderId="0" xfId="0" applyFont="1" applyFill="1" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top"${more}/></xf>`;
  const files = {
    "[Content_Types].xml": `${X}<Types xmlns="${P}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`,
    "_rels/.rels": `${X}<Relationships xmlns="${P}/relationships"><Relationship Id="rId1" Type="${O}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    "xl/workbook.xml": `${X}<workbook xmlns="${M}" xmlns:r="${O}"><sheets><sheet name="${x(sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>`,
    "xl/_rels/workbook.xml.rels": `${X}<Relationships xmlns="${P}/relationships"><Relationship Id="rId1" Type="${O}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="${O}/styles" Target="styles.xml"/></Relationships>`,
    "xl/styles.xml": `${X}<styleSheet xmlns="${M}"><numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;≈ &quot;#,##0"/></numFmts><fonts count="7">${font("000000")}${font("000000", "<b/>").replace('"11"', '"15"')}${font("FFFFFF", "<b/>")}${font("0563C1", "<u/>")}${font("FFFFFF", "<b/>")}${font("111111", "<b/>")}${font("B30009", "<b/>")}</fonts><fills count="7"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${["222222", "D90812", "117A3D", "FFFFFF", "FFD83D"].map(fill).join("")}</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="11">${[xf(0, 0), xf(1, 0), xf(2, 2), xf(0, 0, 3), xf(0, 0, 164), xf(0, 0, 0, ' wrapText="1"'), xf(3, 0), xf(4, 3), xf(4, 4), xf(5, 5), xf(6, 6)].join("")}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`,
    "xl/worksheets/sheet1.xml": `${X}<worksheet xmlns="${M}" xmlns:r="${O}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="${headRow}" topLeftCell="A${headRow + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${body}</sheetData>${links.length ? `<hyperlinks>${links.map(([ref], i) => `<hyperlink ref="${ref}" r:id="rId${i + 1}"/>`).join("")}</hyperlinks>` : ""}</worksheet>`,
    "xl/worksheets/_rels/sheet1.xml.rels": `${X}<Relationships xmlns="${P}/relationships">${links.map(([, href], i) => `<Relationship Id="rId${i + 1}" Type="${O}/hyperlink" Target="${x(href)}" TargetMode="External"/>`).join("")}</Relationships>`,
  };
  const te = new TextEncoder(), parts = [], index = [];
  const le = (...f) => { const b = new DataView(new ArrayBuffer(f.reduce((n, [, size]) => n + size, 0))); let o = 0; for (const [v, size] of f) { size === 2 ? b.setUint16(o, v, true) : b.setUint32(o, v, true); o += size; } return new Uint8Array(b.buffer); };
  const crc = (d) => { let c = ~0; for (const y of d) { c ^= y; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (c & 1 ? 0xEDB88320 : 0); } return ~c >>> 0; };
  let at = 0;
  for (const [name, text] of Object.entries(files)) {
    const n = te.encode(name), d = te.encode(text), meta = [[20, 2], [0x800, 2], [0, 2], [0, 2], [33, 2], [crc(d), 4], [d.length, 4], [d.length, 4], [n.length, 2], [0, 2]];
    index.push(le([0x02014b50, 4], [20, 2], ...meta, [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]), n);
    parts.push(le([0x04034b50, 4], ...meta), n, d);
    at += 30 + n.length + d.length;
  }
  const size = index.reduce((n, p) => n + p.length, 0), count = index.length / 2;
  return new Blob([...parts, ...index, le([0x06054b50, 4], [0, 2], [0, 2], [count, 2], [count, 2], [size, 4], [at, 4], [0, 2])], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}
// The report: every post that matches what is on screen (24/48 hours, topic, tag), not only the ones shown.
let ttExport = null;
function ttDownload({ list, topic, mood, hours, checked }) {
  const at = nowSec(), keys = Object.keys(TT_FIELDS);
  const n = (v, k) => (isNum(v[k]) ? { v: v[k], s: ttApprox(v, k) ? "approx" : "num" } : "N/A");
  const total = (k) => ({ v: ttSum(list, k), s: list.some((v) => ttApprox(v, k)) ? "approx" : "num" });
  const top = [
    [{ v: "Báo cáo TikTok: video nói về Sơn Tùng M-TP", s: "title" }],
    ["Xuất lúc", null, fmtDT(at)], ["Số liệu lúc", null, fmtDT(checked)],
    ["Bộ lọc", null, [`${hours} giờ qua`, topic && `chủ đề ${topic}`, mood ? `tag ${mood}` : "mọi tag"].filter(Boolean).join(" · ")],
    ["Số video", null, `${list.length} (${TT_MOODS.map((k) => `${k} ${list.filter((v) => v.stance?.is === k).length}`).join(" · ")})`], [],
    ["#", "Tag", "Gắn bởi", "Tài khoản", "Đăng lúc", "Caption", ...Object.values(TT_FIELDS), "Ghi nhận lúc", "Link"].map((v) => ({ v, s: "head" })),
  ];
  const rows = [...top, ...list.map((v, i) => [i + 1, v.stance ? { v: v.stance.is, s: v.stance.is } : "N/A", v.stance?.at ? "Người" : "Máy", { v: `@${v.handle}`, s: "link", href: `${TT_ROOT}/@${encodeURIComponent(v.handle)}` },
    fmtDT(v.at), { v: v.text || "Không có mô tả", s: "wrap" }, ...keys.map((k) => n(v, k)), fmtDT(v.checked), { v: ttUrl(v), s: "link", href: ttUrl(v) }]),
  [null, null, null, null, null, "Tổng", ...keys.map(total)], [],
  ["Nguồn: TikTok, video công khai có tên Sơn Tùng trong caption hoặc hashtag mà app tìm thấy, không phải toàn bộ TikTok. ≈ là số TikTok đã làm tròn."],
  ["Tag do máy gắn chỉ dựa vào caption và hashtag, không nghe lời nói và không đọc chữ trên hình."]];
  const d = new Date(at * 1000), name = `TikTok-Son-Tung-${[mood, `${hours}h`].filter(Boolean).join("-")}-${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}.xlsx`;
  const url = URL.createObjectURL(xlsxBlob("TikTok", rows, [5, 11, 9, 22, 17, 60, 13, 13, 11, 11, 11, 17, 62], top.length));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  toast({ title: `Đã xuất report ${fmt(list.length)} video`, body: name, level: "success" });
}
// The list as plain text, to report the posts or send them on.
const ttReport = (rows) => rows.map((v, i) => `${i + 1}. @${v.handle} · đăng ${fmtDT(v.at)}\n${ttUrl(v)}\n${["views", "likes", "comments", "shares"].map((k) => `${TT_FIELDS[k]}: ${ttApprox(v, k) ? "≈ " : ""}${isNum(v[k]) ? fmt(v[k]) : "N/A"}`).join(" · ")} (lúc ${fmtDT(v.checked)})${v.stance.why && !v.stance.at ? `\nLý do gắn ${v.stance.is}: ${v.stance.why}` : ""}\nCaption: ${v.text || "N/A"}`).join("\n\n");
function ttListening(d) {
  const now = d.checked || nowSec(), span = ttHours * 3600;
  const posts = d.videos.filter((v) => isNum(v.views) && v.handle !== TT_OWN);
  const rows = posts.filter((v) => now - v.at <= span), prior = posts.filter((v) => now - v.at > span && now - v.at <= 2 * span);
  const topics = ttTopicRows(rows, prior, d);
  const picked = topics.find((t) => t.key === ttTopic), all = picked ? picked.items : rows;
  const mood = all.some((v) => v.stance) ? ttMood : "", list = mood ? all.filter((v) => v.stance?.is === mood) : all;
  const sorted = [...list].sort((a, b) => ttInter(b) - ttInter(a)), top = sorted.slice(0, TT_TALK_MAX);
  ttExport = ttCanTag() && list.length ? { list: sorted, topic: picked?.name, mood, hours: ttHours, checked: d.checked } : null;
  ttCopyText = mood && ttCanTag() ? ttReport(top) : "";
  const users = (l) => new Set(l.map((v) => v.handle)).size;
  const sum = (l, k) => `${l.some((v) => ttApprox(v, k)) ? "≈ " : ""}${fmt(ttSum(l, k))}`;
  return `<div class="section" id="ttTalk">
    <div class="tt-bar"><h3 class="h3">TikTok đang nói gì về Sơn Tùng</h3>
      <div class="seg" id="ttHours">${[24, 48].map((h) => `<button data-hours="${h}" class="${ttHours === h ? "on" : ""}" aria-pressed="${ttHours === h}">${h} giờ qua</button>`).join("")}</div></div>
    ${ttTotals(list, `<div>${ttIcon("accounts")}<span><small>Tài khoản</small><b class="num">${fmt(users(list))}</b></span></div>`)}
    ${ttStances(all)}
    ${topics.length ? `<h4 class="tt-sub">Sơn Tùng đang được nhắc cùng</h4>
    <div class="table-wrap"><table class="tt-table"><thead><tr><th>Chủ đề</th><th class="r">Video</th><th class="r">${ttHours} giờ trước đó</th><th class="r">Tài khoản</th><th class="r">Lượt xem</th><th class="r">Lượt thích</th><th class="r">Bình luận</th><th class="r">Chia sẻ</th><th class="r">Hashtag trên toàn TikTok</th></tr></thead>
    <tbody>${topics.map((t) => `<tr class="${t === picked ? "on" : ""}"><td><button class="tt-topic" data-topic="${esc(t.key)}" aria-pressed="${t === picked}">${esc(t.name)}</button></td>
      <td class="r num"><b>${fmt(t.items.length)}</b></td><td class="r num">${fmt(t.before)}</td><td class="r num">${fmt(users(t.items))}</td>${["views", "likes", "comments", "shares"].map((k) => `<td class="r num">${sum(t.items, k)}</td>`).join("")}
      <td class="r num">${t.tag ? `${ttLink(ttTagUrl(t.tag.name), `#${esc(t.tag.name)} ↗`)}<br><small class="faint">${fmt(t.tag.videos)} video · ${fmt(t.tag.views)} lượt xem</small>` : NA}</td></tr>`).join("")}</tbody></table></div>` : ""}
    <div class="tt-bar"><h4 class="tt-sub">Top ${TT_TALK_MAX} video nhiều tương tác nhất${picked ? ` · ${esc(picked.name)}` : ""}${mood ? ` · ${mood}` : ""}</h4>${picked || mood || ttExport ? `<span class="tt-tools">${ttExport ? `<button class="btn sm" id="ttExport">Xuất report (${fmt(list.length)} video)</button>` : ""}${ttCopyText ? `<button class="btn ghost sm" id="ttCopy">Sao chép danh sách</button>` : ""}${picked || mood ? `<button class="btn ghost sm" id="ttClear">Bỏ lọc</button>` : ""}</span>` : ""}</div>
    ${top.length ? `<div class="tt-grid">${top.slice(0, ttTalkAll ? TT_TALK_MAX : TT_TALK).map((v, i) => ttTagged(v, ttCard(v, { who: true, rank: i + 1 }))).join("")}</div>
    ${top.length > TT_TALK ? `<div class="tt-more"><button class="btn ghost" id="ttTalkMore" aria-expanded="${ttTalkAll}">${ttTalkAll ? "Thu gọn" : `Xem thêm (còn ${top.length - TT_TALK} video)`}</button></div>` : ""}` : `<div class="empty">Chưa tìm thấy video ${mood || "nào"} trong ${ttHours} giờ qua.</div>`}
    ${nsSrc([["TikTok", ttTagUrl("sontungmtp"), "video công khai nhắc tới Sơn Tùng"]])}
    ${methodNote("", ["Video có tên Sơn Tùng trong caption hoặc hashtag, tìm thấy ở các kênh hay đăng về Sơn Tùng và qua hashtag, không phải toàn bộ TikTok. Bấm vào chủ đề để lọc video bên dưới.",
    "Chủ đề lấy từ tên sự kiện, tên bài hát và hashtag xuất hiện ở ít nhất 2 tài khoản. Một video có thể thuộc nhiều chủ đề. Tìm video mới 1 giờ/lần."])}</div>`;
}
function ttMusic(d) {
  const gain = (g, approx) => (g ? `${ttGain(g.gain, approx) || "0"}${g.span < 86000 ? `<br><small class="faint">sau ${spanVi(g.span)}</small>` : ""}` : `<span class="faint">${NA}</span>`);
  const sounds = [...d.sounds].sort((a, b) => (b.count ?? -1) - (a.count ?? -1));
  const tags = [...d.tags].sort((a, b) => (b.videos ?? -1) - (a.videos ?? -1));
  const at = (r) => `<small class="faint">${r.at ? fmtDT(r.at) : NA}</small>`;
  const note = (label) => `<div class="src">${label}</div>`;
  return `<div class="section" id="ttSounds"><h3 class="h3">Sound của Sơn Tùng</h3>
    <div class="table-wrap"><table class="tt-table"><thead><tr><th>#</th><th>Bài hát</th><th class="r">Số video</th><th class="r">Tăng 24 giờ</th><th class="r">Ghi nhận</th></tr></thead>
    <tbody>${sounds.map((s, i) => `<tr><td><span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span></td>
      <td><div class="song-cell">${s.cover ? `<img loading="lazy" alt="" src="${esc(s.cover)}">` : ""}${ttLink(`${TT_ROOT}/music/-${encodeURIComponent(s.id)}`, `${esc(s.title)} ↗`)}</div></td>
      <td class="r num"><b>${s.count >= 10000 ? "≈ " : ""}${na(s.count)}</b></td><td class="r num">${gain(s.gain, s.count >= 10000)}</td><td class="r num">${at(s)}</td></tr>`).join("")}</tbody></table></div>
    ${nsSrc([["TikTok", `${TT_ROOT}/@${TT_OWN}`, "trang nhúng chính thức của từng sound"]])}
    ${methodNote("", ["Số video dùng sound chính thức của bài. Từ 10.0 video trở lên TikTok làm tròn nên có dấu ≈. Một bài có thể có thêm sound do người dùng tự đăng, không tính ở đây."])}</div>
  <div class="section" id="ttTags"><h3 class="h3">Hashtag về Sơn Tùng</h3>
    <div class="table-wrap"><table class="tt-table"><thead><tr><th>Hashtag</th><th class="r">Số video</th><th class="r">Tăng 24 giờ</th><th class="r">Lượt xem</th><th class="r">Tăng 24 giờ</th><th class="r">Ghi nhận</th></tr></thead>
    <tbody>${tags.map((t) => `<tr><td>${ttLink(ttTagUrl(t.name), `#${esc(t.name)} ↗`)}</td><td class="r num"><b>${na(t.videos)}</b></td><td class="r num">${gain(t.gain_videos)}</td>
      <td class="r num">${na(t.views)}</td><td class="r num">${gain(t.gain_views)}</td><td class="r num">${at(t)}</td></tr>`).join("")}</tbody></table></div>
    ${nsSrc([["TikTok", ttTagUrl("sontungmtp"), "trang nhúng chính thức của từng hashtag"]])}
    ${methodNote("", ["Một video có thể gắn nhiều hashtag nên không cộng các dòng với nhau. #mtp và #mtpmusic có thể gồm chủ đề khác. Sound và hashtag cập nhật 6 giờ/lần."])}</div>`;
}
async function pageTikTok() {
  const [d, social] = await Promise.all([api("/api/tiktok"), api("/api/social").catch(() => ({}))]);
  const net = social.networks?.find((n) => n.key === "tiktok" && n.handle === TT_OWN) || {};
  ttApplyPending(d);
  return `<section class="page tt-page">
    ${pageHead("M-TP", "TIKTOK", `Video, sound, hashtag và những gì TikTok đang nói về Sơn Tùng.<br>Cập nhật gần nhất ${d.checked ? fmtDT(d.checked) : NA}`, "Tung3.webp", "Sơn Tùng M-TP", "cutout")}
    <div class="tt-jump">${[["ttChannel", "Video của Tùng"], ["ttTalk", "Đang nói gì"], ["ttSounds", "Sound"], ["ttTags", "Hashtag"]].map(([id, label]) => `<button class="btn ghost sm" data-jump="${id}">${label}</button>`).join("")}</div>
    ${ttChannel(d, net)}${ttListening(d)}${ttMusic(d)}</section>`;
}
function afterTikTok() {
  $$("[data-jump]").forEach((b) => b.onclick = () => $("#" + b.dataset.jump).scrollIntoView());
  $$("#ttHours button").forEach((b) => b.onclick = () => { ttHours = +b.dataset.hours; ttTopic = ""; render(true); });
  $$("[data-topic]").forEach((b) => b.onclick = () => { ttTopic = b.dataset.topic === ttTopic ? "" : b.dataset.topic; render(true); });
  ttTagState();
  $$("[data-talk]").forEach((b) => b.onclick = async () => ttCloud((await api("/api/tiktok")).channel.find((v) => v.id === b.dataset.talk)));
  $$("[data-tag]").forEach((s) => s.onchange = () => ttSetTag(s.dataset.tag, s.value));
  $$("[data-mood]").forEach((b) => b.onclick = () => { ttMood = b.dataset.mood === ttMood ? "" : b.dataset.mood; render(true); });
  if ($("#ttClear")) $("#ttClear").onclick = () => { ttTopic = ttMood = ""; render(true); };
  if ($("#ttExport")) $("#ttExport").onclick = () => ttDownload(ttExport);
  if ($("#ttCopy")) $("#ttCopy").onclick = async () => {
    try { await navigator.clipboard.writeText(ttCopyText); toast({ title: "Đã sao chép danh sách", level: "success" }); }
    catch { toast({ title: "Trình duyệt không cho sao chép", level: "warning" }); }
  };
  if ($("#ttSort")) $("#ttSort").onchange = (e) => { ttSort = e.target.value; ttLimit = TT_PAGE; render(true); };
  if ($("#ttAds")) $("#ttAds").onchange = (e) => { ttAds = e.target.checked; render(true); };
  if ($("#ttTalkMore")) $("#ttTalkMore").onclick = () => { ttTalkAll = !ttTalkAll; render(true); };
  if ($("#ttMore")) $("#ttMore").onclick = () => { ttLimit += TT_PAGE; render(true); };
  $$(".tt-poster img").forEach((img) => img.onerror = () => img.remove());
}

/* ============================================================= viberate */
let vbRegion = "vn";
const VB_FLAGS = {"Việt Nam":"🇻🇳","Thái Lan":"🇹🇭","Indonesia":"🇮🇩","Philippines":"🇵🇭","Singapore":"🇸🇬","Malaysia":"🇲🇾","Myanmar":"🇲🇲","Campuchia":"🇰🇭","Brunei":"🇧🇳","Timor-Leste":"🇹🇱","Lào":"🇱🇦"};
async function pageViberate() {
  const data = await api("/api/viberate");
  const sea = vbRegion === "sea";
  const v = sea ? { rows: [], ...data.sea } : data;
  const scope = sea ? "Đông Nam Á" : "Top Artist from Vietnam";
  const sources = sea ? v.sources || [] : [["Viberate · Top Artists From Vietnam", "https://www.viberate.com/music-charts/top-artists-from-vietnam/"]];
  return `<section class="page">
    ${pageHead("Viberate", "Top 10.", `${scope} · chỉ số <b>Viberate Popularity</b><br>Ghi nhận lúc <b>${v.fetched_at ? fmtDT(v.fetched_at) : NA}</b>`, "son-tung-cutout.png", "Sơn Tùng M-TP", "cutout")}
    <div class="seg" id="vbRegion" style="margin-bottom:16px">
      <button data-region="vn" class="${sea ? "" : "on"}" aria-pressed="${!sea}">Việt Nam</button>
      <button data-region="sea" class="${sea ? "on" : ""}" aria-pressed="${sea}">Đông Nam Á</button>
    </div>
    ${sea ? `<p class="muted">Tổng hợp từ ${sources.length}/11 bảng quốc gia theo Viberate Popularity.${v.missing?.length ? " Bảng tạm tính, thiếu " + esc(v.missing.join(", ")) + "." : ""}</p>
      ${v.unavailable?.length > (v.missing?.length || 0) ? `<p class="faint">Giữ số cũ vì chưa tải được dữ liệu từ ${esc(v.unavailable.join(", "))} lúc ${fmtDT(v.checked_at)}.</p>` : ""}` : ""}
    <div class="table-wrap"><table><thead><tr><th>#</th><th>Nghệ sĩ</th>${sea ? '<th class="r">Spotify Followers</th><th class="r">Spotify Streams</th>' : '<th>Thể loại</th>'}<th class="r">Viberate Popularity</th><th class="r">Thay đổi</th><th class="r">Cách #1</th></tr></thead>
    <tbody>${v.rows.map((r) => `<tr ${r.is_main ? 'style="background:var(--red-soft)"' : ""}>
      <td><span class="rank ${r.rank <= 3 ? "top" : ""}">${r.rank}</span></td>
      <td><div class="song-cell">${r.image ? `<img class="avatar" src="${esc(r.image)}" alt="" loading="lazy" style="width:48px;height:48px">` : ""}${sea ? `<div><b>${esc(r.name)} <span title="${esc(r.country)}" aria-label="${esc(r.country)}">${VB_FLAGS[r.country] || ""}</span></b><small>${esc(r.genre || NA)}</small></div>` : `<b>${esc(r.name)}</b>${r.is_main ? ` <span class="tag overtaken">GOAT</span>` : ""}`}</div></td>
      ${sea ? `<td class="r num">${r.followers ? `<span title="Viberate · ${esc(r.followers_date || "chưa rõ ngày")}">${esc(r.followers)}</span>` : r.is_main && isNum(S.state.main?.followers) ? `<span title="Spotify · Tracker">${fmt(S.state.main.followers)}</span>` : `<span class="faint">${NA}</span>`}</td>
      <td class="r num">${r.is_main && isNum(S.state.main?.total) ? `<span title="Spotify · Tracker">${fmt(S.state.main.total)}</span>` : isNum(r.streams) ? `<span title="Kworb · ${esc(r.streams_date || "chưa rõ ngày")}">${fmt(r.streams)}</span>` : `<span class="faint">${NA}</span>`}</td>` : `<td>${esc(r.genre || "")}</td>`}
      <td class="r num"><b>${fmt(r.popularity)}</b></td>
      <td class="r num">${isNum(r.delta) ? `<span class="${r.delta >= 0 ? "up" : "down"}">${signed(r.delta)}</span>` : `<span class="faint">${sea ? NA : "—"}</span>`}</td>
      <td class="r num">${r.rank === 1 ? "—" : fmt(v.rows[0].popularity - r.popularity)}</td></tr>`).join("") || `<tr><td colspan="${sea ? 7 : 6}"><div class="empty">${sea ? "N/A · Chưa đủ dữ liệu xếp hạng." : "Đang lấy bảng xếp hạng Viberate…"}</div></td></tr>`}</tbody></table></div>
    <div class="card" style="margin-top:18px"><h3 class="card-title">Biểu đồ Viberate Popularity <span class="faint">cột cao hơn = phổ biến hơn</span></h3><div class="chart-box tall" id="vbBox"><canvas id="vbBar"></canvas></div></div>
    ${sources.length ? src(sources.map(([name, url]) => [sea ? "Viberate · " + name : name, url])) : ""}
    ${sea ? methodNote("", ["Viberate cập nhật theo ngày. Thứ hạng tổng hợp có thể khác bảng Score trong ứng dụng.", "Thay đổi là chênh lệch điểm so với lần lấy bảng trước. N/A nếu chưa có điểm đối chiếu.", "Followers: Viberate (số làm tròn; Sơn Tùng dùng tracker nếu thiếu). Streams: tổng Spotify do Kworb ghi nhận, riêng Sơn Tùng từ tracker. Nguồn có thể khác phạm vi thống kê trong ứng dụng Viberate; N/A nếu chưa có dữ liệu."]) : ""}
    <p class="faint" style="font-size:12.5px">App chỉ tải bảng xếp hạng ${S.state.settings.viberate_refresh_hours} giờ/lần để không bị chặn.</p>
  </section>`;
}
async function afterViberate() {
  $$("#vbRegion button").forEach((b) => b.onclick = () => {
    if (vbRegion === b.dataset.region) return;
    vbRegion = b.dataset.region;
    render(true);
  });
  const data = await api("/api/viberate");
  const v = vbRegion === "sea" ? data.sea : data;
  if (!v?.rows?.length || !$("#vbBar")) return;
  barChart($("#vbBar"), v.rows.map((r) => ({ name: r.name, value: r.popularity, main: r.is_main })));
}

/* =============================================================== alerts */
async function pageAlerts() {
  const data = await api("/api/alerts?limit=300");
  const perm = "Notification" in window ? Notification.permission : "unsupported";
  return `<section class="page">
    ${pageHead("Thông", "báo.", "Thông báo các cột mốc quan trọng.", "photo-bed.jpg", "Chờ tin vui", "r")}
    <div class="row" style="margin-bottom:16px">
      <button class="btn" id="permBtn" ${perm === "granted" || perm === "unsupported" ? "disabled" : ""}>${perm === "granted" ? "✓ Đã bật thông báo trình duyệt" : "Bật thông báo trình duyệt"}</button>
      ${STATIC ? "" : `<button class="btn ghost" id="testBtn">Gửi thông báo thử</button>`}
      <button class="btn ghost" id="seenBtn">Đánh dấu đã xem</button>
    </div>
    <div class="card">${alertList(data.alerts)}</div>
  </section>`;
}
function afterAlerts() {
  $("#permBtn").onclick = async () => { await Notification.requestPermission(); render(true); };
  if (STATIC) {
    markAlertsSeen();
    $("#seenBtn").onclick = markAlertsSeen;
    return;
  }
  $("#testBtn").onclick = async () => {
    const r = await api("/api/notify/test", { method: "POST" });
    const info = r.results.map((x) => `${x.channel}: ${x.ok ? "OK" : "lỗi " + x.info}`).join(" · ");
    if (info) toast({ title: "Kết quả gửi thử", body: info, level: "info" });
  };
  $("#seenBtn").onclick = async () => { await api("/api/alerts/seen", { method: "POST" }); await refreshState(); };
  api("/api/alerts/seen", { method: "POST" }).then(() => { if (S.state) S.state.alerts.unseen = 0; updateChrome(); });
}

/* ============================================================= settings */
async function pageSettings() {
  const s = await api("/api/settings");
  const up = s.upcoming || {};
  const num = (k, label, hint = "") => `<div class="field"><label for="s_${k}">${label}</label><input class="input num" id="s_${k}" data-key="${k}" data-type="int" value="${s[k]}" inputmode="numeric">${hint ? `<small class="faint">${hint}</small>` : ""}</div>`;
  const sw = (k, label) => `<label class="switch"><input type="checkbox" data-key="${k}" data-type="bool" ${s[k] ? "checked" : ""}><span>${label}</span></label>`;
  return `<section class="page">
    ${pageHead("Cài", "đặt.", "Tuỳ chỉnh tần suất cập nhật, mốc thông báo, ngưỡng nguy hiểm và kênh nhận thông báo.", "photo-cap.jpg", "Sẵn sàng")}
    <div class="grid g2">
      ${card("Cập nhật & mốc", `<div class="grid g2">
        ${num("refresh_minutes", "Kiểm tra Spotify mỗi (phút)", "Mặc định 15 phút")}
        ${num("target", "Mục tiêu lớn", "VD 1.000.000.000")}
        ${num("milestone_step", "Báo mốc tổng stream mỗi", "VD 10.000.000")}
        ${num("song_milestone_step", "Báo mốc bài hát mỗi")}
        ${num("new_song_step", "Bài mới (< mốc trên) báo mỗi", "VD 1.000.000")}
        ${num("viberate_refresh_hours", "Lấy Viberate mỗi (giờ)")}
      </div>`)}
      ${card("Ngưỡng đối thủ", `<div class="grid g2">
        ${num("danger_gap", "NGUY HIỂM khi cách ≤")}
        ${num("potential_gap", "TIỀM NĂNG khi cách ≤")}
        ${num("auto_rival_top", "Tự động theo dõi Top N Vpop", "Đối thủ = Top N theo tổng stream mới nhất")}
      </div>
      <div class="field" style="margin-top:14px"><label>So sánh theo</label>
        <select class="input" data-key="compare_basis"><option value="total" ${s.compare_basis === "total" ? "selected" : ""}>Tổng stream — mọi bài có tên (giống artist.tools)</option><option value="lead" ${s.compare_basis === "lead" ? "selected" : ""}>Chỉ bài nghệ sĩ đứng tên đầu tiên</option></select></div>
      <div style="margin-top:14px">${sw("rival_milestones", "Báo cả mốc stream của đối thủ")}</div>`)}
      ${card("Bài sắp phát hành", `<div class="grid g2">
        <div class="field"><label>Tên bài</label><input class="input" id="upTitle" value="${esc(up.title || "")}"></div>
        <div class="field"><label>Thời gian (giờ Việt Nam)</label><input class="input" id="upAt" type="datetime-local" value="${esc((up.release_at || "").slice(0, 16))}"></div>
      </div><p class="faint" style="font-size:12.5px">App sẽ đếm ngược trên ảnh bìa và tự ghim bài khi nó xuất hiện trên Spotify.</p>`)}
      ${card("Kênh thông báo", `<div style="display:flex;flex-direction:column;gap:12px">
        ${sw("notify_macos", "Thông báo macOS (kể cả khi tắt trình duyệt)")}
        ${sw("notify_sound", "Phát âm thanh")}
        <div class="field"><label>Telegram bot token (tuỳ chọn)</label><input class="input" data-key="telegram_token" value="${esc(s.telegram_token)}" placeholder="123456:ABC…"></div>
        <div class="field"><label>Telegram chat id</label><input class="input" data-key="telegram_chat_id" value="${esc(s.telegram_chat_id)}"></div>
        <div class="field"><label>Discord webhook (tuỳ chọn)</label><input class="input" data-key="discord_webhook" value="${esc(s.discord_webhook)}" placeholder="https://discord.com/api/webhooks/…"></div>
      </div>`)}
    </div>
    <div class="row" style="margin-top:18px"><button class="btn" id="saveSettings">Lưu cài đặt</button><button class="btn ghost" id="fullRefresh">Đếm lại toàn bộ ngay</button><span class="faint" id="setMsg"></span></div>
  </section>`;
}
function afterSettings() {
  $("#saveSettings").onclick = async () => {
    const body = {};
    $$("[data-key]").forEach((el) => {
      const k = el.dataset.key;
      if (el.dataset.type === "bool") body[k] = el.checked;
      else if (el.dataset.type === "int") body[k] = Number(String(el.value).replace(/[^\d]/g, ""));
      else body[k] = el.value;
    });
    const at = $("#upAt").value;
    body.upcoming = { title: $("#upTitle").value.trim(), release_at: at ? at + ":00+07:00" : "" };
    try {
      await api("/api/settings", { method: "POST", body });
      $("#setMsg").textContent = "Đã lưu ✓";
      toast({ title: "Đã lưu cài đặt", level: "success" });
      await refreshState(false);
    } catch (e) { $("#setMsg").textContent = e.message; }
  };
  $("#fullRefresh").onclick = async () => { await api("/api/refresh", { method: "POST", body: { full: true } }); toast({ title: "Đang đếm lại toàn bộ…", level: "info" }); };
}

/* ========================================================== detail modal */
// /api/series appends a flat point at the last check. Only real changes count.
// Use the final total for each Vietnam date, even when Spotify updates in batches.
function streamDays(points, asOf) {
  if (!points.length) return [];
  const updates = new Map();
  let previous = null;
  for (const [at, total] of points) {
    if (total === previous) continue;
    updates.set(vnMidnight(at), { at, total });
    previous = total;
  }
  const [start, initial] = points[0];
  const first = vnMidnight(start);
  const end = vnMidnight(Math.max(asOf || 0, points[points.length - 1][0]));
  const days = [];
  for (let day = first; day <= end; day += 86400) {
    const current = updates.get(day);
    const prev = days[days.length - 1];
    const baseline = prev ? prev.total : initial;
    const gain = current && current.at !== start && isNum(baseline) ? current.total - baseline : null;
    const diff = isNum(gain) && isNum(prev?.gain) ? gain - prev.gain : null;
    days.push({ date: vnIso(day), ...current, gain, diff, partial: day === first && isNum(gain) });
  }
  return days;
}

let historyTrigger = null;
function openHistoryDialog(trigger, eyebrow, title) {
  historyTrigger = trigger;
  openModal(`<section class="stream-history">
    <div class="eyebrow">${esc(eyebrow)}</div>
    <h2 class="h2" id="historyTitle">${esc(title)}</h2>
    <div class="stream-content" aria-live="polite">Đang tải lịch sử…</div>
  </section>`);
  const box = $(".stream-content");
  const dialog = box.closest(".modal-card");
  dialog.setAttribute("aria-labelledby", "historyTitle");
  dialog.scrollTop = 0;
  $(".modal-x", dialog).focus({ preventScroll: true });
  return box;
}

function openViewHistory(ch, trigger) {
  const box = openHistoryDialog(trigger, "YouTube · Không tính Shorts", "Lượt xem theo ngày");
  const source = src([["YouTube · " + (ch.title || "Sơn Tùng M-TP Official"), ch.url || "https://www.youtube.com/@Sontungmtp"]]);
  renderDailyHistory(box, ch.daily_views || [], {
    unit: "lượt xem", source,
    notes: (rows) => [
      "Mức tăng là chênh lệch giữa hai lần chốt cuối ngày liên tiếp theo giờ Việt Nam.",
      "Hôm nay tạm tính đến giờ hiển thị. Ô tổng tính theo 24 giờ gần nhất.",
      "“So với hôm trước” so sánh mức tăng của hai ngày trọn vẹn liên tiếp.",
      rows.some((r) => r.partial && isNum(r.gain)) && "* Ngày đầu chỉ tính từ lúc bắt đầu theo dõi.",
      rows.some((r) => !isNum(r.diff)) && "N/A khi chưa đủ dữ liệu.",
    ],
  });
}

async function openAudienceHistory(m, metric, trigger) {
  const unit = metric === "ml" ? "người nghe hàng tháng" : "người theo dõi";
  const box = openHistoryDialog(trigger, "Spotify · " + m.name, (metric === "ml" ? "Người nghe hàng tháng" : "Người theo dõi") + " theo ngày");
  let points;
  try {
    const data = await api(`/api/series?metric=${metric}&entities=a:${m.id}`);
    points = data.series[0]?.points || [];
  } catch {
    if (!box.isConnected) return;
    box.innerHTML = 'Chưa tải được lịch sử. <button class="btn ghost sm">Thử lại</button>';
    $("button", box).onclick = () => openAudienceHistory(m, metric, trigger);
    return;
  }
  if (!box.isConnected || $("#modal").hidden) return;
  const days = streamDays(points, S.state.generated_at || m.last_checked_at);
  renderDailyHistory(box, days, {
    unit, source: src([["Spotify · " + m.name, spotifyArtist(m.id)]]),
    notes: (rows) => [
      "Chênh lệch số liệu ghi nhận theo ngày, giờ Việt Nam; có thể tăng hoặc giảm.",
      metric === "ml" && "Monthly listeners là số người nghe trong 28 ngày gần nhất, không phải số người nghe riêng trong ngày.",
      "So với hôm trước là chênh lệch giữa hai mức tăng/giảm.",
      rows.some((r) => r.partial) && "* Ngày đầu chỉ tính từ lúc bắt đầu theo dõi.",
      rows.some((r) => !isNum(r.diff)) && "N/A khi chưa có cập nhật hoặc thiếu dữ liệu đối chiếu.",
    ],
  });
}

async function openStreamHistory(m, trigger = $("#streamHistory")) {
  const main = m.id === S.state.main?.id;
  if (!main && !streamRival(m.id)) return;
  const box = openHistoryDialog(trigger, "Spotify · " + m.name, "Stream theo ngày");
  const metric = main && S.state.settings.compare_basis === "lead" ? "lead" : "total";
  let points;
  try {
    const data = await api(`/api/series?metric=${metric}&entities=a:${m.id}`);
    points = data.series[0].points;
  } catch {
    box.innerHTML = `Chưa tải được lịch sử. <button class="btn ghost sm">Thử lại</button>`;
    $("button", box).onclick = () => openStreamHistory(m, trigger);
    return;
  }
  if (!box.isConnected || $("#modal").hidden) return;
  const days = streamDays(points, S.state.generated_at || m.last_checked_at);
  renderDailyHistory(box, days, {
    unit: "stream", source: src([["Spotify · " + m.name, spotifyArtist(m.id)]]),
    notes: (rows) => [
      "Mỗi ngày gộp tất cả các lần cập nhật. Giờ bên cạnh ngày là lần tổng stream thay đổi gần nhất theo giờ Việt Nam.",
      "“So với hôm trước” cho biết hôm đó tăng nhiều hơn hay ít hơn bao nhiêu stream.",
      rows.some((r) => r.partial) && "* Ngày đầu chỉ tính từ lúc bắt đầu theo dõi (" + vnHM(points[0][0]) + ").",
      rows.some((r) => !isNum(r.diff)) && "N/A khi chưa có cập nhật hoặc thiếu dữ liệu để so sánh.",
    ],
  });
}

function renderDailyHistory(box, days, { unit, source, notes }) {
  if (!days.length) {
    box.innerHTML = `N/A <span class="muted">Chưa có lịch sử ${unit}.</span>${source}`;
    return;
  }
  const latest = days[days.length - 1].date;
  box.innerHTML = `<div class="row stream-controls">
    <div class="seg">${[[7, "7 ngày"], [30, "30 ngày"], [0, "Tất cả"]].map(([n, text]) =>
      `<button data-span="${n}">${text}</button>`).join("")}</div>
    <label>Đến ngày <input type="date" min="${days[0].date}" max="${latest}" value="${latest}"></label>
    <button class="btn ghost sm" data-latest>Mới nhất</button>
  </div>
  <div class="table-wrap" tabindex="0" aria-label="Lịch sử ${unit}"><table class="num">
    <thead><tr><th>Ngày</th><th class="r">Tăng trong ngày</th><th class="r">So với hôm trước</th><th class="r">Tổng ${unit}</th></tr></thead>
    <tbody></tbody>
  </table></div>
  ${source}
  <div class="stream-notes"></div>`;
  const date = $("input", box);
  const reset = $("[data-latest]", box);
  const buttons = $$(".seg button", box);
  let span = 7;
  function show() {
    const end = days.findIndex((d) => d.date === date.value);
    if (end < 0) return;
    const rows = days.slice(span ? Math.max(0, end + 1 - span) : 0, end + 1).reverse();
    const peak = Math.max(1, ...rows.map((r) => Math.max(0, r.gain)));
    reset.disabled = date.value === latest;
    buttons.forEach((b) => {
      const on = Number(b.dataset.span) === span;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    $("tbody", box).innerHTML = rows.map(({ date, at, total, gain, diff, partial, provisional }) => `<tr>
      <td>${isoDate(date)}<small>${at ? vnHM(at) : "Chưa có số"}</small></td>
      <td class="r">${isNum(gain) ? `<b class="${gain < 0 ? "down" : ""}">${signed(gain)}${partial ? "*" : ""}</b>
        ${provisional ? '<small class="provisional">Tạm tính</small>' : ""}
        <span class="stream-bar" aria-hidden="true"><i style="width:${100 * Math.max(0, gain) / peak}%"></i></span>` : NA}</td>
      <td class="r">${isNum(diff) ? `<span class="${diff > 0 ? "up" : diff < 0 ? "down" : "muted"}">${signed(diff)}</span>` : NA}</td>
      <td class="r">${isNum(total) ? fmt(total) : NA}</td>
    </tr>`).join("");
    $(".table-wrap", box).scrollTop = 0;
    $(".stream-notes", box).innerHTML = methodNote("", notes(rows));
  }
  buttons.forEach((b) => b.onclick = () => { span = Number(b.dataset.span); show(); });
  date.onchange = () => {
    if (!date.value || date.value > latest) date.value = latest;
    if (date.value < date.min) date.value = date.min;
    show();
  };
  reset.onclick = () => { date.value = latest; show(); };
  show();
}

async function openSong(id) {
  const d = await api(`/api/songs/${id}`);
  const t = d.song;
  const ours = S.state.main && (t.artists || []).some((a) => a.id === S.state.main.id); // the records tab opens other artists' songs too
  openModal(`
    <div class="song-cell" style="gap:16px">${t.cover ? `<img src="${esc(t.cover)}" alt="" style="width:84px;height:84px">` : ""}
      <div><div class="eyebrow" style="margin:0">${esc((t.artists || []).map((a) => a.name).join(", "))}</div><h2 class="h2" style="font-size:34px">${esc(t.name)}</h2>
      <div class="muted">${esc(t.album_name || "")} · phát hành ${isoDate(t.release_date)}</div></div></div>
    <div class="grid g3" style="margin-top:18px">
      <div class="card kpi"><small>Stream hiện tại</small><div class="v num">${fmt(t.playcount)}</div><div class="d">${deltaHtml(t.last_delta, t.last_delta_at)}</div>${ours ? shareBtn(songItem(t)) : ""}</div>
      <div class="card kpi"><small>Mốc kế tiếp</small><div class="v num">${fmt(t.next_milestone)}</div><div class="d">còn ${fmt(t.to_next)}</div>${ours && isNum(t.playcount) ? shareBtn(songGoal(t)) : ""}</div>
      <div class="card kpi"><small>Stream / ngày</small><div class="v num">${isNum(t.rate) ? fmt(t.rate) : "—"}</div><div class="d faint">theo dõi từ ${fmtDT(t.first_seen_at)}</div></div>
    </div>
    <h3 class="h3" style="margin:18px 0 8px">Stream tăng mỗi ngày</h3>
    <div class="chart-box sm" id="songDayBox"><canvas id="songDay"></canvas></div>
    <div class="chart-empty-static" id="songDayEmpty" hidden>📈 Chưa có số stream tăng mỗi ngày: app theo dõi bài này từ <b>${fmtDT(t.first_seen_at)}</b>, tới giờ Spotify chưa cập nhật lượt nghe lần nào (Spotify cập nhật khoảng <b>1 lần/ngày</b>).</div>
    <div class="chart-box sm" id="songTotBox" style="margin-top:12px"><canvas id="songChart"></canvas></div>
    ${vnDaysHtml(d.vn_days)}
    <h3 class="h3" style="margin:18px 0 10px">Lịch sử ghi nhận</h3>
    <div class="table-wrap"><table><thead><tr><th>Thời gian</th><th class="r">Stream</th><th class="r">Tăng thêm</th></tr></thead><tbody>
      ${d.points.slice().reverse().map((p, i, arr) => `<tr><td>${fmtFull(p[0])}</td><td class="r num"><b>${fmt(p[1])}</b></td><td class="r num">${i < arr.length - 1 ? `<span class="up">${signed(p[1] - arr[i + 1][1])}</span>` : `<span class="faint">lần đầu</span>`}</td></tr>`).join("")}
    </tbody></table></div>
    <div class="row" style="margin-top:14px">${csvButton("t:" + t.id, "plays", "Tải CSV")}<a class="btn ghost sm" href="https://open.spotify.com/track/${t.id}" target="_blank" rel="noopener">Mở trên Spotify</a></div>`);
  const daily = (d.daily || []).slice(-30);
  if (daily.length) barChart($("#songDay"), daily.map(([ts, v]) => ({ name: fmtDate(ts), value: v, color: "#e50914" })));
  else { $("#songDayBox").hidden = true; $("#songDayEmpty").hidden = false; }
  if (new Set(d.points.map((p) => p[1])).size > 1) lineChart($("#songChart"), [{ name: "Tổng stream", points: d.points.map((p) => [p[0], p[1]]), color: "#e50914", main: true }]);
  else $("#songTotBox").hidden = true;
}
async function openArtist(id) {
  const d = await api(`/api/artists/${id}`);
  const a = d.artist;
  const [tot, ml] = await Promise.all([
    api(`/api/series?metric=total&entities=a:${id}`),
    api(`/api/series?metric=ml&entities=a:${id}`),
  ]);
  const roleText = a.role === "main" ? "Nghệ sĩ chính" : a.role === "rival" ? (a.auto ? "Đối thủ (Top Vpop tự động)" : "Đối thủ (bạn thêm)") : "Bảng Top Vpop";
  openModal(`
    <div class="song-cell" style="gap:16px">${avatar(a.image)}<div><h2 class="h2" style="font-size:36px">${esc(a.name)}</h2><div class="muted">${roleText} · kiểm tra ${fmtDT(a.last_checked_at, true)}</div></div></div>
    <div class="grid g4" style="margin-top:18px">
      <div class="card kpi"><small>Tổng stream</small><div class="v num">${fmt(a.total)}</div><div class="d">${deltaHtml(a.last_delta, a.last_delta_at)}</div>${rivalHistoryButton(a)}</div>
      <div class="card kpi"><small>Monthly listeners</small><div class="v num">${fmt(a.monthly_listeners)}</div><div class="d">${deltaHtml(a.ml_delta, a.ml_delta_at)}</div></div>
      <div class="card kpi"><small>Followers</small><div class="v num">${fmt(a.followers)}</div></div>
      <div class="card kpi"><small>${isNum(a.gap) ? "So với nghệ sĩ chính" : "Bài hát"}</small><div class="v num">${isNum(a.gap) ? signed(-a.gap) : fmt(a.track_count)}</div><div class="d">${a.zone ? zoneTag(a.zone) : ""}</div></div>
    </div>
    <div class="grid g3" style="margin-top:12px">
      <div class="card kpi"><small>Đứng tên đầu</small><div class="v num" style="font-size:22px">${fmt(a.lead)}</div></div>
      <div class="card kpi"><small>Solo</small><div class="v num" style="font-size:22px">${fmt(a.solo)}</div></div>
      <div class="card kpi"><small>Bài chung / feat</small><div class="v num" style="font-size:22px">${fmt(a.feature)}</div></div>
    </div>
    <h3 class="h3" style="margin:18px 0 8px">Monthly listeners theo ngày</h3>
    <div class="chart-box sm"><canvas id="artistMl"></canvas></div>
    <div class="chart-box sm" id="artistTotBox" style="margin-top:12px"><canvas id="artistChart"></canvas></div>
    ${a.top_cities && a.top_cities.length ? `<h3 class="h3" style="margin:18px 0 8px">Thành phố nghe nhiều nhất</h3><div class="list">${a.top_cities.map((c, i) => `<div class="list-item"><span class="rank">${i + 1}</span><div class="t">${esc(c.city)}, ${esc(c.country)}</div><b class="num">${fmt(c.listeners)}</b></div>`).join("")}</div>` : ""}
    ${d.songs.length ? `<h3 class="h3" style="margin:18px 0 8px">Bài hát nổi bật</h3><div class="list">${d.songs.slice(0, 10).map((t, i) => `<div class="list-item"><span class="rank">${i + 1}</span><div class="t">${esc(t.name)}</div><b class="num">${fmt(t.playcount)}</b></div>`).join("")}</div>` : ""}
    <div class="row" style="margin-top:14px">${csvButton("a:" + a.id, "total", "Tải CSV tổng stream")}${csvButton("a:" + a.id, "ml", "Tải CSV monthly listeners")}</div>
    <div class="src">Nguồn / đối chiếu: ${refLinks(a, true)} · <a href="${artistTools()}" target="_blank" rel="noopener">app.artist.tools ↗</a></div>`);
  const color = a.role === "main" ? "#e50914" : a.color;
  const m = ml.series[0];
  if (m && m.points.length) lineChart($("#artistMl"), [{ name: "Monthly listeners", points: m.points, color, main: true }]);
  const s = tot.series[0];
  if (s && new Set(s.points.map((p) => p[1])).size > 1) lineChart($("#artistChart"), [{ name: "Tổng stream", points: s.points, color, main: true }]);
  else $("#artistTotBox").hidden = true;
}
let modalCharts = [];
function openModal(html) {
  const m = $("#modal");
  $("#modalBody").innerHTML = html;
  m.hidden = false;
  document.body.style.overflow = "hidden";
  fitNumbers(m);
}
function closeModal() {
  const history = !$("#modal").hidden && $("#historyTitle");
  $("#modal").hidden = true;
  document.body.style.overflow = "";
  if (history) {
    $(".modal-card").removeAttribute("aria-labelledby");
    if (historyTrigger?.isConnected) historyTrigger.focus({ preventScroll: true });
    historyTrigger = null;
  }
}

/* ==================================================== upcoming milestones */
// The tab "Lịch mốc": every goal of the main artist's songs, MVs and totals with the day it should be reached at today's
// pace, plus the goals already reached. Built from the same public files as the other tabs, so both versions have it.
// A share item ("soon", "done" or "now") describes one number or goal; the private view turns it into a picture.
const CAN_SHARE = !NEUTRAL; // the public page has no button that makes anything
const CAL_FAR = 366 * 86400; // further than a year, a date at today's pace means nothing
const CAL_EXACT = 60 * 86400; // further than two months: only "đầu / giữa / cuối tháng"
const DONE_KINDS = ["milestone", "target", "song_milestone", "yt_milestone", "yt_total", "yt_subs"];
const vnDate = (ts) => `${vnDay(ts)}/${new Date((ts + VN_OFFSET) * 1000).getUTCFullYear()}`;
const vnMonth = (ts) => { const d = new Date((ts + VN_OFFSET) * 1000); return `${d.getUTCMonth() + 1}/${d.getUTCFullYear()}`; };
const monthPart = (ts) => { const d = new Date((ts + VN_OFFSET) * 1000).getUTCDate(); return d <= 10 ? "Đầu" : d <= 20 ? "Giữa" : "Cuối"; };
const dataNow = () => S.state.generated_at || nowSec();
const isExact = (eta) => eta - dataNow() <= CAL_EXACT;
const etaText = (eta) => (isExact(eta) ? vnDate(eta) : `${monthPart(eta).toLowerCase()} tháng ${vnMonth(eta)}`);
// 290000000 -> "290 triệu", 3600000000 -> "3,6 tỷ"
function goalText(n) {
  const [div, unit] = n >= 1e9 ? [1e9, "tỷ"] : n >= 1e6 ? [1e6, "triệu"] : [1, ""];
  return `${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 }).format(n / div)} ${unit}`.trim();
}
const STREAM = { unit: "stream", site: "Spotify" }, VIEW = { unit: "lượt xem", site: "YouTube" };
function goalOf(item, goal, rate) {
  const left = goal - item.value;
  return { ...item, type: "soon", key: `soon:${item.id}:${goal}`, goal, left, rate, eta: rate > 0 && left > 0 ? Math.round(dataNow() + (left / rate) * 86400) : null };
}
const songItem = (t) => ({ ...STREAM, type: "now", key: `now:s:${t.id}`, id: `s:${t.id}`, name: t.name, value: t.playcount, at: t.last_checked_at,
  label: "Stream trên Spotify", gain: t.day_gain, gainText: "stream trong lần cập nhật gần nhất", cover: t.cover, open: `data-song="${esc(t.id)}"` });
const videoItem = (v) => ({ ...VIEW, type: "now", key: `now:y:${v.id}`, id: `y:${v.id}`, name: v.song, kind: YT_KIND[v.kind] || "MV", value: v.views, at: v.last_checked_at,
  label: "Lượt xem YouTube", gain: v.gain_24h, gainText: `lượt xem trong ${v.gain_span < 86000 ? spanText(v.gain_span) : "24 giờ"}`, cover: v.thumb, open: `data-yt="${esc(v.id)}"` });
const totalItem = (m) => ({ ...STREAM, type: "now", key: "now:total", id: "total", name: m.name, artist: true, value: m.value, at: m.last_checked_at,
  label: "Tổng stream Spotify", gain: m.last_delta, gainText: "stream trong lần cập nhật gần nhất", cover: m.image });
const ytTotalItem = (ch) => ({ ...VIEW, type: "now", key: "now:yt", id: "yt", name: S.state.main.name, artist: true, value: ch.total, at: ch.checked_at,
  label: "Tổng lượt xem YouTube", gain: ch.total_gain_24h, gainText: `lượt xem trong ${ch.total_span < 86000 ? spanText(ch.total_span) : "24 giờ"}`, cover: ch.avatar });
const audienceItem = (m, ml) => ({ type: "now", key: ml ? "now:ml" : "now:followers", id: ml ? "ml" : "followers", name: m.name, artist: true, site: "Spotify", at: m.last_checked_at,
  value: ml ? m.monthly_listeners : m.followers, label: ml ? "Monthly listeners" : "Followers Spotify", unit: ml ? "người nghe hàng tháng" : "người theo dõi",
  gain: ml ? m.ml_delta : m.followers_delta, gainText: "so với lần cập nhật trước" });
const totalGoals = (m) => [...new Set([m.next_milestone, m.target])].filter((g) => isNum(m.value) && g > m.value).map((g) => goalOf(totalItem(m), g, m.rate));
const songGoal = (t) => goalOf(songItem(t), t.next_milestone, t.rate);
const videoGoal = (v) => goalOf(videoItem(v), v.next_milestone, v.rate);

// An alert "🎶 Nơi Này Có Anh chạm 70.000.000 stream" / "Hiện tại: 70.059.435 stream (lúc …)" as a reached goal.
function doneItem(a) {
  const m = DONE_KINDS.includes(a.kind) && a.title.match(/^\S+ (.+) (?:chạm mốc|chạm|vượt|đạt) ([\d.]{5,})/i);
  if (!m) return null;
  const n = (s) => Number(s.replace(/\./g, ""));
  const count = (a.body || "").match(/(?:hiện tại|chính xác|Shorts): ([\d.]{5,})/i);
  const after = (a.body || "").match(/— (.+ sau khi ra mắt)/);
  const artist = !/^(song|yt)_milestone$/.test(a.kind);
  return { ...(a.kind.startsWith("yt") ? VIEW : STREAM), ...(a.kind === "yt_subs" ? { unit: "subscribers" } : {}), type: "done", key: `done:${a.id}`,
    name: artist ? S.state.main.name : m[1], artist, goal: n(m[2]), value: count ? n(count[1]) : null, at: a.ts, after: after && after[1],
    kind: a.kind === "yt_milestone" ? "MV" : null };
}

const SHARES = new Map(); // key -> item, for the buttons on the page
const PIC_ICON = `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.7"/><path d="m4 18 5.5-5 3.5 3 3-2.5 4.5 4"/></svg>`;
function shareBtn(item, cls = "share-link", text = "Tạo ảnh") {
  if (!CAN_SHARE || (item.type !== "year" && !isNum(item.type === "done" ? item.goal : item.value))) return "";
  SHARES.set(item.key, item);
  return `<button type="button" class="${cls}" data-share="${esc(item.key)}" aria-haspopup="dialog" aria-label="Tạo ảnh · ${esc(item.name)}">${PIC_ICON}${text}</button>`;
}

// The tag stays on the same line as the last word of the name (the last two of a long name, so none sits alone).
function calName(g) {
  if (!g.kind) return esc(g.name).replace(/M-TP/g, `<span class="nb">M-TP</span>`);
  const end = g.name.lastIndexOf(" "), cut = (g.name.split(" ").length > 3 ? g.name.lastIndexOf(" ", end - 1) : end) + 1;
  return `${esc(g.name.slice(0, cut))}<span class="nb">${esc(g.name.slice(cut))} <span class="tag kind">${g.kind}</span></span>`;
}
// An anniversary (tracker/anniversary.py): a real date, not an estimate. Its picture shows the MV's views, or the streams.
function yearItem(a) {
  const mv = isNum(a.views);
  return { ...(mv ? VIEW : STREAM), special: a.special, photo: a.photo, type: "year", key: `year:${a.id}`, id: a.id, name: a.title, what: a.what, years: a.years, eta: a.next_at, released: a.released,
    value: mv ? a.views : a.streams, at: mv ? a.views_at : a.streams_at, streams: mv ? a.streams : null, cover: a.cover, wide: a.wide,
    open: mv ? `data-yt="${esc(a.video)}"` : a.track ? `data-song="${esc(a.track)}"` : "" };
}
const isoFull = (d) => d.split("-").reverse().join("/");
function yearRow(g) {
  const days = Math.max(0, Math.round((g.eta - vnMidnight(dataNow())) / 86400));
  const num = (n, unit) => (isNum(n) ? `<span><b class="num">${fmt(n)}</b> ${unit}</span>` : "");
  return `<div class="cal-row year ${g.special ? "special" : ""} ${g.open ? "clickable" : ""}" ${g.open}>
    <div class="cal-when"><b>${vnDay(g.eta)}</b><small>${days > 1 ? `còn ${days} ngày` : days ? "ngày mai" : "hôm nay"}</small></div>
    ${g.special ? `<i class="cal-star" aria-hidden="true">★</i>` : g.cover ? `<img class="cal-cover ${g.wide ? "wide" : ""}" src="${esc(g.cover)}" alt="" loading="lazy">` : "<i></i>"}
    <div class="cal-what"><b>${calName({ name: g.name, kind: g.special ? "" : g.what })}</b>
      <div class="cal-goal">${g.years ? `<strong>Tròn ${g.years} năm</strong> <span class="nb">${g.special ? "từ" : "ra mắt"} ${isoFull(g.released)}</span>` : "Mỗi năm một lần"}</div></div>
    <div class="cal-left">${num(g.value, g.unit)}${num(g.streams, "stream")}</div>
    ${shareBtn(g, "btn ghost sm share-btn")}
  </div>`;
}
function calRow(g) {
  if (g.type === "year") return yearRow(g);
  const days = Math.max(0, Math.round((g.eta - dataNow()) / 86400));
  const when = isExact(g.eta) ? `<b>~${vnDay(g.eta)}</b><small>${days ? `khoảng ${days} ngày nữa` : "trong hôm nay"}</small>`
    : `<b class="part">${monthPart(g.eta)}</b><small>tháng ${vnMonth(g.eta)}</small>`;
  return `<div class="cal-row ${g.artist ? "big" : "clickable"}" ${g.open || ""}>
    <div class="cal-when">${when}</div>
    ${g.cover ? `<img class="cal-cover ${g.site === "YouTube" && !g.artist ? "wide" : ""}" src="${esc(g.cover)}" alt="" loading="lazy">` : ""}
    <div class="cal-what"><b>${calName(g)}</b>
      <div class="cal-goal"><strong>${goalText(g.goal)}</strong> ${g.artist ? "tổng " : ""}${g.unit} ${g.site}</div>
      <div class="mini-bar"><i style="width:${((g.value / g.goal) * 100).toFixed(2)}%"></i></div></div>
    <div class="cal-left"><span>Còn <b class="num">${fmt(g.left)}</b></span><small class="num">≈ ${fmt(g.rate)}/ngày</small></div>
    ${shareBtn(g, "btn ghost sm share-btn")}
  </div>`;
}
async function pageMilestones() {
  const m = S.state.main;
  if (!m) return `<section class="page"><div class="empty">Chưa có dữ liệu.</div></section>`;
  // The owner's own alert list also holds the rivals' milestones: on the website always read the public one.
  const [songs, yt, al, an] = await Promise.all([api("/api/songs"), api("/api/youtube"), (STATIC ? getJSON("data/alerts.json") : api("/api/alerts?limit=300")).catch(() => ({ alerts: [] })), api("/api/anniversaries").catch(() => ({ list: [], unsure: [] }))]);
  const ch = yt.channel || {};
  const all = [
    ...totalGoals(m),
    ...(isNum(ch.total) && isNum(ch.total_next) ? [goalOf(ytTotalItem(ch), ch.total_next, ch.total_span ? (ch.total_gain_24h * 86400) / ch.total_span : 0)] : []),
    ...songs.songs.filter((t) => isNum(t.playcount)).map(songGoal),
    ...yt.videos.filter((v) => isNum(v.views) && !v.upcoming).map(videoGoal),
    ...an.list.map(yearItem),
  ].filter((g) => g.eta && g.eta - dataNow() <= CAL_FAR && (g.type !== "year" || g.eta >= vnMidnight(dataNow()))).sort((a, b) => a.eta - b.eta);
  const c = S.cal;
  const years = c.site === "year"; // the anniversaries alone: always the whole year
  const shown = all.filter((g) => (years || g.eta - dataNow() <= c.days * 86400) && (c.site === "all" || (g.type === "year" ? c.site === "year" : g.site === c.site)));
  const count = (rows) => { const y = rows.filter((g) => g.type === "year").length, n = rows.length - y; return [n && `${n} mốc`, y && `${y} kỷ niệm`].filter(Boolean).join(", "); };
  const months = [];
  shown.forEach((g) => {
    const k = vnMonth(g.eta);
    if (!months.length || months[months.length - 1][0] !== k) months.push([k, []]);
    months[months.length - 1][1].push(g);
  });
  const done = (al.alerts || []).map(doneItem).filter((d) => d && (c.site === "all" || d.site === c.site)).slice(0, 12);
  const seg = (id, opts, on) => `<div class="seg" id="${id}">${opts.map(([v, t]) => `<button data-v="${v}" class="${String(on) === String(v) ? "on" : ""}">${t}</button>`).join("")}</div>`;
  return `<section class="page">
    ${pageHead("Lịch", "mốc.", `Mốc sắp đạt và ngày kỷ niệm ra mắt của Sơn&nbsp;Tùng&nbsp;M-TP.<br>Ngày đạt mốc là <b>ước tính</b> theo tốc độ tăng hiện&nbsp;tại.`, "newsong-end.jpg", "Trên sân khấu", "r")}
    <div class="row toolbar cal-tools">
      ${years ? "" : seg("calDays", [[30, "30 ngày"], [90, "90 ngày"], [366, "1 năm"]], c.days)}
      ${seg("calSite", [["all", "Tất cả"], ["Spotify", "Spotify"], ["YouTube", "YouTube"], ["year", "Kỷ niệm"]], c.site)}
    </div>
    ${months.map(([k, rows]) => `<div class="cal-month"><h2 class="h3">Tháng ${k} <span class="faint">${count(rows)}</span></h2><div class="cal-list">${rows.map(calRow).join("")}</div></div>`).join("")
      || `<div class="card"><div class="empty">${c.site === "year" ? "Chưa có ngày kỷ niệm nào trong thời gian này." : "Chưa có mốc nào dự kiến đạt trong thời gian này."}</div></div>`}
    ${c.site === "all" && c.days < 366 && an.list.length ? `<div class="cal-more"><button type="button" class="btn ghost" id="calYear">Xem đủ kỷ niệm cả năm (${an.list.length})</button></div>` : ""}
    ${done.length ? `<div class="section"><h2 class="h3 cal-done-title">Vừa đạt</h2><div class="cal-list">${done.map((d) => `<div class="cal-row done">
      <div class="cal-when"><b>${vnDay(d.at)}</b><small>${vnHM(d.at)}</small></div>
      <div class="cal-what"><b>${calName(d)}</b>
        <div class="cal-goal">✓ <strong>${goalText(d.goal)}</strong> ${d.artist ? "tổng " : ""}${d.unit} ${d.site}</div></div>
      ${shareBtn(d, "btn ghost sm share-btn")}</div>`).join("")}</div></div>` : ""}
    ${methodNote("Cách tính ngày dự kiến:", [
      "Lấy số còn thiếu chia cho mức tăng mỗi ngày: Spotify theo trung bình 7 ngày gần nhất, YouTube theo 24&nbsp;giờ gần nhất.",
      "Ngày tự đổi theo từng lần cập nhật. Mốc còn hơn 2 tháng chỉ ghi đầu, giữa hoặc cuối&nbsp;tháng.",
      "Bài mới ra thường tăng chậm dần sau những ngày đầu, nên có thể chạm mốc muộn hơn dự&nbsp;kiến.",
      "Không hiện mốc cần hơn 1 năm. Subscribers YouTube không có ngày dự kiến vì YouTube chỉ công bố số đã làm&nbsp;tròn.",
    ])}
    ${an.list.length ? methodNote("Ngày kỷ niệm:", [
      "Tính từ ngày tác phẩm ra mắt lần đầu, theo giờ Việt&nbsp;Nam. Ngày này có thể khác ngày ghi trên Spotify (ngày đưa bài lên Spotify) và trên YouTube (theo giờ&nbsp;Mỹ).",
      "MV lấy đúng thời điểm đăng trên YouTube, hoặc ngày được ghi lại lúc ra mắt nếu video đã đăng lại hay không&nbsp;còn. Bài hát lấy ngày công bố bản đầu&nbsp;tiên. Bản remix chỉ có trên Spotify lấy ngày phát hành trên&nbsp;Spotify.",
      ...(an.unsure.length ? [`Chưa rõ ngày ra mắt chính xác nên chưa đưa vào: ${an.unsure.map(esc).join(", ")}.`] : []),
      "Không tính bản karaoke và bản diễn trực&nbsp;tiếp.",
    ]) : ""}
  </section>`;
}
function afterMilestones() {
  $$("#calDays button").forEach((b) => (b.onclick = () => { S.cal.days = Number(b.dataset.v); render(true); }));
  const more = $("#calYear");
  if (more) more.onclick = () => { S.cal.site = "year"; render(true); scrollTo(0, 0); };
  $$("#calSite button").forEach((b) => (b.onclick = () => { S.cal.site = b.dataset.v; render(true); }));
}

/* ------------------------------------------------ pictures to post (private view) */
// Drawn on a canvas in the browser, from the photos already on the website or one from the device (never sent anywhere).
// face: the middle of Sơn Tùng (between head and shoulders) and the height of the face, as shares of the photo; from:
// where the usable part starts (left of it the SUPERCAR cover has lettering); dark: a black background, so it may be
// narrower than the picture; cut: background removed, mid: the middle of the figure.
const PIC_PHOTOS = [
  { id: "newsong-wait.jpg", face: [.505, .21, .22], dark: true },
  { id: "photo-rain.jpg", face: [.757, .25, .16] },
  { id: "newsong-end.jpg", face: [.485, .4, .3] },
  { id: "cover-supercar.jpg", face: [.515, .32, .34], from: .43 },
  { id: "Tung3.webp", cut: true, mid: .512 },
  { id: "tung-cutout-1.png", cut: true, mid: .52 },
  { id: "tung-cutout-2.png", cut: true, mid: .505 },
  { id: "photo-social.jpg", face: [.555, .4, .46] },
  { id: "photo-cardigan.jpg", face: [.54, .43, .32] },
  { id: "photo-cap.jpg", face: [.45, .43, .5] },
  { id: "photo-night.jpg", face: [.745, .36, .34], dark: true },
  { id: "photo-track.jpg", face: [.48, .2, .14] },
  // Two people: the middle is between them; beside the text they move right, clear of its shadow. Only for its own day.
  { id: "photo-birthday.jpg", face: [.5, .56, .25], only: true, wide: { face: [.37, .5, 0], dark: true } },
];
// tall: apps cover the top and the bottom of a Story / TikTok, so the text ends well above the edge.
// corner (bulletin only): the red light sits in the corner, this wide.
// post: 4:5, the upright size of a Facebook / Instagram post.
// wide: 1.91:1 (1200 × 630, drawn 1.6 times larger to stay sharp), the text on the left and the photo on the right.
// mid, room: the middle and the width of the text; faceX, faceY, facePx: where the face goes and its height.
// start (wide): the text sits in the middle between start and end; end: bottom of the numbers; foot: bottom of the
// site's name and the source; logo: the cloud's width and its distance from the right and the top; sky: free space above a cut-out figure; chin: move the face up when the text would reach it; gap: extra room around the red box.
const PIC_SIZES = {
  tall: { w: 1080, h: 1920, label: ["Dọc 9:16", "Story, TikTok"], sky: 170, mid: 540, room: 940, faceX: 540, faceY: 480, facePx: 350, end: 1530, foot: 1740, logo: [160, 60, 150], gap: 2.3, k: 1.22, file: "doc" },
  post: { w: 1440, h: 1800, label: ["Đứng 4:5", "Facebook, IG"], sky: 50, chin: true, mid: 720, room: 1250, faceX: 720, faceY: 350, facePx: 380, end: 1570, foot: 1736, logo: [205, 80, 72], gap: 1.7, k: 1.36, file: "dung-4x5" },
  wide: { w: 1920, h: 1008, label: ["Ngang", "Facebook"], sky: 40, mid: 610, room: 1000, faceX: 1470, faceY: 390, facePx: 330, start: 56, end: 806, foot: 962, logo: [150, 50, 46], gap: 1.7, k: 1.22, file: "ngang" },
};
Object.entries(PIC_SIZES).forEach(([key, z]) => (z.key = key));
// Small logos beside the numbers (Simple Icons, CC0 licence), on a 24 × 24 grid.
const PIC_LOGOS = {
  YouTube: "M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z",
  Spotify: "M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z",
};
const picImages = new Map();
function picImage(id) {
  if (!picImages.has(id)) {
    const img = new Image();
    img.src = `assets/${id}`;
    picImages.set(id, img.decode().then(() => img).catch((e) => { picImages.delete(id); throw e; }));
  }
  return picImages.get(id);
}
// cols: one or two numbers side by side, each under its site's logo.
function picTexts(it) {
  if (it.type === "wrap") return it.tx;
  const time = `${vnHM(it.at)} ${vnDate(it.at)}`, col = (site, value, label) => ({ site, value, label });
  const main = col(it.site, it.value, it.unit), foot = `Nguồn: ${it.site} · ${time}`;
  if (it.type === "recap") return { eyebrow: "Tổng kết", box: "15 ngày đầu",
    cols: [{ ...main, note: isNum(it.trend) ? `#${it.trend} thịnh hành` : "" }, isNum(it.plays) && { ...col("Spotify", it.plays, "stream"), note: isNum(it.spotify) ? `#${it.spotify} BXH Việt Nam` : "" }].filter(Boolean),
    lines: [], foot: `Nguồn: YouTube, Spotify, kworb.net · ${vnDate(it.from)} – ${vnDate(it.at)}` };
  if (it.type === "soon") return { eyebrow: "Sắp chạm mốc", box: `${goalText(it.goal)} ${it.unit}`, cols: [{ ...main, label: `${it.unit} hiện tại` }], bar: it.value / it.goal,
    lines: [["Còn ", `${fmt(it.left)} ${it.unit}`, " nữa"], it.eta ? `Dự kiến khoảng ${etaText(it.eta)} (ước tính)` : ""], foot };
  if (it.type === "done") return { eyebrow: "Đã chạm mốc", box: `${goalText(it.goal)} ${it.unit}`, cols: [it.value ? main : col(it.site, null, `trên ${it.site}`)],
    lines: [it.after ? `Chỉ ${it.after}` : ""], foot };
  if (it.type === "year") return { eyebrow: it.special ? it.what : `${it.what} ra mắt ${isoFull(it.released)}`, box: it.years ? `Tròn ${it.years} năm` : vnDate(it.eta), cols: [isNum(it.value) && main, isNum(it.streams) && col("Spotify", it.streams, "stream")].filter(Boolean),
    lines: [isNum(it.value) || !it.years ? "" : `${isoFull(it.released)} – ${vnDate(it.eta)}`], foot: !isNum(it.value) ? "" : isNum(it.streams) ? `Nguồn: YouTube, Spotify · ${time}` : foot };
  return { eyebrow: `Cập nhật ${vnDate(it.at)}`, box: it.label, cols: [main], lines: [it.gain > 0 ? `${signed(it.gain)} ${it.gainText}` : ""], foot };
}
function picCaption(it) {
  const tags = [...new Set(["SonTungMTP", it.artist ? "" : slugify(it.name).split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(""), it.site])].filter(Boolean).map((t) => `#${t}`).join(" ");
  const who = it.artist ? it.name : `${it.kind ? `${it.kind} ` : ""}“${it.name}”`;
  if (it.type === "wrap") return it.caption;
  if (it.type === "recap") return `📊 “${it.name}” sau 15 ngày đầu:\n\n${[
    `▶️ ${fmt(it.value)} lượt xem trên YouTube`, isNum(it.first24h) && `⏱ ${fmt(it.first24h)} lượt xem trong 24 giờ đầu`, isNum(it.peak) && `👀 ${fmt(it.peak)} người xem cùng lúc khi công chiếu`,
    isNum(it.trend) && `🔥 #${it.trend} thịnh hành YouTube Việt Nam`, isNum(it.plays) && `🎧 ${fmt(it.plays)} stream trên Spotify`,
    isNum(it.spotify) && `📈 Cao nhất #${it.spotify} BXH Spotify Việt Nam`, isNum(it.apple) && `🎵 Cao nhất #${it.apple} BXH Apple Music Việt Nam`].filter(Boolean).join("\n")}\n\nTính từ ${vnHM(it.from)} ${vnDate(it.from)} đến ${vnHM(it.at)} ${vnDate(it.at)}.${isNum(it.playsAt) ? ` Stream Spotify là số hiện lúc ${vnHM(it.playsAt)} ${vnDate(it.playsAt)}.` : ""}\n\n${tags} #Spotify`;
  const goal = it.goal && `${goalText(it.goal)} ${it.artist ? "tổng " : ""}${it.unit} trên ${it.site}`;
  const time = `${vnHM(it.at)} ngày ${vnDate(it.at)}`;
  if (it.type === "soon") return `🔥 ${who} sắp chạm mốc ${goal}!\n\nHiện tại: ${fmt(it.value)} ${it.unit}, chỉ còn ${fmt(it.left)} nữa thôi.\n${it.eta ? `Dự kiến chạm mốc khoảng ${etaText(it.eta)} (ước tính).\n` : ""}\nSố liệu lúc ${time}.\n\n${tags}`;
  if (it.type === "done") return `🎉 ${who} đã chạm mốc ${goal}${it.after ? `, chỉ ${it.after}` : ""}!\n\n${it.value ? `Con số ghi nhận lúc ${time}: ${fmt(it.value)} ${it.unit}.` : `Ghi nhận lúc ${time}.`}\n\n${tags}`;
  if (it.type === "year" && !isNum(it.value)) return `🎂 ${it.special ? it.name : `${it.what} “${it.name}”`}${it.years ? ` tròn ${it.years} năm` : ""}!\n\n${it.years ? `${isoFull(it.released)} – ${vnDate(it.eta)}` : `Ngày ${vnDate(it.eta)}`}.\n\n#SonTungMTP${it.special ? "" : ` ${tags.split(" ")[1]}`}`;
  if (it.type === "year") return `🎂 ${it.what} “${it.name}” tròn ${it.years} năm!\n\nRa mắt ngày ${isoFull(it.released)}, đến nay đã có ${fmt(it.value)} ${it.unit} trên ${it.site}${isNum(it.streams) ? ` và ${fmt(it.streams)} stream trên Spotify` : ""}.\n\nSố liệu lúc ${time}.\n\n${tags}`;
  return `📊 ${who}: ${fmt(it.value)} ${it.unit} trên ${it.site}.\n${it.gain > 0 ? `${signed(it.gain)} ${it.gainText}.\n` : ""}\nSố liệu lúc ${time}.\n\n${tags}`;
}
// One line, or two lines of about the same width; never a word alone on a line, never a break inside "Sơn Tùng M-TP".
function picLines(text, width) {
  const words = text.split(/\s+/);
  if (words.length < 4) return [text];
  const splits = [];
  for (let i = 2; i <= words.length - 2; i++) splits.push([words.slice(0, i).join(" "), words.slice(i).join(" ")]);
  const whole = splits.filter(([a, b]) => !/SƠN( TÙNG)?$/i.test(a) || !/^(TÙNG )?M-TP/i.test(b));
  return (whole.length ? whole : splits).sort((a, b) => Math.max(...a.map(width)) - Math.max(...b.map(width)))[0];
}
// The text on a transparent layer, and where it starts: made once, the photo under it can then follow a finger.
async function picTextLayer(it, sizeKey, k = PIC_SIZES[sizeKey].k) {
  const z = PIC_SIZES[sizeKey], { w: W, h: H, mid, room } = z, tx = picTexts(it);
  const head = (px) => `400 ${px}px "ST Heading", "Be Vietnam Pro", sans-serif`, sub = (px) => `400 ${px}px "ST Sub", "Be Vietnam Pro", sans-serif`;
  const body = (px, weight = 500) => `${weight} ${px}px "Be Vietnam Pro", system-ui, sans-serif`;
  const every = JSON.stringify(tx) + it.name + (it.type === "wrap" ? wrJoke(it) : "") + "0123456789.,+%";
  await Promise.all([head(60), sub(40), body(40), body(40, 600), body(40, 900), `italic ${body(40)}`].map((f) => document.fonts.load(f, every).catch(() => null)));
  const cv = Object.assign(document.createElement("canvas"), { width: W, height: H }), g = cv.getContext("2d");
  // Wrapped: a list with covers, and the owner's cloud in the corner.
  const pen = pdfPen(cv), [cloud, ...pics] = it.type === "wrap" ? await Promise.all([pdfImage("assets/logo-be-may.png"), ...(tx.list || []).map((s) => pdfImage(s.pic))]) : [];
  const width = (t, f) => { g.font = f; return g.measureText(t).width; };
  const fit = (t, font, max, room) => Math.min(max, Math.floor((max * room) / width(t, font(max))));

  // The text block, from top to bottom: [height, draw(y of its top)].
  const blocks = [], add = (h, draw) => blocks.push([h, draw]);
  const line = (t, font, color, h, base = .78) => add(h, (y) => { g.font = font; g.fillStyle = color; g.fillText(t, mid, y + h * base); });
  const name = it.name.toUpperCase();
  let lines = [name], px = fit(name, head, 112 * k, room);
  if (px < 80 * k) {
    lines = picLines(name, (t) => width(t, head(100)));
    px = Math.min(100 * k, ...lines.map((l) => fit(l, head, 100 * k, room)));
  }
  add(46 * k, (y) => {
    g.save();
    g.shadowColor = "rgba(0,0,0,.95)"; g.shadowBlur = 16;
    g.font = sub(34 * k); g.fillStyle = "#ff4152";
    for (let i = 0; i < 2; i++) g.fillText(tx.eyebrow.toUpperCase(), mid, y + 34 * k);
    g.restore();
  });
  add(8 * k);
  lines.forEach((l) => line(l, head(px), "#fff", px * 1.1, .84));
  add(14 * k * Math.min(1.6, z.gap));
  // The capitals sit in the middle of the box, which is tall enough to keep the marks (Ỷ, Ệ) off its edges.
  const box = tx.box.toUpperCase(), bpx = fit(box, head, 78 * k, room * .92);
  g.font = head(bpx);
  const cap = g.measureText("H").actualBoundingBoxAscent, ink = g.measureText(box);
  const bh = cap + 2 * Math.max(bpx * .27, Math.max(ink.actualBoundingBoxAscent - cap, ink.actualBoundingBoxDescent) + bpx * .1);
  add(bh, (y) => {
    g.font = head(bpx);
    const bw = ink.width + bpx * .62;
    g.fillStyle = "#e50914";
    g.fillRect(mid - bw / 2, y, bw, bh);
    g.fillStyle = "#fff";
    g.fillText(box, mid, y + (bh + cap) / 2);
  });
  add(20 * k * z.gap);
  // Logo, number, label; two sites get two equal columns with a thin line between them.
  const two = tx.cols.length > 1, cw = two ? room / 2 : room, at = (i) => mid + (two ? (i ? 1 : -1) * cw / 2 : 0);
  const vals = tx.cols.map((c) => (c.value ? fmt(c.value) : "")), num = (p) => body(p, 900), vpx = Math.min(...vals.filter(Boolean).map((v) => fit(v, num, 96 * k, two ? cw - 80 : cw)));
  const row = (h, draw) => tx.cols.length && add(h, (y) => tx.cols.forEach((c, i) => draw(c, at(i), y, i)));
  const colsTop = blocks.length, logo = 38 * k;
  row(logo + 10 * k, (c, x, y) => {
    if (!PIC_LOGOS[c.site]) return;
    g.save();
    g.translate(x - logo / 2, y); g.scale(logo / 24, logo / 24);
    if (c.site === "YouTube") { g.fillStyle = "#fff"; g.fillRect(8, 7, 9, 10); }
    g.fillStyle = SO[c.site.toLowerCase()].color; g.fill(new Path2D(PIC_LOGOS[c.site]));
    g.restore();
  });
  const cell = (px, font, color, h, get) => row(h, (c, x, y, i) => { g.font = font(px); g.fillStyle = color; g.fillText(get(c, i), x, y + h * .8); });
  if (vals.some(Boolean)) cell(vpx, num, "#fff", vpx * 1.08, (c, i) => vals[i]);
  cell(28 * k, body, "#c4c4cb", 42 * k, (c) => c.label);
  if (tx.cols.some((c) => c.note)) cell(26 * k, (p) => body(p, 600), "#fff", 42 * k, (c) => c.note || "");
  if (two) {
    const h = blocks.slice(colsTop).reduce((n, b) => n + b[0], 0), first = blocks[colsTop], draw = first[1];
    first[1] = (y) => { draw(y); g.fillStyle = "rgba(255,255,255,.22)"; g.fillRect(mid - 1, y + 4 * k, 2, h - 8 * k); };
  }
  if (tx.pairs) { // short rows, two side by side: logo, name, number
    const rh = 78 * k, z2 = 36 * k, half = room / 2 - 22 * k;
    for (let i = 0; i < tx.pairs.length; i += 2) add(rh, (y) => tx.pairs.slice(i, i + 2).forEach((s, n) => {
      const x = tx.pairs.length - i === 1 ? mid - half / 2 : mid - room / 2 + n * (half + 44 * k), cy = y + rh / 2;
      if (i) { g.fillStyle = "rgba(255,255,255,.14)"; g.fillRect(x, y, half, 1.5); }
      g.save(); g.translate(x, cy - z2 / 2); g.scale(z2 / 24, z2 / 24);
      if (s.icon === "youtube") { g.fillStyle = "#fff"; g.fillRect(8, 7, 9, 10); }
      g.fillStyle = SO[s.icon].color; g.fill(new Path2D(PIC_LOGOS[SO[s.icon].name] || SO_ICON[s.icon])); g.restore();
      const vf = body(32 * k, 900), nx = x + z2 + 14 * k, space = half - z2 - 14 * k - width(s.value, vf) - 12 * k;
      g.fillStyle = "#fff";
      g.textAlign = "right"; g.font = vf; g.fillText(s.value, x + half, cy + 11 * k);
      g.textAlign = "left"; g.font = body(Math.min(26 * k, fit(s.name, (p) => body(p, 600), 26 * k, space)), 600); g.fillText(s.name, nx, cy + 9 * k);
      g.textAlign = "center";
    }));
    add(8 * k);
  }
  if (tx.list) {
    const rh = 78 * k, ph = 60 * k, x0 = mid - room / 2, x1 = mid + room / 2;
    tx.list.forEach((s, i) => add(rh, (y) => {
      const cy = y + rh / 2, pw = s.wide ? ph * 1.6 : ph;
      let x = x0;
      const put = (t, font, color, at, base, align = "left") => { g.textAlign = align; g.font = font; g.fillStyle = color; g.fillText(t, at, base); g.textAlign = "center"; };
      if (i) { g.fillStyle = "rgba(255,255,255,.14)"; g.fillRect(x0, y, room, 1.5); }
      if (!s.icon && tx.list.length > 1 && !s.side) { put(String(i + 1), head(30 * k), i ? "#c4c4cb" : "#ff2a3d", x + 16 * k, cy + 11 * k, "center"); x += 46 * k; }
      if (s.icon) {
        const d = PIC_LOGOS[SO[s.icon].name] || SO_ICON[s.icon], z = 38 * k;
        g.save(); g.translate(x + 4 * k, cy - z / 2); g.scale(z / 24, z / 24);
        if (s.icon === "youtube") { g.fillStyle = "#fff"; g.fillRect(8, 7, 9, 10); }
        g.fillStyle = SO[s.icon].color; g.fill(new Path2D(d)); g.restore();
        x += 60 * k;
      } else {
        pen.pic(pics[i], x, cy - ph / 2, pw, ph, 8 * k, [...s.name][0]);
        x += pw + 18 * k;
      }
      const vf = body(28 * k, 900), side = s.value || s.side || "", vw = side ? width(side, vf) + 20 * k : 0, space = x1 - x - vw;
      put(side, vf, "#fff", x1, cy + 10 * k, "right");
      const nf = body(Math.max(20 * k, Math.min(28 * k, fit(s.name, (p) => body(p, 700), 28 * k, space))), 700);
      put(pen.cut(s.name, nf, space), nf, "#fff", x, cy + (s.note ? -3 : 10) * k);
      if (s.note) put(s.note, body(Math.min(21 * k, fit(s.note, body, 21 * k, space))), "#c4c4cb", x, cy + 25 * k);
    }));
    add(8 * k);
  }
  if (tx.bar) {
    add(18 * k);
    add(20 * k, (y) => {
      const x = mid - room * .45, bw = room * .9, bh2 = 20 * k, fill = bw * Math.min(1, tx.bar);
      g.fillStyle = "rgba(255,255,255,.14)";
      g.fillRect(x, y, bw, bh2);
      const lg = g.createLinearGradient(x, 0, x + bw, 0);
      lg.addColorStop(0, "#8f0010"); lg.addColorStop(.6, "#e50914"); lg.addColorStop(1, "#ff2a3d");
      g.fillStyle = lg;
      g.fillRect(x, y, fill, bh2);
      g.save();
      g.beginPath(); g.rect(x, y, fill, bh2); g.clip();
      g.strokeStyle = "rgba(255,255,255,.14)"; g.lineWidth = 11;
      for (let i = x - 40; i < x + fill + 40; i += 28) { g.beginPath(); g.moveTo(i, y + bh2 + 6); g.lineTo(i + bh2 + 12, y - 6); g.stroke(); }
      g.restore();
    });
    add(14 * k);
  }
  if (!tx.bar) add(12 * k);
  tx.lines.filter(Boolean).forEach((l, i) => {
    if (!Array.isArray(l)) return line(l, body(Math.min((i ? 26 : 32) * k, fit(l, body, 33 * k, room)), i ? 500 : 600), i ? "#c4c4cb" : "#fff", (i ? 40 : 46) * k);
    // [before, the number, after]: the number stands out
    add(54 * k, (y) => {
      const fonts = [body(30 * k), body(37 * k, 900), body(30 * k)], w = l.map((t, n) => width(t, fonts[n]));
      let x = mid - (w[0] + w[1] + w[2]) / 2;
      g.textAlign = "left";
      l.forEach((t, n) => { g.font = fonts[n]; g.fillStyle = n === 1 ? "#fff" : "#c4c4cb"; g.fillText(t, x, y + 40 * k); x += w[n]; });
      g.textAlign = "center";
    });
  });
  const numbers = blocks.length;
  add(30 * k, (y) => {
    const a = "SƠN TÙNG M-TP's ", b = "DATA TRACKING";
    g.font = head(21 * k);
    const wa = g.measureText(a).width, x = mid - (wa + g.measureText(b).width) / 2;
    g.textAlign = "left";
    g.fillStyle = "#fff"; g.fillText(a, x, y + 22 * k);
    g.fillStyle = "#ff2a3d"; g.fillText(b, x + wa, y + 22 * k);
    g.textAlign = "center";
  });
  line(tx.foot, body(17 * k), "#a1a1aa", 24 * k);
  const tall = (list) => list.reduce((s, b) => s + b[0], 0), foot = blocks.splice(numbers), h = tall(blocks), footTop = z.foot - tall(foot);
  // Wrapped: the comment, in italics, halfway between the last line above it and the site's name; the text above moves
  // up when the room is short. joke: where it is, so that it can be edited on the picture (openShare).
  const said = it.type === "wrap" ? wrJoke(it) : "", jpx = 31 * k, lh = jpx * 1.34, jf = `italic ${body(jpx)}`;
  const rowsOf = said || it.typing ? wrWrap(said || " ", (t) => width(t, jf), room - 40 * k) : [], jh = rowsOf.length * lh;
  const end = rowsOf.length ? Math.min(z.end, footTop - jh - (z.start ? 44 : 62) * k) : z.end, space = end - (z.start || 0);
  if (z.start && h > space && k > .6) return picTextLayer(it, sizeKey, k * Math.max(.8, space / h * .99));
  const top = z.start ? z.start + (space - h) / 2 : end - h;
  if (cloud) {
    const cw = z.logo[0];
    g.save();
    g.globalAlpha = .75; g.shadowColor = "rgba(0,0,0,.6)"; g.shadowBlur = 22;
    g.drawImage(cloud, W - z.logo[1] - cw, z.logo[2], cw, cw * cloud.naturalHeight / cloud.naturalWidth);
    g.restore();
  }
  g.textAlign = "center";
  [[blocks, top], [foot, z.foot - tall(foot)]].forEach(([list, y]) => list.forEach(([h, draw]) => { if (draw) draw(y); y += h; }));
  let joke = null;
  if (rowsOf.length) {
    // Between what the eye sees: the last baseline above and the top of the capitals below.
    const last = tx.lines.filter(Boolean).pop(), above = top + h - (!last ? (tx.pairs ? 46 : 12) : Array.isArray(last) ? 14 : 9) * k, below = footTop + 7 * k;
    const inkTop = lh * .74 - jpx * .72, inkEnd = jh - lh * .26, y = (above + below - inkTop - inkEnd) / 2, jw = Math.max(260 * k, ...rowsOf.map((l) => width(l, jf))) + 40 * k;
    joke = { x: mid - jw / 2, y, w: jw, h: jh, px: jpx, lh };
    g.font = jf; g.fillStyle = "#fff";
    if (!it.typing) rowsOf.forEach((l, i) => g.fillText(l, mid, y + lh * i + lh * .74)); // else the text box over it shows the words
  }
  return { cv, top, joke };
}
// Where the photo goes before anyone moves it: {x, y, w, h} of its usable part.
function picPlace(photo, img, size, top) {
  photo = { ...photo, ...photo[size.key] };
  const { w: W, h: H, k, faceX: mid, start, sky, chin, ...z } = size, iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
  if (photo.cut) {
    const bottom = start ? H : top + 150 * k, room = bottom - sky, s = Math.min(room / ih, (start ? 980 : W * .9) / iw);
    return { sx: 0, x: mid - iw * s * photo.mid, y: bottom - ih * s, w: iw * s, h: ih * s };
  }
  const facePx = chin ? Math.min(z.facePx, (top - 60) / 1.65) : z.facePx, faceY = chin ? Math.min(z.faceY, top - 60 - facePx * .85) : z.faceY;
  const [fx, fy, fh] = photo.face, sx = (photo.from || 0) * iw, need = start ? H : top + 170 * k; // how far down the photo has to reach
  const wide = photo.dark || photo.from ? 0 : mid / (Math.min(fx, 1 - fx) * iw); // wide enough to fill both sides with him in the middle
  const s = Math.max(start ? wide * (W - mid) / mid : wide, need / ih, fh ? facePx / (fh * ih) : 0);
  return { sx, x: mid - fx * iw * s + sx * s, y: Math.min(0, Math.max(faceY - fy * ih * s, need - ih * s)), w: (iw - sx) * s, h: ih * s };
}
const picMoved = (b, v) => { const w = b.w * v.z, h = b.h * v.z; return { ...b, x: b.x + b.w / 2 + v.x - w / 2, y: b.y + b.h / 2 + v.y - h / 2, w, h }; };
function paintPicture(cv, layer, photo, img, size, view) {
  const { w: W, h: H, k, mid, room, start } = size, top = layer.top, g = cv.getContext("2d");
  const p = picMoved(picPlace(photo, img, size, top), view), iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
  g.fillStyle = "#050505";
  g.fillRect(0, 0, W, H);
  g.imageSmoothingQuality = "high";
  const glow = (x, y, r, c) => { const rg = g.createRadialGradient(x, y, 0, x, y, r); rg.addColorStop(0, c); rg.addColorStop(1, "rgba(229,9,20,0)"); g.fillStyle = rg; g.fillRect(0, 0, W, H); };
  if (photo.cut) glow(p.x + p.w * photo.mid, p.y + p.h * .55, p.h * .75, "rgba(229,9,20,.62)");
  g.drawImage(img, p.sx, 0, iw - p.sx, ih, p.x, p.y, p.w, p.h);
  if (!photo.cut) {
    const melt = (x0, y0, x1, y1) => { // the photo stops inside the picture: let that edge melt into the black
      const lg = g.createLinearGradient(x0, y0, x1, y1);
      lg.addColorStop(0, "#050505"); lg.addColorStop(1, "rgba(5,5,5,0)");
      g.fillStyle = lg;
      if (y0 === y1) g.fillRect(Math.min(x0, x1) - 1, 0, Math.abs(x1 - x0) + 2, H);
      else g.fillRect(0, y0 - 1, W, y1 - y0 + 2);
    };
    const soft = Math.min(170, p.w / 4);
    if (p.x > 0) melt(p.x, 0, p.x + soft, 0);
    if (p.x + p.w < W) melt(p.x + p.w, 0, p.x + p.w - soft, 0);
    if (p.y > 0) melt(0, p.y, 0, p.y + soft);
  }
  const shade = (x0, y0, x1, y1) => {
    const fade = g.createLinearGradient(x0, y0, x1, y1);
    [[0, 0], [.3, .32], [.58, .76], [.8, .93], [1, 1]].forEach(([p, a]) => fade.addColorStop(p, `rgba(5,5,5,${a})`));
    g.fillStyle = fade;
  };
  if (start) { // the photo fades to black towards the text on its left
    if (!photo.cut && p.y + p.h < H) { shade(0, p.y + p.h - 200, 0, p.y + p.h - 2); g.fillRect(0, p.y + p.h - 200, W, H); }
    const x1 = mid + room / 2 - 60, x0 = x1 + 330;
    shade(x0, 0, x1, 0);
    g.fillRect(0, 0, x0, H);
  } else {
    const fadeEnd = Math.min(p.y + p.h - 4, top + 170 * k), fadeTop = Math.min(top - 250 * k, fadeEnd - 200);
    shade(0, fadeTop, 0, fadeEnd);
    g.fillRect(0, fadeTop, W, H - fadeTop);
  }
  if (size.corner) glow(W, H, size.corner, "rgba(229,9,20,.2)"); // the bulletin
  else glow(mid, H + 160, H * .42, "rgba(229,9,20,.34)");
  g.drawImage(layer.cv, 0, 0);
}
// own: the photo picked on this device; it lives in this page's memory only and is gone when the page closes.
const PIC = { size: "tall", photo: null, own: null, views: {}, url: null, file: null, seq: 0 };
async function picOwnPhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    // Phone photos are far larger than the picture: a smaller copy keeps dragging smooth.
    const s = Math.min(1, 2600 / Math.max(img.naturalWidth, img.naturalHeight));
    const cv = Object.assign(document.createElement("canvas"), { width: Math.round(img.naturalWidth * s), height: Math.round(img.naturalHeight * s) });
    const g = cv.getContext("2d");
    g.imageSmoothingQuality = "high";
    g.fillStyle = "#050505"; // under a transparent PNG
    g.fillRect(0, 0, cv.width, cv.height);
    g.drawImage(img, 0, 0, cv.width, cv.height);
    const t = 116 / Math.min(cv.width, cv.height), th = Object.assign(document.createElement("canvas"), { width: cv.width * t, height: cv.height * t });
    th.getContext("2d").drawImage(cv, 0, 0, th.width, th.height);
    return { id: "own", face: [.5, .38, 0], img: cv, thumb: th.toDataURL("image/jpeg", .8) };
  } finally { URL.revokeObjectURL(url); }
}
// The parts of the window that every picture shares: the preview to drag, the background photos, the buttons.
const PIC_LEFT = `<div class="pic-left">
        <div class="pic-view" id="picView"><canvas id="picCanvas" role="img" aria-label="Ảnh xem trước"></canvas><span class="muted" id="picWait">Đang vẽ ảnh…</span></div>
        <div class="pic-tools"><button type="button" class="btn ghost sm" id="picMove" aria-pressed="false">Chỉnh hình</button>
          <label>Thu phóng <input type="range" id="picZoom" min="-100" max="200" value="0"></label>
          <button type="button" class="btn ghost sm" id="picReset">Đặt lại</button></div>
        <p class="faint pic-hint" id="picHint"></p>
      </div>`;
const picBackgrounds = (photos) => `<div class="field"><label>Hình nền</label>
          <div class="pic-own"><button type="button" class="btn ghost mine" id="picMine" aria-label="Ảnh của bạn" hidden><img alt=""></button><button type="button" class="btn ghost" id="picPick">↑ Tải ảnh của bạn lên</button><input type="file" id="picFile" accept="image/*" hidden></div>
          <p class="faint pic-hint">Ảnh chỉ mở trên máy bạn, không gửi đi và không lưu&nbsp;lại.</p>
          <div class="pic-photos" id="picPhotos">${photos.map((p, i) => `<button type="button" data-v="${p.id}" class="${p.cut ? "cut" : ""}" aria-label="Hình nền ${i + 1}"><img src="assets/${p.id}" alt="" loading="lazy" ${p.face ? `style="object-position:${p.face[0] * 100}% ${p.face[1] * 100}%"` : ""}></button>`).join("")}</div></div>`;
const picButtons = (what) => `<div class="row pic-do"><button type="button" class="btn" id="picSave" disabled>Lưu ${what} về máy</button><button type="button" class="btn ghost" id="picSend" hidden>Chia sẻ</button></div>`;
// Makes the preview work: choosing, dragging and zooming the photo, saving and sending. o: size() and layer() of the
// picture on show, file(canvas) → the File to save, drawn() after another photo or size is chosen. Returns draw().
function picEditor(o) {
  const cv = $("#picCanvas"), zoom = $("#picZoom"), touch = matchMedia("(pointer: coarse)").matches;
  const view = () => (PIC.views[`${PIC.photo}:${o.size().key}`] ||= { x: 0, y: 0, z: 1 });
  let now = null, frame = 0, moving = false; // now: what is on the canvas {layer, photo, img}
  const paint = () => {
    frame = 0;
    if (!now) return;
    paintPicture(cv, now.layer, now.photo, now.img, o.size(), view());
    zoom.value = Math.round(Math.log2(view().z) * 100);
  };
  // The file is made once the picture has been still for a moment.
  const makeFile = debounce(async () => {
    const seq = PIC.seq;
    if (!cv.isConnected || !now) return;
    if (frame) { cancelAnimationFrame(frame); paint(); }
    let f = null;
    try { f = await o.file(cv); } catch (e) { console.error(e); }
    if (seq !== PIC.seq || !cv.isConnected) return;
    if (!f) return toast({ title: "Chưa tạo được file", body: "Bạn đóng cửa sổ này rồi thử lại nhé.", level: "warning" });
    if (PIC.url) URL.revokeObjectURL(PIC.url);
    PIC.file = f;
    PIC.url = URL.createObjectURL(f);
    $("#picSave").disabled = $("#picSend").disabled = false;
    $("#picSend").hidden = !(navigator.canShare && navigator.canShare({ files: [f] }));
  }, 250);
  const changed = () => {
    PIC.seq++;
    $("#picSave").disabled = $("#picSend").disabled = true;
    frame ||= requestAnimationFrame(paint);
    makeFile();
  };
  // Move by (dx, dy) and zoom by r around the point (fx, fy), all in picture pixels; part of the photo always stays in view.
  const adjust = (dx, dy, r = 1, fx = null, fy = null) => {
    if (!now) return;
    const v = view(), { w: W, h: H, faceX, faceY, mid, room, start } = o.size(), base = picPlace(now.photo, now.img, o.size(), now.layer.top);
    const cx = base.x + base.w / 2, cy = base.y + base.h / 2, z = Math.min(4, Math.max(.5, v.z * r)), q = z / v.z;
    if (fx == null) { fx = faceX; fy = faceY; }
    v.x = fx + (cx + v.x - fx) * q + dx - cx;
    v.y = fy + (cy + v.y - fy) * q + dy - cy;
    v.z = z;
    const p = picMoved(base, v), keep = 220, left = start ? mid + room / 2 : 0, low = start ? H : now.layer.top;
    v.x += Math.max(0, left + keep - (p.x + p.w)) - Math.max(0, p.x - (W - keep));
    v.y += Math.max(0, keep - (p.y + p.h)) - Math.max(0, p.y - (low - keep));
    changed();
  };
  const setMoving = (on) => {
    moving = on;
    $("#picView").classList.toggle("moving", on);
    $("#picMove").textContent = on ? "Xong" : "Chỉnh hình";
    $("#picMove").setAttribute("aria-pressed", String(on));
    $("#picHint").textContent = !touch ? "Kéo hình để di chuyển, dùng thanh trượt để thu phóng." : on ? "Kéo để di chuyển, chụm hai ngón để thu phóng." : "Bấm Chỉnh hình để kéo và thu phóng bằng tay.";
  };
  const draw = async () => {
    const seq = ++PIC.seq;
    now = null;
    $$("#picPhotos button").forEach((b) => b.classList.toggle("on", b.dataset.v === PIC.photo));
    $("#picMine").hidden = !PIC.own;
    $("#picMine").classList.toggle("on", PIC.photo === "own");
    if (PIC.own) $("#picMine img").src = PIC.own.thumb;
    $("#picPick").textContent = PIC.own ? "Đổi ảnh khác" : "↑ Tải ảnh của bạn lên";
    if (o.drawn) o.drawn();
    $("#picSave").disabled = $("#picSend").disabled = true;
    try {
      const photo = PIC.photo === "own" ? PIC.own : PIC_PHOTOS.find((p) => p.id === PIC.photo);
      const [img, layer] = await Promise.all([photo.img || picImage(photo.id), o.layer()]);
      if (seq !== PIC.seq || !cv.isConnected) return;
      cv.width = o.size().w;
      cv.height = o.size().h;
      now = { photo, img, layer };
      paint();
      $("#picWait").hidden = true;
      makeFile();
    } catch (e) {
      if (seq === PIC.seq) toast({ title: "Chưa vẽ được ảnh", body: "Kiểm tra mạng rồi chọn lại hình nền.", level: "warning" });
    }
  };
  // One finger (or the mouse) moves, two fingers move and zoom. On a touch screen only after "Chỉnh hình", so that
  // scrolling past the picture never moves it by accident.
  const fingers = new Map();
  const at = (e) => { const b = cv.getBoundingClientRect(), k = cv.width / b.width; return [(e.clientX - b.left) * k, (e.clientY - b.top) * k]; };
  const grip = () => { const p = [...fingers.values()], n = p.length; return { n, x: p.reduce((s, a) => s + a[0], 0) / n, y: p.reduce((s, a) => s + a[1], 0) / n, d: n > 1 ? Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) : 0 }; };
  cv.onpointerdown = (e) => {
    if ((e.pointerType === "touch" && !moving) || e.button || fingers.size > 1) return;
    e.preventDefault();
    cv.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId, at(e));
  };
  cv.onpointermove = (e) => {
    if (!fingers.has(e.pointerId)) return;
    const a = grip();
    fingers.set(e.pointerId, at(e));
    const b = grip();
    adjust(b.x - a.x, b.y - a.y, a.d > 20 && b.d > 20 ? b.d / a.d : 1, a.x, a.y);
  };
  cv.onpointerup = cv.onpointercancel = cv.onlostpointercapture = (e) => fingers.delete(e.pointerId);
  cv.addEventListener("wheel", (e) => { // trackpad pinch, or Ctrl + wheel; a plain wheel still scrolls
    if (!e.ctrlKey) return;
    e.preventDefault();
    adjust(0, 0, Math.exp(-e.deltaY / 200), ...at(e));
  }, { passive: false });
  zoom.oninput = () => adjust(0, 0, 2 ** (zoom.value / 100) / view().z);
  $("#picReset").onclick = () => { delete PIC.views[`${PIC.photo}:${o.size().key}`]; if (now) changed(); };
  $("#picMove").onclick = () => setMoving(!moving);
  $$("#picPhotos button").forEach((b) => (b.onclick = () => { PIC.photo = b.dataset.v; draw(); }));
  $("#picMine").onclick = () => { PIC.photo = "own"; draw(); };
  $("#picPick").onclick = () => $("#picFile").click();
  $("#picFile").onchange = async (e) => {
    const f = e.target.files[0];
    e.target.value = ""; // the same photo can be picked again
    if (!f) return;
    try { PIC.own = await picOwnPhoto(f); }
    catch (err) { return toast({ title: "Không mở được ảnh này", body: "Bạn thử ảnh JPG hoặc PNG nhé.", level: "warning" }); }
    if (!cv.isConnected) return;
    PIC.photo = "own";
    Object.keys(PIC.views).filter((k) => k.startsWith("own:")).forEach((k) => delete PIC.views[k]);
    setMoving(touch);
    draw();
  };
  $("#picSave").onclick = () => {
    const a = Object.assign(document.createElement("a"), { href: PIC.url, download: PIC.file.name });
    document.body.appendChild(a);
    a.click();
    a.remove();
  };
  $("#picSend").onclick = () => navigator.share({ files: [PIC.file] }).catch(() => {});
  setMoving(false);
  draw();
  return draw;
}
function openShare(it, typing = false) {
  const photos = PIC_PHOTOS.filter((p) => !p.only || p.id === it.photo);
  const songPhoto = it.photo && photos.some((p) => p.id === it.photo) ? it.photo : /supercar/i.test(it.name) ? "cover-supercar.jpg" : null;
  PIC.photo = songPhoto || PIC_PHOTOS[it.artist ? 0 : [...it.key].reduce((s, c) => s + c.charCodeAt(0), 0) % 3].id;
  PIC.views = {};
  openModal(`<div class="pic">
    <h2 class="h2">Tạo ảnh <span class="hl">để đăng.</span></h2>
    <div class="pic-grid">
      ${PIC_LEFT}
      <div class="pic-side">
        <div class="field"><label>Khổ ảnh</label><div class="seg" id="picSize">${Object.entries(PIC_SIZES).map(([k, z]) => `<button type="button" data-v="${k}">${z.label[0]}<small>${z.label[1]}</small></button>`).join("")}</div></div>
        ${it.type === "wrap" ? `<div class="field"><label>Câu bình luận</label>
          <div class="pic-says"><button type="button" class="btn ghost" id="wrEdit">Sửa câu</button><button type="button" class="btn ghost" id="wrOther">Đổi câu khác</button><button type="button" class="btn ghost" id="wrNone">Bỏ câu</button></div>
          <p class="faint pic-hint">Bấm vào câu trên hình để gõ lại. Câu đã sửa được nhớ trên máy&nbsp;này.</p></div>` : ""}
        ${picBackgrounds(photos)}
        ${picButtons("ảnh")}
        <div class="field"><label for="picCaption">Caption (sửa được)</label><textarea class="input" id="picCaption" rows="9">${esc(picCaption(it))}</textarea></div>
        <button type="button" class="btn ghost" id="picCopy">Sao chép caption</button>
        ${it.type === "soon" ? `<p class="faint pic-note">Mốc này chưa đạt, nên ảnh ghi “Sắp chạm mốc” và ngày ước&nbsp;tính. Khi đạt rồi, ảnh “Đã chạm mốc” nằm ở mục Vừa đạt trong tab Lịch&nbsp;mốc.</p>` : ""}
        ${it.type === "year" && isNum(it.value) ? `<p class="faint pic-note">Số trên ảnh là số lúc này. Gần đến ngày đăng, bạn mở lại để lấy số mới&nbsp;nhất.</p>` : ""}
      </div>
    </div></div>`);
  const file = () => it.file ? `${it.file}-${PIC_SIZES[PIC.size].file}.png` : `${slugify(it.name)}-${it.type === "soon" ? "sap-cham-" : it.type === "done" ? "da-cham-" : ""}${it.type === "year" ? (it.years ? `${it.years}-nam` : vnDate(it.eta).replace(/\//g, "-")) : it.goal || slugify(it.label)}-${PIC_SIZES[PIC.size].file}.png`;
  const layers = {}, size = () => (it.type === "wrap" ? WR_SIZES : PIC_SIZES)[PIC.size];
  const said = it.type === "wrap" ? wrTyping(it, () => { for (const k in layers) delete layers[k]; draw(); }, size, typing) : null;
  const draw = picEditor({
    size, layer: () => (layers[PIC.size] ||= picTextLayer(it, PIC.size)).then((l) => { if (said) said(l); return l; }),
    drawn: () => { $$("#picSize button").forEach((b) => b.classList.toggle("on", b.dataset.v === PIC.size)); $(".pic-grid").dataset.size = PIC.size; },
    file: (cv) => new Promise((done) => cv.toBlob((b) => done(b && new File([b], file(), { type: "image/png" })), "image/png")),
  });
  $$("#picSize button").forEach((b) => (b.onclick = () => { PIC.size = b.dataset.v; draw(); }));
  $("#picCopy").onclick = async () => {
    const box = $("#picCaption");
    try { await navigator.clipboard.writeText(box.value); } catch (e) { box.select(); document.execCommand("copy"); }
    toast({ title: "Đã sao chép caption", level: "success" });
  };
}

/* ------------------------------------------------ weekly bulletin (private view) */
// Written by the update machine every Monday morning (tracker/weekly.py) and shown as it was sent: numbers and text.
const wkDay = (iso) => isoDate(iso).slice(0, 5);
const wkName = (r) => `${r.from.slice(0, 4) === r.to.slice(0, 4) ? wkDay(r.from) : isoDate(r.from)} – ${isoDate(r.to)}`;
const wkGain = (g, approx = g.est) => (isNum(g.gain) ? `<span class="${g.gain > 0 ? "up" : g.gain < 0 ? "down" : "faint"}">${approx ? "≈&nbsp;" : ""}${signed(g.gain)}</span>` : `<span class="faint">${NA}</span>`);
const wkPrev = (g) => (isNum(g.prev) ? signed(g.prev) : `<span class="faint">${NA}</span>`);
const wkCell = (cover, name, note = "", wide = false) => `<div class="song-cell${wide ? " wide" : ""}">${cover ? `<img src="${esc(cover)}" alt="" loading="lazy">` : ""}<div><b>${esc(name)}</b>${note ? `<small>${esc(note)}</small>` : ""}</div></div>`;
function wkKpi(label, g) {
  return `<div class="card kpi"><small>${label}</small>
    ${g ? `<div class="v num">${wkGain(g)}</div><div class="d">Hiện có <b class="num">${g.est_value ? "≈ " : ""}${fmt(g.value)}</b></div><div class="d">Tuần trước <b class="num">${wkPrev(g)}</b></div>`
      : `<div class="v">${NA}</div><div class="d">Chưa có số của tuần&nbsp;này</div>`}</div>`;
}
function wkTop(title, rows, unit, open, wide) {
  return `<div class="card"><h3 class="card-title">${title}</h3>${rows.length ? `<ol class="wk-top">${rows.map((s, i) => `<li class="clickable" ${open}="${esc(s.id)}">
    <span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span>${wkCell(s.cover, s.name, s.kind || "", wide)}
    <div class="wk-num"><b class="num">${wkGain(s)}</b><small class="num">tuần trước ${wkPrev(s)}</small></div></li>`).join("")}</ol>`
    : `<div class="empty">Chưa có số ${unit} của tuần này.</div>`}</div>`;
}
function wkChart(c) {
  if (!c) return `<div class="card"><div class="empty">Chưa có bảng xếp hạng của tuần này.</div></div>`;
  const size = (s) => (s.was || 201) - s.pos;
  const move = (s) => (!c.base ? `<span class="faint">${NA}</span>` : !s.was ? `<span class="up">Mới vào</span>`
    : size(s) > 0 ? `<span class="up">▲ ${size(s)}</span>` : size(s) < 0 ? `<span class="down">▼ ${-size(s)}</span>` : `<span class="faint">giữ hạng</span>`);
  const rows = c.rows.map((s) => `<tr class="clickable" data-song="${esc(s.id)}"><td>${wkCell(s.cover, s.name)}</td><td class="r num"><b>#${s.pos}</b></td>
    <td class="r num">${s.was ? `#${s.was}` : `<span class="faint wk-out">ngoài Top&nbsp;200</span>`}</td><td class="r num">${move(s)}</td><td class="r num wk-best">#${s.best}</td></tr>`)
    .concat(c.left.map((s) => `<tr class="clickable" data-song="${esc(s.id)}"><td>${wkCell(s.cover, s.name)}</td><td class="r"><span class="faint wk-out">ngoài Top&nbsp;200</span></td><td class="r num">#${s.was}</td><td class="r"><span class="down">Rời bảng</span></td><td class="r faint wk-best">${NA}</td></tr>`));
  return rows.length ? `<div class="table-wrap"><table class="wk-table"><thead><tr><th>Bài hát</th><th class="r">${wkDay(c.date)}</th><th class="r">${c.base ? wkDay(c.base) : "Tuần trước"}</th><th class="r">Thay đổi</th><th class="r wk-best">Cao nhất tuần</th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`
    : `<div class="card"><div class="empty">Tuần này không có bài nào trong Top 200.</div></div>`;
}
const wkViews = (v) => `${v.rounded ? "≈ " : ""}${fmt(v.views)}`;
const wkClip = (v, own) => `<a class="wk-clip" href="${TT_ROOT}/@${encodeURIComponent(v.handle)}/video/${encodeURIComponent(v.id)}" target="_blank" rel="noopener noreferrer">
  <span class="wk-poster"><img src="data/tt/${encodeURIComponent(v.id)}.jpg" alt="" loading="lazy"></span>
  <b class="num">${own && !v.new ? `${v.rounded ? "≈ " : ""}${signed(v.gain)}` : wkViews(v)}</b><small>${own && !v.new ? "lượt xem trong tuần" : "lượt xem"}</small>
  <span class="wk-who">${own ? (v.new ? "Video mới" : `Đăng ${vnDate(v.at)}`) : `@${esc(v.handle)}`}</span>
  ${v.stance ? `<i class="tt-mood ${esc(v.stance)}">${esc(v.stance)}</i>` : ""}<span class="wk-cap">${esc(v.text || "")}</span></a>`;
// Spotify had not counted Sunday yet when the bulletin was written: said wherever the week's streams are shown.
const wkStreams = (r) => `Stream Spotify${(r.spotify_missing || []).includes("end") ? " (thiếu\u00a0Chủ\u00a0nhật)" : ""}`;
async function pageWeekly() {
  const { reports } = await api("/api/weekly");
  const head = (line) => pageHead("Bản tin", "tuần.", line, "photo-weekly.jpg", "Sơn Tùng M-TP", "r");
  if (!reports.length) return `<section class="page wk">${head(`Tổng kết số liệu mỗi tuần, có vào sáng thứ&nbsp;Hai.`)}<div class="card"><div class="empty">Bản tin đầu tiên sẽ có sau 08:00 sáng thứ&nbsp;Hai.</div></div></section>`;
  const r = reports.find((x) => x.id === S.week) || reports[0], sp = r.spotify, tt = r.tiktok;
  return `<section class="page wk">
    ${head(`Tuần ${wkName(r)}.<br>Tính từ 0:00 thứ Hai ${wkDay(r.from)} đến hết Chủ&nbsp;nhật&nbsp;${wkDay(r.to)}.`)}
    <div class="row toolbar wk-tools">
      ${reports.length > 1 ? `<select class="input" id="wkPick" aria-label="Chọn tuần">${reports.map((x) => `<option value="${esc(x.id)}" ${x === r ? "selected" : ""}>Tuần ${wkName(x)}</option>`).join("")}</select>` : ""}
      <button class="btn" id="wkPost">Hình đăng Facebook</button>
      <button class="btn ghost" id="wkPdf">Tạo PDF</button>
      <button class="btn ghost" id="wkCopy">Sao chép bản chữ</button>
      ${navigator.share ? `<button class="btn ghost" id="wkSend">Gửi bản chữ</button>` : ""}
    </div>
    ${(r.spotify_missing || []).includes("end") && Date.now() / 1000 < r.t1 + 13 * 3600 ? `<div class="card wk-wait">Spotify chưa có số của Chủ nhật. Khi có, app tự bổ sung vào bản tin rồi gửi thông báo cho bạn, trễ nhất khoảng 13:00 thứ&nbsp;Hai.</div>` : ""}
    <div class="grid g4 wk-kpis">${wkKpi(wkStreams(r), sp.total)}${wkKpi("Lượt xem YouTube", r.youtube)}${wkKpi("Monthly listeners", sp.ml)}${wkKpi("Followers Spotify", sp.followers)}</div>
    ${r.milestones.length ? `<div class="card card-red wk-done"><h3 class="card-title">Mốc đạt trong tuần</h3><ul>${r.milestones.map((m) => `<li><b>${esc(m.title)}</b> <span class="faint">${vnDay(m.ts)}</span></li>`).join("")}</ul></div>` : ""}
    <div class="grid g2 wk-pair">${wkTop("Bài hát tăng nhiều stream nhất", r.songs, "stream", "data-song", false)}${wkTop("MV tăng nhiều lượt xem nhất", r.mvs, "lượt xem", "data-yt", true)}</div>
    <div class="section"><h2 class="h3">Hạng Spotify Việt Nam</h2>${wkChart(r.chart)}</div>
    <div class="section"><h2 class="h3">Follower mạng xã hội</h2><div class="table-wrap"><table class="wk-table"><thead><tr><th>Nền tảng</th><th class="r">Follower</th><th class="r">Trong tuần</th><th class="r">Tuần trước</th></tr></thead>
      <tbody>${r.followers.map((f) => `<tr><td><b>${esc(f.name)}</b></td><td class="r num">${isNum(f.value) ? `${f.est_value ? "≈ " : ""}${fmt(f.value)}` : NA}</td><td class="r num">${wkGain(f)}</td><td class="r num">${wkPrev(f)}</td></tr>`).join("")}
      ${isNum(r.subs) ? `<tr><td><b>YouTube</b></td><td class="r num">≈ ${fmt(r.subs)}</td><td class="r faint">${NA}</td><td class="r faint">${NA}</td></tr>` : ""}</tbody></table></div></div>
    <div class="section"><h2 class="h3">Clip TikTok nổi bật về Sơn Tùng</h2>${tt.clips.length ? `<div class="wk-clips">${tt.clips.map((v) => wkClip(v, false)).join("")}</div>` : `<div class="card"><div class="empty">Chưa có clip nào được lưu trong tuần này.</div></div>`}</div>
    ${tt.own.length ? `<div class="section"><h2 class="h3">Video TikTok của Sơn Tùng</h2><div class="wk-clips own">${tt.own.map((v) => wkClip(v, true)).join("")}</div></div>` : ""}
    <div class="section"><h2 class="h3">Bản chữ để gửi</h2>
      <textarea class="input wk-text" id="wkText" rows="14" aria-label="Nội dung bản tin, sửa được trước khi sao chép">${esc(r.text)}</textarea>
      <p class="faint wk-hint">Bạn có thể sửa ở đây trước khi sao&nbsp;chép.</p></div>
    ${methodNote("Ghi chú:", [...r.notes.map(esc),
      "Spotify tới sáng hôm sau mới có số của hôm trước. Số của Chủ nhật có vào sáng thứ Hai, nên vẫn tính vào tuần vừa&nbsp;xong.",
      "Mỗi bản tin được giữ nguyên như lúc làm. Chỉ phần Spotify được bổ sung nếu Spotify cập nhật thêm trước 13:00 thứ&nbsp;Hai.",
      "Hạng Spotify Việt Nam lấy bảng mới nhất có được lúc làm bản tin. Bảng này thường ra chậm 1–2&nbsp;ngày.",
      "Clip TikTok về Sơn Tùng là clip đăng trong tuần từ các kênh app theo dõi. App đọc lượt xem trong khoảng 2 ngày đầu sau khi clip&nbsp;đăng.",
      "Dấu ≈ là số ước tính, hoặc số TikTok và YouTube đã làm&nbsp;tròn.",
    ])}
    ${src([["Spotify", tungSpotify()], ["YouTube", YT_CHANNEL], ["kworb.net", VN_CHART_URL], ["Facebook", "https://www.facebook.com/MTP.Fan"], ["Instagram", "https://www.instagram.com/sontungmtp/"], ["TikTok", `${TT_ROOT}/@${TT_OWN}`], ["Threads", "https://www.threads.com/@sontungmtp"], ["X", "https://x.com/sontungmtp777"]])}
    <p class="faint wk-made">Làm lúc ${fmtDT(r.made_at)}${r.completed_at ? `, cập nhật lại lúc&nbsp;${fmtDT(r.completed_at)}` : ""}</p>
  </section>`;
}
function afterWeekly() {
  const box = $("#wkText");
  if (!box) return;
  if ($("#wkPick")) $("#wkPick").onchange = (e) => { S.week = e.target.value; e.target.blur(); render(true); };
  const make = (post) => async () => {
    const { reports } = await api("/api/weekly");
    openPdf(reports.find((x) => x.id === S.week) || reports[0], post);
  };
  $("#wkPost").onclick = make(true);
  $("#wkPdf").onclick = make(false);
  $("#wkCopy").onclick = async () => {
    try { await navigator.clipboard.writeText(box.value); } catch (e) { box.select(); document.execCommand("copy"); }
    toast({ title: "Đã sao chép bản chữ", level: "success" });
  };
  if ($("#wkSend")) $("#wkSend").onclick = () => navigator.share({ text: box.value }).catch(() => {});
  $$(".wk-poster img").forEach((img) => (img.onerror = () => img.remove()));
}

/* ---- the bulletin as a PDF: four pages drawn on a canvas in the browser, saved as pictures in one file.
   Its first page also makes the 4:5 picture for a Facebook post, with the owner's logo; the other pages stay private. */
const PG = { w: 1240, h: 1754, post: 1550, x: 70, z: 1.6, green: "#2bd576", red: "#ff2a3d", soft: "#b4b4bd", dim: "#85858f" };
const pgHead = (px) => `400 ${px}px "ST Heading", "Be Vietnam Pro", sans-serif`, pgSub = (px) => `400 ${px}px "ST Sub", "Be Vietnam Pro", sans-serif`;
const pgBody = (px, weight = 500) => `${weight} ${px}px "Be Vietnam Pro", system-ui, sans-serif`;
const PDF_PHOTOS = ["newsong-wait.jpg", "newsong-end.jpg", "photo-rain.jpg"]; // the first page's photo: another one each week
async function pdfImage(...urls) {
  for (const url of urls.filter(Boolean)) {
    const img = new Image();
    if (/^https:/.test(url)) img.crossOrigin = "anonymous"; // a picture that may not be copied is refused here, not in the file
    img.src = url;
    try { await img.decode(); return img; } catch (e) { /* the next one */ }
  }
  return null;
}
// Drawing helpers around one page's canvas.
function pdfPen(cv) {
  const g = cv.getContext("2d");
  const o = { g, links: [] };
  o.width = (t, font) => { g.font = font; return g.measureText(t).width; };
  o.fit = (t, font, max, room) => { const w = o.width(t, font(max)); return w > room ? Math.floor((max * room * 10) / w) / 10 : max; };
  o.cut = (t, font, room) => {
    if (o.width(t, font) <= room) return t;
    let s = [...t];
    while (s.length && o.width(`${s.join("").trim()}…`, font) > room) s.pop();
    return `${s.join("").trim()}…`;
  };
  o.text = (t, x, y, font, color = "#fff", align = "left") => { g.font = font; g.fillStyle = color; g.textAlign = align; g.fillText(t, x, y); return g.measureText(t).width; };
  // [[text, font, color], …] on one line
  o.run = (parts, x, y, align = "left") => {
    const w = parts.map(([t, f]) => o.width(t, f)), all = w.reduce((a, b) => a + b, 0);
    let at = align === "right" ? x - all : align === "center" ? x - all / 2 : x;
    parts.forEach(([t, f, c], i) => { o.text(t, at, y, f, c); at += w[i]; });
    return all;
  };
  // Lines no wider than room; a word is never left alone on the last one.
  o.wrap = (t, font, room) => {
    const lines = [];
    t.split(/\s+/).forEach((word) => {
      const last = lines[lines.length - 1];
      if (last && o.width([...last, word].join(" "), font) <= room) last.push(word); else lines.push([word]);
    });
    const end = lines[lines.length - 1], before = lines[lines.length - 2];
    if (before && end.length === 1 && before.length > 2) end.unshift(before.pop());
    return lines.map((l) => l.join(" "));
  };
  o.box = (x, y, w, h, { r = 18, fill = "#111114", line = "rgba(255,255,255,.1)" } = {}) => {
    g.beginPath(); g.roundRect(x, y, w, h, r);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (line) { g.strokeStyle = line; g.lineWidth = 1.5; g.stroke(); }
  };
  // The picture fills the box (cropped around fy); without one, a red tile with the first letter.
  o.pic = (img, x, y, w, h, r = 12, letter = "♪", fy = .5) => {
    g.save();
    g.beginPath(); g.roundRect(x, y, w, h, r); g.clip();
    if (img) {
      const s = Math.max(w / img.naturalWidth, h / img.naturalHeight), iw = img.naturalWidth * s, ih = img.naturalHeight * s;
      g.imageSmoothingQuality = "high";
      g.drawImage(img, x - (iw - w) / 2, y - (ih - h) * fy, iw, ih);
    } else {
      const lg = g.createLinearGradient(x, y, x + w, y + h);
      lg.addColorStop(0, "#8f0010"); lg.addColorStop(1, "#2a0509");
      g.fillStyle = lg; g.fillRect(x, y, w, h);
      o.text(letter, x + w / 2, y + h / 2 + h * .15, pgBody(Math.min(w, h) * .42, 800), "rgba(255,255,255,.75)", "center");
    }
    g.restore();
  };
  o.bar = (x, y, w, h, part, color = "#e50914") => {
    g.fillStyle = "rgba(255,255,255,.1)"; g.beginPath(); g.roundRect(x, y, w, h, h / 2); g.fill();
    if (part > 0) { g.fillStyle = color; g.beginPath(); g.roundRect(x, y, Math.max(h, w * Math.min(1, part)), h, h / 2); g.fill(); }
  };
  o.icon = (d, x, y, size, color) => { g.save(); g.translate(x, y); g.scale(size / 24, size / 24); g.fillStyle = color; g.fill(new Path2D(d)); g.restore(); };
  o.section = (t, y, note = "") => {
    g.fillStyle = "#e50914"; g.fillRect(PG.x, y - 27, 9, 34);
    o.text(t, PG.x + 26, y, pgSub(35));
    if (note) o.text(note, PG.w - PG.x, y, pgBody(20), PG.dim, "right");
  };
  return o;
}
const pdfGain = (g) => (g && isNum(g.gain) ? `${g.est ? "≈ " : ""}${signed(g.gain)}` : NA);
const pdfColor = (n) => (n > 0 ? PG.green : n < 0 ? PG.red : PG.soft);

function pdfBase(p, r, title) {
  const { g } = p, { w: W, h: H, x: X } = PG;
  g.fillStyle = "#050505"; g.fillRect(0, 0, W, H);
  const glow = g.createRadialGradient(W, H, 0, W, H, 900);
  glow.addColorStop(0, "rgba(229,9,20,.2)"); glow.addColorStop(1, "rgba(229,9,20,0)");
  g.fillStyle = glow; g.fillRect(0, 0, W, H);
  if (title) {
    const [a, b] = title, px = Math.min(62, p.fit(`${a}  ${b}`, pgHead, 62, W - 2 * X - 60));
    const wa = a ? p.text(a, X, 128, pgHead(px)) + 26 : 0, wb = p.width(b, pgHead(px));
    g.fillStyle = "#e50914"; g.fillRect(X + wa, 128 - px * 1.02, wb + 44, px * 1.3);
    p.text(b, X + wa + 22, 128, pgHead(px));
  }
  pdfFoot(p, r, H);
}
function pdfFoot(p, r, H) {
  const { g } = p, { w: W, x: X } = PG;
  g.fillStyle = "rgba(255,255,255,.14)"; g.fillRect(X, H - 84, W - 2 * X, 1.5);
  p.run([["SƠN TÙNG M-TP's ", pgHead(20), "#fff"], ["DATA TRACKING", pgHead(20), PG.red]], X, H - 44);
  p.text(`Tuần ${wkName(r)}`, W - X, H - 44, pgBody(20), PG.dim, "right");
}
// The first page, or the 4:5 picture: its text on a transparent layer, and the shape paintPicture needs to put the photo
// under it, so both work like the pictures of "Tạo ảnh".
function pdfCover(p, r, logo, post) {
  const { g } = p, { w: W, x: X } = PG, sp = r.spotify, all = r.milestones, done = all.length > 4 ? all.slice(0, 3) : all;
  const rows = Math.min(4, all.length), big = post ? 286 : 296, small = post ? 200 : 208, gap = post ? 20 : 24;
  const tall = big + gap + small + (rows ? gap + 72 + rows * 42 : 0);
  // Few milestones: a taller photo, the rest moves down.
  const down = post ? PG.post - 112 - tall - 850 : Math.min(150, Math.round((790 - tall) * .8));
  const y1 = 850 + down, y2 = y1 + big + gap, y3 = y2 + small + gap;
  if (logo) {
    g.save(); g.globalAlpha = .75;
    g.shadowColor = "rgba(0,0,0,.6)"; g.shadowBlur = 22; // stands out on a light photo too
    g.drawImage(logo, W - X - 180, 62, 180, 180 * logo.naturalHeight / logo.naturalWidth);
    g.restore();
  }
  g.save();
  g.shadowColor = "rgba(0,0,0,.95)"; g.shadowBlur = 24;
  for (let i = 0; i < 2; i++) p.text("BẢN TIN SỐ LIỆU", W / 2, 606 + down, pgSub(38), "#ff4152", "center");
  g.restore();
  const name = r.name.toUpperCase(), week = wkName(r);
  p.text(name, W / 2, 690 + down, pgHead(p.fit(name, pgHead, 82, W - 2 * X)), "#fff", "center");
  const bw = p.width(week, pgHead(46)) + 60;
  g.fillStyle = "#e50914"; g.fillRect(W / 2 - bw / 2, 722 + down, bw, 74);
  p.text(week, W / 2, 776 + down, pgHead(46), "#fff", "center");

  const cw = (W - 2 * X - 24) / 2, tile = (label, v, x, y, h, wide) => {
    p.box(x, y, cw, h);
    p.text(label, x + 30, y + 46, pgBody(23, 600), PG.soft);
    const t = pdfGain(v), px = p.fit(t, (n) => pgBody(n, 900), wide ? 74 : 54, cw - 60);
    p.text(t, x + 30, y + (wide ? 126 : 108), pgBody(px, 900), v ? pdfColor(v.gain) : PG.soft);
    if (!v) return;
    if (isNum(v.value)) p.run([["Hiện có ", pgBody(22), PG.soft], [`${v.est_value ? "≈ " : ""}${fmt(v.value)}`, pgBody(22, 700), "#fff"]], x + 30, y + (wide ? 170 : 148));
    if (!wide || !isNum(v.prev)) {
      if (isNum(v.prev)) p.run([["Tuần trước ", pgBody(22), PG.soft], [signed(v.prev), pgBody(22, 700), "#fff"]], x + 30, y + 180);
      return;
    }
    const top = Math.max(v.gain, v.prev, 1);
    [["Tuần này", v.gain, "#e50914"], ["Tuần trước", v.prev, "#77777f"]].forEach(([l, n, c], i) => {
      const yy = y + 222 + i * 42;
      p.text(l, x + 30, yy, pgBody(20), PG.soft);
      p.bar(x + 146, yy - 15, cw - 330, 16, n / top, c);
      p.text(signed(n), x + cw - 30, yy, pgBody(20, 700), "#fff", "right");
    });
  };
  tile(wkStreams(r), sp.total, X, y1, big, true);
  tile("Lượt xem YouTube", r.youtube, X + cw + 24, y1, big, true);
  tile("Monthly listeners Spotify", sp.ml, X, y2, small, false);
  tile("Followers Spotify", sp.followers, X + cw + 24, y2, small, false);
  if (rows) {
    p.box(X, y3, W - 2 * X, 72 + rows * 42, { fill: "#21070b", line: "rgba(229,9,20,.6)" });
    p.text("Mốc đạt trong tuần", X + 30, y3 + 44, pgSub(27));
    done.forEach((m, i) => {
      p.text(p.cut(m.title.replace(/^\S+ /, ""), pgBody(24, 700), W - 2 * X - 170), X + 30, y3 + 88 + i * 42, pgBody(24, 700));
      p.text(vnDay(m.ts), W - X - 30, y3 + 88 + i * 42, pgBody(22), PG.soft, "right");
    });
    if (all.length > done.length) p.text(`và ${all.length - done.length} mốc khác`, X + 30, y3 + 88 + 3 * 42, pgBody(22), PG.soft);
  }
  return down;
}
const WK_Z = 1.3, WK_PHOTO = {}; // sharp enough, and light enough to drag on a phone; the photo chosen for each week
async function wkCover(r, post) {
  await pdfFonts(r);
  const H = post ? PG.post : PG.h, z = (n) => n * WK_Z, cv = Object.assign(document.createElement("canvas"), { width: z(PG.w), height: z(H) });
  const p = pdfPen(cv), logo = post && await pdfImage("assets/logo-be-may.png");
  if (post && !logo) throw new Error("logo");
  p.g.setTransform(WK_Z, 0, 0, WK_Z, 0, 0);
  pdfFoot(p, r, H);
  const down = pdfCover(p, r, logo, post);
  return { cv, top: z(566 + down), size: { key: post ? "wk-post" : "wk-page", w: cv.width, h: cv.height, mid: z(620), room: z(1100), faceX: z(620), faceY: z(270 + down / 2), facePx: z(185), sky: z(50), k: 1.1 * WK_Z, chin: true, corner: z(900) } };
}
// Five rows with a picture, a name, this week's gain and a bar next to last week's.
function pdfTop(p, rows, imgs, y, wide) {
  const { g } = p, { w: W, x: X } = PG, top = Math.max(1, ...rows.flatMap((s) => [s.gain, s.prev || 0])), pw = wide ? 142 : 80, rh = 98;
  rows.forEach((s, i) => {
    const yy = y + i * rh, x = X + 62 + pw + 24, right = W - X;
    p.text(String(i + 1), X + 22, yy + 53, pgHead(32), i < 3 ? PG.red : PG.soft, "center");
    p.pic(imgs.get(s), X + 56, yy, pw, 80, 10, [...s.name][0]);
    p.text(p.cut(s.name + (s.kind ? ` (${s.kind})` : ""), pgBody(26, 700), right - x - 240), x, yy + 29, pgBody(26, 700));
    p.text(pdfGain(s), right, yy + 29, pgBody(27, 800), pdfColor(s.gain), "right");
    p.bar(x, yy + 44, right - x - 236, 13, s.gain / top);
    if (isNum(s.prev)) {
      p.bar(x, yy + 63, right - x - 236, 8, s.prev / top, "#77777f");
      p.text(`tuần trước ${signed(s.prev)}`, right, yy + 65, pgBody(19), PG.dim, "right");
    }
  });
  if (!rows.length) p.text("Chưa có số của tuần này.", X, y + 40, pgBody(24), PG.soft);
  return y + Math.max(1, rows.length) * rh;
}
function pdfSpotify(p, r, imgs) {
  const { g } = p, { w: W, x: X } = PG;
  let y = 216;
  if (r.days) {
    p.section("Stream mỗi ngày", y, "mọi bài cộng lại, toàn cầu");
    const top = Math.max(...r.days), best = r.days.indexOf(top), cw = (W - 2 * X) / 7, base = y + 262;
    r.days.forEach((n, i) => {
      const h = Math.max(4, (n / top) * 178), x = X + i * cw + 14, w = cw - 28;
      g.fillStyle = i === best ? "#e50914" : "#5a1016";
      g.beginPath(); g.roundRect(x, base - h, w, h, [10, 10, 0, 0]); g.fill();
      p.text(fmt(n), x + w / 2, base - h - 13, pgBody(21, 700), i === best ? "#fff" : PG.soft, "center");
      p.text(`${i === 6 ? "CN" : `T${i + 2}`} ${vnDay(r.t0 + i * 86400)}`, x + w / 2, base + 32, pgBody(20), PG.soft, "center");
    });
    g.fillStyle = "rgba(255,255,255,.2)"; g.fillRect(X, base, W - 2 * X, 1.5);
    y = base + 100;
  }
  p.section("Bài hát tăng nhiều stream nhất", y, "xám: tuần trước");
  y = pdfTop(p, r.songs, imgs, y + 32, false) + 50;
  const c = r.chart;
  p.section("Hạng Spotify Việt Nam", y, c && c.base ? `${wkDay(c.date)} so với ${wkDay(c.base)}` : c ? wkDay(c.date) : "");
  y += 28;
  if (!c || !(c.rows.length + c.left.length)) return p.text(c ? "Tuần này không có bài nào trong Top 200." : "Chưa có bảng xếp hạng của tuần này.", X, y + 34, pgBody(24), PG.soft);
  // Those that rose first, then the others by rank.
  const step = (s) => (c.base ? (s.was || 201) - s.pos : 0), all = [...c.rows].sort((a, b) => Math.max(0, step(b)) - Math.max(0, step(a)) || a.pos - b.pos).concat(c.left);
  const room = Math.floor((PG.h - 100 - y) / 108) * 2, cw = (W - 2 * X - 20) / 2, more = all.length > room ? all.length - room + 1 : 0;
  all.slice(0, more ? room - 1 : room).forEach((s, i) => {
    const x = X + (i % 2) * (cw + 20), yy = y + Math.floor(i / 2) * 108, n = step(s), out = !s.pos;
    p.box(x, yy, cw, 94, { fill: n > 0 ? "#0c1c13" : "#111114", line: n > 0 ? "rgba(43,213,118,.4)" : undefined });
    p.pic(imgs.get(s), x + 12, yy + 12, 70, 70, 8, [...s.name][0]);
    const mark = out ? "Rời bảng" : !c.base ? "" : !s.was ? "Mới vào" : n > 0 ? `▲ ${n}` : n < 0 ? `▼ ${-n}` : "giữ hạng", mc = out || n < 0 ? PG.red : n > 0 ? PG.green : PG.soft;
    p.text(p.cut(s.name, pgBody(22, 700), cw - 116), x + 98, yy + 38, pgBody(22, 700));
    p.run([[c.base ? `${s.was ? `#${s.was}` : "ngoài Top 200"} → ` : "", pgBody(21), PG.soft], [out ? "ngoài Top 200" : `#${s.pos}`, pgBody(out ? 21 : 26, 800), "#fff"]], x + 98, yy + 72);
    p.text(mark, x + cw - 18, yy + 72, pgBody(22, 800), mc, "right");
  });
  if (more) p.text(`và ${more} bài khác, xem trên web`, X + cw + 40, y + (room / 2 - 1) * 108 + 56, pgBody(21), PG.soft);
}
function pdfYoutube(p, r, imgs) {
  const { w: W, x: X } = PG;
  let y = 216;
  p.section("MV tăng nhiều lượt xem nhất", y, "xám: tuần trước");
  y = pdfTop(p, r.mvs, imgs, y + 32, true) + 62;
  p.section("Follower mạng xã hội", y, "tăng, giảm trong tuần");
  y += 32;
  const all = [...r.followers, ...(isNum(r.subs) ? [{ key: "youtube", name: "YouTube", value: r.subs, est_value: true, none: true }] : [])], cw = (W - 2 * X - 20) / 2, h = 214;
  all.forEach((f, i) => {
    const x = X + (i % 2) * (cw + 20), yy = y + Math.floor(i / 2) * (h + 20), color = (SO[f.key] || {}).color || "#fff";
    p.box(x, yy, cw, h);
    if (SO_ICON[f.key]) p.icon(SO_ICON[f.key], x + 28, yy + 27, 36, color);
    else { p.g.fillStyle = color; p.g.beginPath(); p.g.roundRect(x + 27, yy + 31, 40, 28, 8); p.g.fill(); p.g.fillStyle = "#fff"; p.g.beginPath(); p.g.moveTo(x + 42, yy + 38); p.g.lineTo(x + 54, yy + 45); p.g.lineTo(x + 42, yy + 52); p.g.fill(); }
    p.text(f.name, x + 80, yy + 54, pgBody(25, 700));
    p.text(f.none ? "Không tính được" : pdfGain(f), x + 28, yy + 121, pgBody(f.none ? 32 : 48, f.none ? 700 : 900), f.none ? PG.soft : pdfColor(f.gain));
    p.run([["Hiện có ", pgBody(21), PG.soft], [isNum(f.value) ? `${f.est_value ? "≈ " : ""}${fmt(f.value)}` : NA, pgBody(21, 700), "#fff"]], x + 28, yy + 159);
    p.text(f.none ? "YouTube chỉ công bố số làm tròn" : f.est ? "Ước tính, vì thiếu số một thời gian" : f.from || f.to ? "Chưa đủ số cả tuần" : isNum(f.prev) ? `Tuần trước ${signed(f.prev)}` : "", x + 28, yy + 189, pgBody(19), f.est || f.from || f.to ? "#ffb020" : PG.dim);
  });
}
function pdfTiktok(p, r, imgs) {
  const { g } = p, { w: W, h: H, x: X } = PG, tt = r.tiktok, url = (v) => `${TT_ROOT}/@${v.handle}/video/${v.id}`;
  let y = 216;
  p.section("Clip nổi bật về Sơn Tùng", y, tt.clips.length ? "bấm vào clip để mở TikTok" : "");
  y += 32;
  const cw = (W - 2 * X - 40) / 3, ph = tt.own.length ? 346 : 410, ch = ph + 112;
  tt.clips.slice(0, 6).forEach((v, i) => {
    const x = X + (i % 3) * (cw + 20), yy = y + Math.floor(i / 3) * (ch + 18);
    p.box(x, yy, cw, ch);
    p.pic(imgs.get(v), x + 10, yy + 10, cw - 20, ph, 12, "▶", .4);
    p.run([[wkViews(v), pgBody(27, 900), "#fff"], ["  lượt xem", pgBody(19), PG.soft]], x + 18, yy + ph + 50);
    p.text(p.cut(`@${v.handle}`, pgBody(21, 600), cw - 36), x + 18, yy + ph + 84, pgBody(21, 600), PG.soft);
    p.links.push([x, yy, cw, ch, url(v)]);
  });
  if (!tt.clips.length) p.text("Chưa có clip nào được lưu trong tuần này.", X, y + 34, pgBody(24), PG.soft);
  y += (tt.clips.length ? Math.ceil(Math.min(6, tt.clips.length) / 3) * (ch + 18) : 60) + 44;
  if (tt.own.length) {
    p.section("Video của Sơn Tùng", y);
    y += 26;
    tt.own.forEach((v, i) => {
      const x = X + i * (cw + 20);
      p.box(x, y, cw, 112);
      p.pic(imgs.get(v), x + 10, y + 10, 70, 92, 8, "▶", .4);
      p.text(`${v.rounded ? "≈ " : ""}${signed(v.gain)}`, x + 96, y + 45, pgBody(25, 900), pdfColor(v.gain));
      p.text(v.new ? "lượt xem, video mới" : "lượt xem trong tuần", x + 96, y + 73, pgBody(18), PG.soft);
      if (!v.new) p.text(`đăng ${vnDate(v.at)}`, x + 96, y + 97, pgBody(17), PG.dim);
      p.links.push([x, y, cw, 112, url(v)]);
    });
    y += 112 + 40;
  }
  const notes = [`Số liệu tính từ 0:00 thứ Hai ${wkDay(r.from)} đến hết Chủ nhật ${wkDay(r.to)}. Dấu ≈ là số ước tính hoặc đã làm tròn.`, ...r.notes, "Nguồn: Spotify, YouTube, kworb.net, Facebook, Instagram, TikTok, Threads, X."];
  // As large as the space left allows.
  for (let px = 20; px >= 11; px -= .5) {
    const lines = notes.map((n) => p.wrap(n, pgBody(px), W - 2 * X - 24)), h = lines.flat().length * px * 1.5 + notes.length * px * .3;
    if (y + h > H - 108 && px > 11) continue;
    lines.forEach((l) => { g.fillStyle = "#e50914"; g.fillRect(X, y - px * .45, 7, 7); l.forEach((t) => { p.text(t, X + 24, y, pgBody(px), PG.soft); y += px * 1.5; }); y += px * .3; });
    break;
  }
}
// Pictures (JPEG bytes) → one PDF, a picture per page, with links over it: [{jpeg, w, h, links: [[x, y, w, h, url]]}].
function pdfFile(pages, title) {
  const te = new TextEncoder(), parts = [], at = [], PW = 595.28, PH = 841.89, k = PW / PG.w;
  let size = 0, n = 2;
  const put = (d) => { const b = typeof d === "string" ? te.encode(d) : d; parts.push(b); size += b.length; };
  const obj = (id, dict, data) => { at[id] = size; put(`${id} 0 obj\n${dict}`); if (data) { put("\nstream\n"); put(data); put("\nendstream"); } put("\nendobj\n"); };
  const hex = (s) => `<FEFF${[...Array(s.length)].map((_, i) => s.charCodeAt(i).toString(16).padStart(4, "0")).join("")}>`;
  put("%PDF-1.4\n"); put(new Uint8Array([37, 226, 227, 207, 211, 10]));
  const kids = [];
  pages.forEach((p) => {
    const page = ++n, pic = ++n, draw = ++n, body = te.encode(`q ${PW} 0 0 ${PH} 0 0 cm /I Do Q`);
    const links = p.links.map(([x, y, w, h, url]) => `<</Type/Annot/Subtype/Link/Border[0 0 0]/Rect[${[x * k, PH - (y + h) * k, (x + w) * k, PH - y * k].map((v) => v.toFixed(2)).join(" ")}]/A<</S/URI/URI(${encodeURI(url).replace(/[()\\]/g, "\\$&")})>>>>`);
    kids.push(`${page} 0 R`);
    obj(page, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${PW} ${PH}]/Resources<</XObject<</I ${pic} 0 R>>>>/Contents ${draw} 0 R/Annots[${links.join("")}]>>`);
    obj(pic, `<</Type/XObject/Subtype/Image/Width ${p.w}/Height ${p.h}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${p.jpeg.length}>>`, p.jpeg);
    obj(draw, `<</Length ${body.length}>>`, body);
  });
  obj(1, "<</Type/Catalog/Pages 2 0 R/ViewerPreferences<</DisplayDocTitle true>>>>");
  obj(2, `<</Type/Pages/Kids[${kids.join(" ")}]/Count ${pages.length}>>`);
  obj(++n, `<</Title${hex(title)}>>`);
  const xref = size;
  put(`xref\n0 ${n + 1}\n0000000000 65535 f \n${Array.from({ length: n }, (_, i) => `${String(at[i + 1]).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<</Size ${n + 1}/Root 1 0 R/Info ${n} 0 R>>\nstartxref\n${xref}\n%%EOF`);
  return new Blob(parts, { type: "application/pdf" });
}
async function pdfFonts(r) {
  const every = `${r.text} ${r.name} ${r.name.toUpperCase()} BẢN TIN SỐ LIỆU NHẠC TRÊN SPOTIFY YOUTUBE & MẠNG XÃ HỘI TIKTOK Mốc đạt Stream mỗi ngày Bài hát tăng nhiều Hạng Follower Clip nổi bật Video của ≈▲▼`;
  await Promise.all([pgHead(60), pgSub(35), pgBody(20), pgBody(20, 600), pgBody(20, 700), pgBody(20, 800), pgBody(20, 900)].map((f) => document.fonts.load(f, every).catch(() => null)));
}
const pdfJpeg = async (cv, links = []) => {
  const blob = await new Promise((done) => cv.toBlob(done, "image/jpeg", .92));
  if (!blob) throw new Error("toBlob");
  return { blob, jpeg: new Uint8Array(await blob.arrayBuffer()), w: cv.width, h: cv.height, links };
};
// The pages after the first one.
async function pdfPages(r) {
  await pdfFonts(r);
  const c = r.chart || { rows: [], left: [] }, imgs = new Map();
  await Promise.all([...[...r.songs, ...c.rows, ...c.left].map(async (s) => imgs.set(s, await pdfImage(s.pic, s.cover))),
    ...r.mvs.map(async (v) => imgs.set(v, await pdfImage(v.pic, `https://i.ytimg.com/vi/${v.id}/hqdefault.jpg`))),
    ...[...r.tiktok.clips, ...r.tiktok.own].map(async (v) => imgs.set(v, await pdfImage(`data/tt/${encodeURIComponent(v.id)}.jpg`)))]);
  const pages = [[["NHẠC TRÊN", "SPOTIFY"], (p) => pdfSpotify(p, r, imgs)], [["YOUTUBE &", "MẠNG XÃ HỘI"], (p) => pdfYoutube(p, r, imgs)], [["", "TIKTOK"], (p) => pdfTiktok(p, r, imgs)]];
  const cv = document.createElement("canvas"), out = [];
  cv.width = PG.w * PG.z; cv.height = Math.round(PG.h * PG.z);
  for (const [title, draw] of pages) {
    const p = pdfPen(cv);
    p.g.setTransform(PG.z, 0, 0, PG.z, 0, 0);
    pdfBase(p, r, title);
    draw(p);
    out.push(await pdfJpeg(cv, p.links));
  }
  cv.width = cv.height = 0; // phones: give the memory back at once
  return out;
}
let pdfUrls = [];
async function openPdf(r, post = false) {
  const photos = PIC_PHOTOS.filter((p) => !p.only), name = `ban-tin-tuan-${r.from}-${r.to}.${post ? "jpg" : "pdf"}`;
  pdfUrls.forEach((u) => URL.revokeObjectURL(u));
  pdfUrls = [];
  // The same photo and the same framing when the week is opened again, until the page is closed.
  const mine = (WK_PHOTO[r.id] ||= { photo: PDF_PHOTOS[Math.floor(r.t0 / (7 * 86400)) % PDF_PHOTOS.length], views: {} });
  PIC.photo = mine.photo;
  PIC.views = mine.views;
  openModal(`<div class="pic wk-pdf">
    <h2 class="h2">${post ? `Hình <span class="hl">đăng.</span>` : `Bản tin <span class="hl">PDF.</span>`}</h2>
    <div class="pic-grid" data-size="${post ? "post" : "page"}">
      ${PIC_LEFT}
      <div class="pic-side">
        ${picBackgrounds(photos)}
        ${picButtons(post ? "hình" : "PDF")}
        ${post ? "" : `<p class="faint pic-note">Hình nền chỉ có ở trang đầu. Các trang còn lại ở bên&nbsp;dưới.</p>`}
      </div>
    </div>
    ${post ? "" : `<div class="wk-pages" id="pdfPages"><p class="muted">Đang vẽ các trang còn lại…</p></div>`}</div>`);
  const cover = wkCover(r, post);
  let size = null;
  cover.then((c) => (size = c.size), () => {});
  const rest = post ? null : pdfPages(r);
  if (rest) {
    const box = $("#pdfPages");
    rest.then((pages) => {
      if (!box.isConnected) return;
      box.innerHTML = pages.map((p, i) => { const u = URL.createObjectURL(p.blob); pdfUrls.push(u); return `<img src="${u}" alt="Trang ${i + 2}" width="${PG.w}" height="${PG.h}">`; }).join("");
    }).catch((e) => { console.error(e); if (box.isConnected) box.innerHTML = `<p class="muted">Chưa vẽ được các trang này. Bạn đóng cửa sổ rồi thử&nbsp;lại nhé.</p>`; });
  }
  picEditor({
    size: () => size || { key: post ? "wk-post" : "wk-page" }, layer: () => cover,
    drawn: () => { mine.photo = PIC.photo; },
    file: async (cv) => {
      const first = await pdfJpeg(cv);
      const blob = post ? first.blob : pdfFile([first, ...await rest], `Bản tin số liệu ${r.name}, tuần ${wkName(r)}`);
      return new File([blob], name, { type: blob.type });
    },
  });
}

/* ------------------------------------------------ Wrapped (private view) */
// A month or a year (tracker/wrapped.py) as a set of pictures: the page shows them, each opens in "Tạo ảnh".
const wrYear = (r) => r.id.length === 4;
const wrName = (r) => (wrYear(r) ? r.id : `tháng ${Number(r.id.slice(5))}`);
const wrFull = (r) => (wrYear(r) ? `năm ${r.id}` : `tháng ${Number(r.id.slice(5))}/${r.id.slice(0, 4)}`);
const wrDays = (a, b) => `từ ${a.slice(0, 4) === b.slice(0, 4) ? isoDM(a) : isoFull(a)} đến ${isoFull(b)}`;
// The days behind a number. Said in full unless the month or year is over and was counted whole.
const wrTo = (r, site) => (r.final ? r.to : (site === "Spotify" && r.spotify_to) || vnIso(r.until - 1));
const wrSpan = (r, site) => (r.partial || !r.final ? wrDays(r.from, wrTo(r, site)) : `trong ${wrFull(r)}`);
// Lists fill much of an upright picture: his face moves up, clear of the text.
const WR_SIZES = { ...PIC_SIZES, tall: { ...PIC_SIZES.tall, chin: true } };
const wrGoal = (m) => { const d = doneItem({ ...m, id: m.ts, body: "" }); return d && { ...d, id: `${d.name}:${d.site}`, label: d.artist ? `Tổng ${d.unit}` : d.name }; };
// The highest milestone of each song, MV or total.
function wrGoals(r) {
  const best = new Map();
  r.milestones.map(wrGoal).filter(Boolean).forEach((d) => { if (!best.has(d.id) || best.get(d.id).goal < d.goal) best.set(d.id, d); });
  return [...best.values()].sort((a, b) => b.goal - a.goal);
}
// The comments: a few for each picture, only with numbers that are on record. The owner's own words replace them and
// stay in this browser ("" = no comment on that picture).
const wrSaid = () => { try { return JSON.parse(localStorage.getItem("st_wr_jokes")) || {}; } catch { return {}; } };
const wrSay = (key, text) => { try { localStorage.setItem("st_wr_jokes", JSON.stringify({ ...wrSaid(), [key]: text })); } catch (e) { console.error(e); } };
const wrJoke = (it) => { const own = wrSaid()[it.key]; return (own ?? it.jokes[it.first] ?? "").trim(); };
const WR_SONG_JOKES = {
  "Âm Thầm Bên Em": "Tên là Âm Thầm Bên Em mà số thì ồn ào quá trời.", "SUPERCAR": "SUPERCAR chạy kiểu này coi chừng bị phạt nguội.",
  "Lạc Trôi": "Lạc Trôi mà không lạc khỏi hạng 1.", "Chúng Ta Của Hiện Tại": "Của hiện tại, mà chắc của tương lai luôn.",
  "Nơi Này Có Anh": "Nơi này có anh, có luôn hạng 1.", "Đừng Làm Trái Tim Anh Đau": "Không nghe lại là trái tim anh đau đó.",
  "Muộn Rồi Mà Sao Còn": "Muộn rồi mà sao còn bấm nghe lại?", "Hãy Trao Cho Anh": "Hãy trao cho anh thêm một lượt nghe nữa.",
};
function wrJokes(r) {
  const when = wrYear(r) ? "Năm" : "Tháng", { streams: st, views: vw, ml, songs, mvs, releases: rel, posts, chart } = r, dm = isoDM, out = {};
  const add = (id, ...list) => (out[id] = list.filter(Boolean));
  add("tong-ket", `${when} này nghe Tùng bao nhiêu lần? Khỏi khai, số nó khai hết rồi.`, "Anh em mình cứ tà tà thôi, tà tà mà ra từng này số.", "Nghe chưa đủ thì nghe tiếp, có ai cản đâu 🙂");
  const pr = r.premiere && r.premiere.peak;
  if (rel.length > 1) add("san-pham-moi", `${rel.length} lần ra mắt là ${rel.length} lần fan quên ăn quên ngủ.`, "Danh sách phát cũ chính thức thất nghiệp.");
  else add("san-pham-moi", pr && `${fmt(pr)} người ngồi canh công chiếu, cơm tối tính sau.`, "Ra mắt xong là hàng xóm cũng thuộc lời luôn.", "Danh sách phát cũ chính thức thất nghiệp.");
  // Mỹ Đình holds 40.192 people; a stream counts from 30 seconds.
  const crowd = ml && (wrYear(r) && ml.peak && (!r.partial || ml.peak.when) ? ml.peak.n : ml.value); // the number on the picture
  if (ml) add("monthly-listeners", `Mời hết về sân Mỹ Đình thì phải hát khoảng ${fmt(Math.ceil(crowd / 40192))} đêm.`, "Đông vậy mà họp fan chắc phải thuê nguyên thành phố.");
  const years = Math.floor(st.gain * 30 / (365.25 * 86400));
  add("stream", years > 1 && `Mỗi stream chỉ tính 30 giây thôi, nghe liền một mạch cũng hết ${fmt(years)} năm.`, "Nút phát lại chắc mòn mất rồi.");
  if (songs.length) add("top-bai-hat", WR_SONG_JOKES[songs[0].name], "Nghe một bài rồi thôi á? Không ai làm được đâu.", `${songs[0].name} đứng đầu, mấy bài kia bảo: “Cứ tà tà đi.”`);
  const minutes = vw && (r.until - r.t0) / 60;
  if (vw) add("luot-xem", vw.gain / minutes >= 2 && `Mỗi phút có thêm khoảng ${fmt(vw.gain / minutes)} lượt xem, đọc xong câu này là lại tăng rồi đó.`, "Nói là xem một lần thôi, xong sáng luôn.");
  if (mvs.length) add("top-mv", "Mở MV để nghe nhạc thôi, chứ có ngắm ai đâu.", mvs[0].name !== (songs[0] || {}).name && WR_SONG_JOKES[mvs[0].name], "Xem tới mức thuộc luôn cả quảng cáo.");
  if (st.best) add("ngay-dinh", "Mấy hôm đó chắc không ai làm việc.", `Ngày ${dm(st.best.date)}, cả nước hẹn nhau bấm nút phát.`);
  if (chart) add("bxh-spotify", chart.pos === 1 ? "Số 1 rồi, giờ leo đi đâu nữa?" : `Hạng ${chart.pos} ngồi cũng êm, mà ghế số 1 chắc êm hơn.`, "Nhìn lên bảng thấy người quen.");
  add("follower", "Đông thêm chừng này, lì xì Tết là mệt đó.", "Bấm theo dõi xong là quên lối ra luôn.");
  add("moc", "Chưa kịp ăn mừng mốc này, mốc sau đã gõ cửa.", "Mua bánh kem theo mốc chắc hết tiền.");
  const active = ((posts || {}).rows || []).filter((p) => p.n), least = active[active.length - 1], best = (posts || {}).best;
  if (posts) add("bai-dang", !r.partial && best && best.n > 9 && `Riêng ngày ${dm(best.date)} đăng ${best.n} bài, nghỉ tay uống nước chút đi anh.`,
    active.length > 1 && least.n * 2 < active[0].n && `${least.name} có ${least.n} ${least.key === "youtube" ? "video" : "bài"} thôi, fan bên đó đang hơi dỗi.`, "Đăng xong là lặn, fan lại ngồi canh thông báo.");
  return out;
}
// Lines of about the same width, as few as fit; a word never stands alone on the last one. Line breaks typed stay.
function wrWrap(text, width, room) {
  const fill = (words, max) => words.reduce((rows, w) => {
    const last = rows[rows.length - 1], next = last ? `${last} ${w}` : w;
    if (last && width(next) > max) rows.push(w); else rows[rows.length ? rows.length - 1 : 0] = next;
    return rows;
  }, []);
  return text.split("\n").flatMap((part) => {
    const words = part.trim().split(/\s+/), n = fill(words, room).length;
    if (n < 2) return [words.join(" ")];
    let low = room / n * .8, high = room;
    while (high - low > 4) { const m = (low + high) / 2; if (fill(words, m).length > n) low = m; else high = m; }
    return fill(words, high);
  });
}
// The comment is typed on the picture itself: a text box lies exactly over it. Returns what to do with each
// new layer (its place moves with the size and the length of the text).
function wrTyping(it, redraw, size, focus) {
  const view = $("#picView"), box = Object.assign(document.createElement("textarea"), { className: "wr-say", maxLength: 140, spellcheck: false });
  box.setAttribute("aria-label", "Câu bình luận trên hình");
  view.appendChild(box);
  let layer = null;
  const place = () => {
    const j = layer && layer.joke;
    box.hidden = !j;
    if (!j) return;
    // At 16px a phone does not zoom in on a text box: written at that size, then scaled to the picture's.
    const k = view.querySelector("canvas").getBoundingClientRect().width / size().w, s = (j.px * k) / 16;
    Object.assign(box.style, { left: `${j.x * k}px`, top: `${j.y * k}px`, width: `${(j.w * k) / s}px`, height: `${(j.h * k) / s}px`, padding: "0 6px", lineHeight: j.lh / j.px, transform: `scale(${s})` });
  };
  const later = debounce(() => { if (box.isConnected) redraw(); }, 120);
  const say = (text) => { wrSay(it.key, text); wrStale(it.key); };
  box.value = wrJoke(it);
  box.onfocus = () => { it.typing = true; redraw(); };
  box.oninput = () => { say(box.value); later(); };
  box.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); box.blur(); } };
  box.onblur = () => { it.typing = false; if (box.isConnected) redraw(); wrRedraw(); };
  const type = () => { it.typing = true; box.hidden = false; box.focus(); };
  $("#wrEdit").onclick = type;
  $("#wrOther").onclick = () => {
    const now = wrJoke(it), i = it.jokes.indexOf(now);
    box.value = it.jokes[i < 0 ? it.first : (i + 1) % it.jokes.length];
    say(box.value); redraw(); wrRedraw();
  };
  $("#wrNone").onclick = () => { box.value = ""; say(""); redraw(); wrRedraw(); };
  it.typing = false;
  new ResizeObserver(place).observe(view);
  return (l) => {
    layer = l;
    place();
    $("#wrNone").disabled = !wrJoke(it);
    if (focus) { focus = false; type(); }
  };
}
function wrCards(r) {
  const year = wrYear(r), head = `Wrapped ${wrName(r)}`, eyebrow = r.final ? head : `${head} · tạm tính`, cards = [];
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1), dm = isoDM, st = r.streams, vw = r.views, ml = r.ml, rel = r.releases;
  const foot = (...sites) => `Nguồn: ${sites.join(", ")} · ${r.final ? `số chốt ${dm(r.to)}/${r.to.slice(0, 4)}` : `số tính đến ${isoFull(wrTo(r, sites[0]))}`}`;
  const add = (id, name, tx, text) => cards.push({ type: "wrap", key: `wrap:${r.id}:${id}`, id, name, tx: { eyebrow, cols: [], lines: [], ...tx }, text,
    file: `wrapped-${r.id}-${String(cards.length + 1).padStart(2, "0")}-${id}`, tags: `#SonTungMTP #Wrapped${year ? r.id : `Thang${Number(r.id.slice(5))}`}` });
  const row = (s, text, extra = {}) => ({ pic: s.pic, name: (s.name || s.title) + (s.kind ? ` (${s.kind})` : ""), value: text, ...extra });
  const col = (site, value, label) => isNum(value) && { site, value, label };
  const goals = wrGoals(r), whole = !r.partial;
  // A number that does not cover the whole year has its days in the place of "Wrapped 2026".
  const part = (site) => (whole ? {} : { eyebrow: `${dm(r.from)} – ${isoFull(wrTo(r, site))}${r.final ? "" : " · tạm tính"}` });
  const span = (site, what = "") => (whole ? cap(`${what ? `${what} ` : ""}${wrSpan(r, site)}`) : "");

  // What a year only partly counted can say about all of it: where the totals stand, what came out, the best on record.
  add("tong-ket", r.name, { eyebrow: r.final ? "Nhìn lại" : "Nhìn lại · tạm tính", box: head,
    cols: (whole ? [col("Spotify", st.gain, "stream mới"), col("YouTube", vw && vw.gain, "lượt xem mới")] : [col("Spotify", st.value, "tổng stream"), col("YouTube", vw && vw.value, "tổng lượt xem")]).filter(Boolean),
    lines: whole ? [r.songs[0] && `Bài hát TOP 1: ${r.songs[0].name}`, r.mvs[0] && `MV TOP 1: ${r.mvs[0].name}`] : [rel.length ? `${rel.length} sản phẩm mới trong năm` : ""], foot: foot("Spotify", "YouTube") },
  whole ? [`🎧 ${fmt(st.gain)} stream mới trên Spotify`, vw && `▶️ ${fmt(vw.gain)} lượt xem mới trên YouTube`, r.songs[0] && `🏆 Bài hát TOP 1: ${r.songs[0].name}`, r.mvs[0] && `🎬 MV TOP 1: ${r.mvs[0].name}`]
    : [`🎧 ${fmt(st.value)} tổng stream trên Spotify`, vw && `▶️ ${fmt(vw.value)} tổng lượt xem trên YouTube`, rel.length && `🎁 ${rel.length} sản phẩm mới trong năm`]);
  if (rel.length === 1) {
    const x = rel[0], pr = r.premiere && r.premiere.title === x.title ? r.premiere.peak : null;
    add("san-pham-moi", x.title, { box: `Ra mắt ${dm(x.date)}/${x.date.slice(0, 4)}`, cols: [col("YouTube", x.views, "lượt xem"), col("Spotify", x.streams, "stream")].filter(Boolean),
      lines: [pr && ["", fmt(pr), " người cùng xem công chiếu"]], foot: foot("YouTube", "Spotify") },
    [`🆕 “${x.title}” ra mắt ${isoFull(x.date)}`, isNum(x.views) && `▶️ ${fmt(x.views)} lượt xem`, isNum(x.streams) && `🎧 ${fmt(x.streams)} stream`, pr && `👀 ${fmt(pr)} người cùng xem công chiếu`]);
  } else if (rel.length) {
    const num = (x) => (isNum(x.views) ? `${fmt(x.views)} lượt xem` : isNum(x.streams) ? `${fmt(x.streams)} stream` : NA);
    const top = rel.slice(0, 5).sort((a, b) => a.date.localeCompare(b.date));
    add("san-pham-moi", "Sản phẩm mới", { box: `Ra mắt ${wrFull(r)}`, list: top.map((x) => row(x, "", { note: num(x) + (isNum(x.views) && isNum(x.streams) ? ` · ${fmt(x.streams)} stream` : ""), side: dm(x.date) })),
      lines: ["Tính từ ngày ra mắt"], foot: foot("YouTube", "Spotify") }, top.map((x) => `🆕 ${x.title} (${dm(x.date)}): ${num(x)}`));
  }
  if (ml) {
    const p = ml.peak, top = year && p, when = top && (p.when || isoFull(p.date));
    // Without the owner's record, a year only partly counted has no "highest of the year".
    const best = top && (whole || p.when);
    add("monthly-listeners", fmt(best ? p.n : ml.value), { box: "Monthly listeners", lines: best ? [`Cao nhất năm ${r.id}, ${p.when ? when : `ngày ${when}`}`, `${r.final ? "Cuối năm" : "Hiện tại"}: ${fmt(ml.value)}`] : [`${signed(ml.gain)} so với đầu tháng`],
      foot: foot("Spotify", ...(best && p.source ? [p.source] : [])) }, best ? [`🎧 Cao nhất năm: ${fmt(p.n)} monthly listeners (${when})`, `📍 ${r.final ? "Cuối năm" : "Hiện tại"}: ${fmt(ml.value)}`] : [`🎧 ${fmt(ml.value)} monthly listeners (${signed(ml.gain)} so với đầu tháng)`]);
  }
  add("stream", signed(st.gain), { box: "Stream Spotify", ...part("Spotify"), lines: [span("Spotify"), `Trung bình ${fmt(st.gain / Math.max(1, st.days))} mỗi ngày`], foot: foot("Spotify") },
    [`🎧 ${signed(st.gain)} stream Spotify ${wrSpan(r, "Spotify")}`, `📈 Trung bình ${fmt(st.gain / Math.max(1, st.days))} stream mỗi ngày`]);
  if (r.songs.length) add("top-bai-hat", `Top ${r.songs.length} bài hát`, { box: "Nhiều stream nhất", list: r.songs.map((s) => row(s, fmt(s.gain))), ...part("Spotify"), lines: [span("Spotify", "stream") || "Stream tăng thêm"], foot: foot("Spotify") },
    r.songs.map((s, i) => `${i + 1}. ${s.name}: ${fmt(s.gain)} stream`));
  if (vw) add("luot-xem", signed(vw.gain), { box: "Lượt xem YouTube", ...part("YouTube"), lines: [span("YouTube"), "Không tính Shorts"], foot: foot("YouTube") }, [`▶️ ${signed(vw.gain)} lượt xem YouTube ${wrSpan(r, "YouTube")} (không tính Shorts)`]);
  if (r.mvs.length) add("top-mv", `Top ${r.mvs.length} MV`, { box: "Nhiều lượt xem nhất", list: r.mvs.map((s) => row(s, fmt(s.gain), { wide: true })), ...part("YouTube"), lines: [span("YouTube", "lượt xem") || "Lượt xem tăng thêm"], foot: foot("YouTube") },
    r.mvs.map((s, i) => `${i + 1}. ${s.name}: ${fmt(s.gain)} lượt xem`));
  if (whole) { // "nhiều nhất", "cao nhất" need every day of the period
    const bs = st.best, bv = vw && vw.best;
    if (bs && bv) add("ngay-dinh", "Ngày đỉnh", { box: "Nhiều nhất một ngày", cols: [col("Spotify", bs.n, `stream ngày ${dm(bs.date)}`), col("YouTube", bv.n, `lượt xem ngày ${dm(bv.date)}`)], lines: [cap(wrSpan(r, "Spotify"))], foot: foot("Spotify", "YouTube") },
      [`🔥 ${dm(bs.date)}: ${fmt(bs.n)} stream Spotify trong một ngày`, `🔥 ${dm(bv.date)}: ${fmt(bv.n)} lượt xem YouTube trong một ngày`]);
    if (r.chart) add("bxh-spotify", `Hạng ${r.chart.pos}`, { box: "BXH Spotify Việt Nam", lines: [`${r.chart.name}, ngày ${dm(r.chart.date)}`, `${r.chart.songs} bài hát vào Top 200`], foot: foot("Spotify", "kworb.net") },
      [`📊 Cao nhất #${r.chart.pos} BXH Spotify Việt Nam: ${r.chart.name} (${dm(r.chart.date)})`, `🎶 ${r.chart.songs} bài hát vào Top 200`]);
    const up = r.followers.filter((f) => f.gain > 0).sort((a, b) => b.gain - a.gain).slice(0, 3);
    if (up.length > 1) add("follower", "Follower mới", { box: "Tăng nhiều nhất", list: up.map((f) => ({ icon: f.key, name: f.name, value: signed(f.gain) })), lines: [cap(wrSpan(r))], foot: foot(...up.map((f) => f.name)) }, up.map((f) => `👥 ${f.name}: ${signed(f.gain)} follower`));
    if (goals.length > 1) add("moc", `${r.milestones.length} mốc mới`, { box: `Đạt được trong ${year ? "năm" : "tháng"}`, list: goals.slice(0, 5).map((d) => ({ icon: d.site.toLowerCase(), name: d.label, value: goalText(d.goal) })), lines: [cap(wrSpan(r))], foot: foot("Spotify", "YouTube") },
      goals.slice(0, 5).map((d) => `🎉 ${d.label}: ${goalText(d.goal)} ${d.unit}`));
  }
  const made = ((r.posts || {}).rows || []).filter((p) => p.n);
  if (made.length) {
    const best = whole && r.posts.best;
    add("bai-dang", `${fmt(r.posts.total)} bài đăng`, { box: `Trên ${made.length} nền tảng`, ...part("YouTube"), pairs: made.map((p) => ({ icon: p.key, name: p.name, value: fmt(p.n) })),
      lines: [span("YouTube"), best && `Nhiều nhất: ${best.n} bài trong ngày ${dm(best.date)}`], foot: foot("các trang chính thức") },
    [`✍️ ${fmt(r.posts.total)} bài đăng ${wrSpan(r, "YouTube")}`, ...made.map((p) => `• ${p.name}: ${fmt(p.n)}`)]);
  }
  const jokes = wrJokes(r), turn = year ? 0 : Number(r.id.slice(5));
  // The months take turns; a year says something else than its December, which is about the same songs.
  cards.forEach((c) => { c.jokes = jokes[c.id] || []; c.first = (year && ["tong-ket", "top-bai-hat", "top-mv"].includes(c.id) ? 1 : turn) % Math.max(1, c.jokes.length); });
  // Another photo on each picture, and another first one for each edition. A list leaves no room for a close-up.
  const pool = PIC_PHOTOS.filter((p) => !p.only && p.id !== "cover-supercar.jpg"), far = pool.filter((p) => p.cut || p.dark || p.id === "photo-rain.jpg");
  let next = year ? 0 : Number(r.id.slice(5)) * 5;
  const used = new Set(), photo = (c) => {
    if (/supercar/i.test(c.name)) return "cover-supercar.jpg";
    const from = c.tx.list ? far : pool, i = next++, turn = from.map((_, n) => from[(i + n) % from.length]);
    const p = turn.find((x) => !used.has(x.id)) || turn[0];
    used.add(p.id);
    return p.id;
  };
  cards.forEach((c) => { c.photo = photo(c); c.caption = `🎁 Wrapped ${wrFull(r)} của ${r.name}${r.final ? "" : " (tạm tính)"}\n\n${c.text.filter(Boolean).join("\n")}\n\n${c.tx.foot}.\n\n${c.tags}`; });
  return cards;
}
const WR = { key: "", cards: [], seq: 0 }; // the pictures of the edition on show: {item, url, blob}
async function wrPictures(r) {
  const key = `${r.id}:${r.made_at}:${r.final}`, seq = ++WR.seq;
  if (WR.key !== key) {
    WR.cards.forEach((c) => c.url && URL.revokeObjectURL(c.url));
    WR.key = key;
    WR.cards = wrCards(r).map((item) => ({ item }));
  }
  const size = WR_SIZES.tall, all = $("#wrAll");
  for (const c of WR.cards) {
    if (!c.url) {
      const photo = PIC_PHOTOS.find((p) => p.id === c.item.photo), cv = Object.assign(document.createElement("canvas"), { width: size.w, height: size.h });
      const [img, layer] = await Promise.all([picImage(photo.id), picTextLayer(c.item, "tall")]);
      paintPicture(cv, layer, photo, img, size, { x: 0, y: 0, z: 1 });
      const blob = await new Promise((done) => cv.toBlob(done, "image/jpeg", .92));
      if (seq !== WR.seq) return; // its comment may have changed meanwhile: the newer round draws it
      if (!c.url) { c.blob = blob; c.url = URL.createObjectURL(blob); c.joke = layer.joke; }
    }
    if (seq !== WR.seq) return;
    const box = $(`[data-share="${CSS.escape(c.item.key)}"]`);
    if (box) box.innerHTML = `<img src="${c.url}" width="1080" height="1920" alt="${esc(c.item.text.filter(Boolean).join(". "))}">`;
  }
  if (all) all.disabled = false;
}
// After a comment changed: its picture on the page is drawn again.
function wrStale(key) {
  const c = WR.cards.find((x) => x.item.key === key);
  if (c && c.url) { URL.revokeObjectURL(c.url); c.url = c.blob = null; }
  if ($("#wrAll")) $("#wrAll").disabled = true;
}
async function wrRedraw() {
  if (!$("#wrAll") || WR.cards.every((c) => c.url)) return;
  wrPictures(wrPicked((await api("/api/wrapped")).reports)).catch((e) => console.error(e));
}
// Whether a click on a picture of the page landed on its comment.
function wrOnJoke(el, e) {
  const c = WR.cards.find((x) => x.item.key === el.dataset.share), j = c && c.joke, b = el.getBoundingClientRect();
  if (!j || !e.clientY) return false;
  const y = ((e.clientY - b.top) / b.height) * WR_SIZES.tall.h, x = ((e.clientX - b.left) / b.width) * WR_SIZES.tall.w;
  return y > j.y - 20 && y < j.y + j.h + 20 && x > j.x - 20 && x < j.x + j.w + 20;
}
async function wrSaveAll() {
  const files = WR.cards.filter((c) => c.blob).map((c) => new File([c.blob], `${c.item.file}-doc.jpg`, { type: "image/jpeg" }));
  // A phone puts them all in its photo library through the share sheet; a computer downloads them one by one.
  if (matchMedia("(pointer: coarse)").matches && navigator.canShare && navigator.canShare({ files })) return navigator.share({ files }).catch(() => {});
  for (const [i, f] of files.entries()) {
    const a = Object.assign(document.createElement("a"), { href: WR.cards[i].url, download: f.name });
    document.body.appendChild(a);
    a.click();
    a.remove();
    await new Promise((done) => setTimeout(done, 250));
  }
}
const wrPicked = (reports) => reports.find((x) => x.id === S.wrapped) || reports[0];
async function pageWrapped() {
  const { reports } = await api("/api/wrapped");
  if (!reports.length) return `<section class="page wr">${pageHead("Wrapped", "của Tùng.", "Tổng kết số liệu mỗi tháng và mỗi&nbsp;năm.", "photo-stadium.jpg", "Sơn Tùng M-TP", "r")}<div class="card"><div class="empty">Wrapped đầu tiên sẽ có trong tuần cuối của tháng&nbsp;này.</div></div></section>`;
  const r = wrPicked(reports), year = wrYear(r), next = vnDate(r.t1), cards = wrCards(r);
  cards.forEach((c) => SHARES.set(c.key, c));
  const goals = r.milestones.map(wrGoal).filter(Boolean);
  const kpi = (label, g, d) => `<div class="card kpi"><small>${label}</small>${g ? `<div class="v num">${wkGain(g)}</div><div class="d">${r.final ? "Cuối kỳ" : "Hiện có"} <b class="num">${fmt(g.value)}</b></div>` : `<div class="v">${NA}</div>`}${d ? `<div class="d">${d}</div>` : ""}</div>`;
  const late = (f) => (f.from && f.from - r.t0 > 3 * 3600 ? ` <small class="faint nb">từ ${vnDay(f.from)}</small>` : "");
  return `<section class="page wr">
    ${pageHead("Wrapped", `${wrName(r)}.`, r.partial ? `Số chi tiết tính ${wrDays(r.from, r.to)},<br>vì web bắt đầu đếm từ&nbsp;ngày&nbsp;${isoDM(r.from)}.` : `${year ? "Cả năm" : "Cả tháng"} của Sơn&nbsp;Tùng&nbsp;M-TP,<br>${wrDays(r.from, r.to)}.`, "photo-stadium.jpg", "Sơn Tùng M-TP", "r")}
    <div class="row toolbar wr-tools">
      ${reports.length > 4 ? `<select class="input" id="wrPick" aria-label="Chọn tháng hoặc năm">${reports.map((x) => `<option value="${x.id}" ${x === r ? "selected" : ""}>Wrapped ${wrFull(x)}</option>`).join("")}</select>`
      : reports.length > 1 ? `<div class="seg" id="wrPick">${reports.map((x) => `<button type="button" data-v="${x.id}" class="${x === r ? "on" : ""}">${wrFull(x).replace(/^./, (c) => c.toUpperCase())}</button>`).join("")}</div>` : ""}
      <button type="button" class="btn" id="wrAll" disabled>Lưu cả ${cards.length} hình</button>
    </div>
    ${r.final ? "" : `<div class="card wr-wait"><b>Số tạm tính.</b> ${r.waiting ? "Đang chờ Spotify cập nhật số của ngày&nbsp;cuối." : `Tự chốt vào khoảng 13:00 ngày&nbsp;${next}.`}</div>`}
    <div class="wr-cards" style="--per:${cards.length > 6 ? Math.ceil(cards.length / 2) : cards.length}">${cards.map((c) => `<button type="button" class="wr-card" data-share="${esc(c.key)}" aria-haspopup="dialog" aria-label="Mở hình ${esc(c.name)}"><span class="faint">Đang vẽ…</span></button>`).join("")}</div>
    <p class="faint wr-hint">Bấm vào câu bình luận trên hình để sửa chữ. Bấm chỗ khác để đổi ảnh nền, đổi khổ và lưu&nbsp;về.</p>
    <div class="section"><h2 class="h3">Số chi tiết</h2>
      <div class="grid g3">${kpi("Stream Spotify", r.streams)}${kpi("Lượt xem YouTube", r.views)}${kpi("Monthly listeners", r.ml)}</div></div>
    <div class="section"><h2 class="h3">Follower</h2><div class="table-wrap"><table class="wk-table"><thead><tr><th>Nền tảng</th><th class="r">${r.final ? "Cuối kỳ" : "Hiện có"}</th><th class="r">Thay đổi</th></tr></thead>
      <tbody>${r.followers.map((f) => `<tr><td><b>${esc(f.name)}</b>${late(f)}</td><td class="r num">${f.est_value ? "≈ " : ""}${fmt(f.value)}</td><td class="r num">${wkGain(f)}</td></tr>`).join("")}</tbody></table></div></div>
    ${r.posts ? `<div class="section"><h2 class="h3">Bài đăng</h2><div class="table-wrap"><table class="wk-table"><thead><tr><th>Nền tảng</th>${r.partial ? `<th class="r">Từ ${isoDM(r.from)}</th><th class="r">Cả năm</th>` : `<th class="r">Số bài</th>`}</tr></thead>
      <tbody>${r.posts.rows.map((p) => `<tr><td><b>${esc(p.name)}</b>${p.read_to ? ` <small class="faint nb">đọc được đến ${vnDay(p.read_to)}</small>` : ""}</td><td class="r num">${fmt(p.n)}</td>${r.partial ? `<td class="r num">${isNum(p.all) ? fmt(p.all) : `<span class="faint">${NA}</span>`}</td>` : ""}</tr>`).join("")}</tbody></table></div></div>` : ""}
    ${goals.length ? `<div class="section"><h2 class="h3">Mốc đã đạt</h2><div class="card wr-goals"><ul>${goals.map((d) => `<li><span class="faint num">${vnDay(d.at)}</span><b>${esc(d.label)}</b><span class="num">${goalText(d.goal)} ${d.unit}</span></li>`).join("")}</ul></div></div>` : ""}
    ${methodNote("Ghi chú:", [
      ...(r.partial ? [`Trước ngày ${isoFull(r.from)}, web chưa lưu số mỗi ngày. Vì vậy hình của năm ${r.id} không ghi “nhiều nhất năm” cho stream, lượt xem hay thứ&nbsp;hạng.`, "Riêng số của các sản phẩm mới là đủ từ ngày ra mắt, vì bài mới bắt đầu từ số&nbsp;0."] : []),
      ...(year && r.ml && r.ml.peak && r.ml.peak.when ? [`Monthly listeners cao nhất năm lấy từ ${esc(r.ml.peak.source || "nguồn ngoài")} (${esc(r.ml.peak.when)}).`] : []),
      ...(r.late_start ? ["Spotify không cập nhật số vào ngày đầu kỳ, nên phần stream có thể dư một&nbsp;ngày."] : []),
      ...(r.missing_end ? ["Spotify không cập nhật số của ngày cuối kỳ, nên phần stream có thể thiếu một&nbsp;ngày."] : []),
      ...(r.posts ? ["Số bài đăng cộng từng nền tảng, nên một nội dung đăng ở 5 nơi là 5&nbsp;bài. X không tính bài trả lời và đăng lại, Instagram tính cả bài đăng chung, YouTube tính cả&nbsp;Shorts."] : []),
      ...(r.posts && r.partial ? [`Số bài cả năm chỉ có ở TikTok và YouTube, tính theo video còn trên kênh. Bốn nền tảng kia chỉ đếm được từ&nbsp;${isoDM(r.from)}.`] : []),
      "Spotify tới hôm sau mới có số của hôm trước, nên số tạm tính của Spotify thường chậm hơn YouTube một&nbsp;ngày.",
      `Wrapped tháng và năm tự hiện trong tuần cuối, tự chốt vào ngày đầu của tháng&nbsp;sau. Đã chốt thì giữ&nbsp;nguyên.`,
      ...(r.chart && !r.partial ? ["Bảng xếp hạng Spotify Việt Nam ra chậm 1–2 ngày, nên hạng cao nhất có thể được bổ sung sau khi&nbsp;chốt."] : []),
    ])}
    ${src([["Spotify", tungSpotify()], ["YouTube", YT_CHANNEL], ["kworb.net", VN_CHART_URL], ["TikTok", `${TT_ROOT}/@${TT_OWN}`], ["Facebook", "https://www.facebook.com/MTP.Fan"], ["Instagram", "https://www.instagram.com/sontungmtp/"], ["Threads", "https://www.threads.com/@sontungmtp"], ["X", "https://x.com/sontungmtp777"]])}
    <p class="faint wk-made">${r.final ? "Chốt" : "Cập nhật"} lúc ${fmtDT(r.made_at)}</p>
  </section>`;
}
async function afterWrapped() {
  const pick = $("#wrPick"), go = (v) => { S.wrapped = v; render(true); };
  if (pick && pick.tagName === "SELECT") pick.onchange = (e) => { e.target.blur(); go(e.target.value); };
  else if (pick) $$("button", pick).forEach((b) => (b.onclick = () => go(b.dataset.v)));
  if (!$("#wrAll")) return;
  $("#wrAll").onclick = wrSaveAll;
  const { reports } = await api("/api/wrapped");
  wrPictures(wrPicked(reports)).catch((e) => { console.error(e); toast({ title: "Chưa vẽ được hình", body: "Kiểm tra mạng rồi mở lại tab này.", level: "warning" }); });
}

/* ------------------------------------------------ Sơn Tùng's events (private view) */
// One box per event (tracker/countdown.py), folded like the songs on New Songs; #/su-kien/<id> opens one. An event with a
// "battle" compares the shows of that night by one TikTok hashtag each, ranked by new videos since the first reading.
const cdNum = (g, k) => (g ? `<b class="num">${signed(g[k])}</b>` : `<span class="faint">${NA}</span>`);
// One clip: cover, who and when, caption, link; its four counts with the TikTok tab's icons.
const CD_CLIPS = 5; // shown at first, after "Xem thêm": all that tracker/clips.py lists (10)
function cdClip(c, i, open) {
  const url = esc(ttUrl(c));
  return `<article class="cdn-clip"${i >= CD_CLIPS && !open ? " hidden" : ""}>
    <a class="cdn-cover" href="${url}" target="_blank" rel="noopener noreferrer" tabindex="-1" aria-hidden="true">${c.cover ? `<img src="${esc(c.cover)}" alt="" loading="lazy">` : ttIcon("works")}<i class="tt-rank">#${i + 1}</i></a>
    <div class="cdn-post"><b>@${esc(c.handle)}</b><small>${fmtDT(c.at)}</small><p>${esc(c.text || "Không có mô tả")}</p><a class="src-link" href="${url}" target="_blank" rel="noopener noreferrer">Xem bài đăng ↗</a></div>
    <ul class="cdn-counts">${["views", "likes", "comments", "shares"].map((k) => `<li title="${TT_FIELDS[k]}">${ttIcon(k)}<b class="num" aria-label="${TT_FIELDS[k]}: ${isNum(c[k]) ? fmt(c[k]) : NA}">${isNum(c[k]) ? fmt(c[k]) : NA}</b></li>`).join("")}</ul></article>`;
}
function cdList(s) {
  const top = s.clips.top, open = S.clipsOpen.has(s.tag), more = top.length - CD_CLIPS;
  return `<div class="cdn-group" data-clips="${esc(s.tag)}"><h3 class="card-title">${evWho(s)}</h3>${top.length ? `<div class="cdn-clips">${top.map((c, i) => cdClip(c, i, open)).join("")}
    ${more > 0 ? `<button type="button" class="btn ghost cdn-more" aria-expanded="${open}" data-more="${more}">${cdMore(open, more)}</button>` : ""}</div>` : `<p class="faint">Chưa tìm thấy clip nào.</p>`}</div>`;
}
const cdMore = (open, more) => (open ? "Thu gọn" : `Xem thêm ${more} clip`);
// One measure as bars. Too few figures to compare: the figures alone, no bars.
function cdBars(m, rows) {
  const max = Math.max(...m.values.map((v) => v[1])), result = m.first === null ? "" : m.first ? `${m.first} dẫn` : m.text.split(" (")[0], [, ...why] = m.text.split(". ");
  return `<div class="cdn-measure"><h4>${esc(m.label)}</h4>${m.values.length ? `<small>${esc(m.unit)}</small>
    <ul class="cdn-bars">${m.values.map(([name, v]) => `<li style="--c:${rows.find((s) => s.name === name)?.color || "var(--muted)"}"><span>${esc(name)}</span><b class="num">${m.sign && v > 0 ? m.sign : ""}${fmt(v)}</b>${m.first === null ? "" : `<i><i style="width:${max > 0 ? Math.max(0, v / max * 100).toFixed(1) : 0}%"></i></i>`}</li>`).join("")}</ul>` : ""}
    <p>${result ? `<b>${esc(result)}</b>` : `<span class="faint">${m.values.length ? "Còn ít quá, chưa so được" : "Chưa có số"}</span>`}${why.length ? `<br><small>${esc(why.join(". "))}.</small>` : m.first !== null && !m.counted ? `<br><small>Chỉ để xem thêm, không tính vào kết&nbsp;luận.</small>` : ""}</p></div>`;
}
// Each show's share of all the new videos, as a ring; the list beside it says the same in figures.
function cdRing(rows) {
  const got = rows.map((s) => ({ s, n: Math.max(0, s.all?.videos || 0) })), sum = got.reduce((n, x) => n + x.n, 0), R = 42, C = 2 * Math.PI * R;
  const pct = (n) => `${Math.round(n / sum * 100)}%`, parts = got.filter((x) => x.n), gap = parts.length > 1 ? 3 : 0;
  let from = 0;
  if (sum < 5) return `<div class="cdn-measure"><h4>Thị phần video mới</h4><p class="faint">Mới có ${fmt(sum)} video, chưa đủ để vẽ.</p></div>`;
  return `<div class="cdn-measure"><h4>Thị phần video mới</h4><small>gắn hashtag của show trên TikTok</small><div class="cdn-ring"><svg viewBox="0 0 110 110" role="img" aria-label="${esc(got.map((x) => `${x.s.name} ${pct(x.n)}`).join(", "))}"><g transform="rotate(-90 55 55)">${parts.map((x) => {
    const len = x.n / sum * C, arc = `<circle cx="55" cy="55" r="${R}" style="--c:${x.s.color}" stroke-dasharray="${Math.max(1, len - gap).toFixed(2)} ${C.toFixed(2)}" stroke-dashoffset="${(-from).toFixed(2)}"><title>${esc(x.s.name)}: ${fmt(x.n)} video, ${pct(x.n)}</title></circle>`;
    from += len;
    return arc;
  }).join("")}</g><text x="55" y="55" class="num">${fmt(sum)}</text><text x="55" y="69" class="sub">video mới</text></svg>
    <ul>${got.map((x) => `<li style="--c:${x.s.color}"><span>${esc(x.s.name)}</span><b class="num">${pct(x.n)}</b></li>`).join("")}</ul></div></div>`;
}
// The clips about each artist found in the last 48 hours (tracker/clips.py): totals, then the most viewed ones.
function cdClips(d) {
  const rows = d.artists.filter((s) => s.clips?.at);
  if (!rows.length) return "";
  const n = (v) => `<td class="r num">${fmt(v)}</td>`;
  return `<div class="section"><h2 class="h3">Clip TikTok nhiều thảo luận trong 48 giờ qua</h2>
    <div class="table-wrap"><table class="cdn-table"><thead><tr><th>Nghệ sĩ</th><th class="r">Lượt xem</th><th class="r">Thích</th><th class="r">Bình luận</th><th class="r">Chia sẻ</th><th class="r">Số clip tìm thấy</th><th class="r">Số kênh đã đọc</th></tr></thead>
      <tbody>${rows.map((s) => `<tr><td>${evWho(s)}</td>${n(s.clips.views)}${n(s.clips.likes)}${n(s.clips.comments)}${n(s.clips.shares)}<td class="r num">${fmt(s.clips.count)}${s.clips.unclear ? `<br><small class="faint">bỏ ${fmt(s.clips.unclear)} clip không rõ là&nbsp;ai</small>` : ""}</td>${n(s.clips.channels || 0)}</tr>`).join("")}</tbody></table></div>
    ${rows.some((s) => s.clips.stage) ? `<h3 class="card-title cdn-stage">Trong đó, clip nhắc cả tên nghệ sĩ lẫn show của người&nbsp;đó</h3><div class="table-wrap"><table class="cdn-table"><thead><tr><th>Nghệ sĩ</th><th class="r">Lượt xem</th><th class="r">Thích</th><th class="r">Bình luận</th><th class="r">Chia sẻ</th><th class="r">Số clip</th></tr></thead>
      <tbody>${rows.map((s) => ({ s, g: s.clips.stage || {} })).map(({ s, g }) => `<tr><td>${evWho(s, `<br><small class="muted">${esc(s.show)}</small>`)}</td>${n(g.views || 0)}${n(g.likes || 0)}${n(g.comments || 0)}${n(g.shares || 0)}${n(g.count || 0)}</tr>`).join("")}</tbody></table></div>` : ""}
    ${rows.map(cdList).join("")}
    <p class="faint wk-made">Tìm lúc ${fmtDT(Math.max(...rows.map((s) => s.clips.at)))}. Đây là những clip app tìm được, không phải tất cả clip trên&nbsp;TikTok.</p></div>`;
}
async function pageEvents() {
  const { events } = await api("/api/events");
  const asked = location.hash.replace(/^#\/?/, "").split(/[?/]/)[1];
  if (S.event === null) S.event = (events.find((e) => e.id === asked) || events[0] || {}).id || "";
  return `<section class="page cdn nr">
    ${pageHead("Sự", "kiện.", "Show và event có Sơn&nbsp;Tùng&nbsp;M-TP" + (NEUTRAL ? "." : ",<br>kèm so sánh với đối thủ khi&nbsp;cần."), "photo-stadium.jpg", "Sơn Tùng M-TP", "r")}
    ${events.length ? events.map((e, i) => {
      const on = e.id === S.event, id = `ev-${e.id}`, [year, month] = e.date.split("-"), before = i ? events[i - 1].date : "";
      const count = (start) => `<small class="num">${events.filter((x) => x.date.startsWith(start)).length} sự kiện</small>`;
      return `${before.startsWith(year) ? "" : `<h2 class="h2 ev-year"><span class="num">${year}</span> ${count(year)}</h2>`}${before.startsWith(`${year}-${month}`) ? "" : `<h3 class="ev-month">Tháng <span class="num">${Number(month)}</span> ${count(`${year}-${month}`)}</h3>`}<div class="nr-item${on ? " open" : ""}" data-event="${esc(e.id)}"><div class="nr-bar"><h3><button type="button" class="nr-open" aria-expanded="${on}" aria-controls="${esc(id)}">
        ${e.photo ? `<img src="assets/${esc(e.photo)}" alt="" loading="lazy">` : ""}
        <span class="nr-what"><span class="nr-name">${esc(e.name)}</span><span class="nr-date"><span class="nb">${isoFull(e.date)}</span>${e.place ? ` · ${esc(e.place)}` : ""}</span>${e.recap ? `<span class="nr-recap">${esc(e.recap)}</span>` : ""}</span>
        <svg class="nr-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button></h3></div>
        <div class="nr-body" id="${esc(id)}"${on ? "" : " hidden"}>${on ? eventBody(e) : ""}</div></div>`;
    }).join("") : `<div class="card"><div class="empty">Chưa có sự kiện nào.</div></div>`}
  </section>`;
}
const evPhoto = (s, cls) => (s.photo ? `<img class="${cls}" src="assets/${esc(s.photo)}" alt="${esc(s.name)}" loading="lazy">` : "");
// The hours all the shows share: what was gained between the two ends, or since the start while it is still on.
const evHours = (d) => (d.night_end ? `Trong ${fmtDT(d.night).split(" ")[0]} – ${fmtDT(d.night_end).split(" ")[0]}` : `Từ ${fmtDT(d.night)}`);
const evNight = (d, s) => `<br>${evHours(d)}: ${s.night ? cdNum(s.night, "videos") : nowSec() < d.night ? `<span class="faint">chưa tới giờ</span>` : `<span class="faint">${NA}</span>`}`;
const evWho = (s, more = "") => `<div class="cdn-who">${s.face || s.photo ? `<img class="${s.face ? "face" : ""}" src="assets/${esc(s.face || s.photo)}" alt="" loading="lazy">` : ""}<div><b>${esc(s.name)}</b>${more}</div></div>`;
// The public page: his own show and his own numbers, nothing to compare with (tracker/countdown.py, public_view).
function ownBody(e) {
  const d = e.own || e.battle, note = e.note ? `<p>${esc(e.note)}</p>` : "", tag = (s) => `<a class="src-link" href="${TT_ROOT}/tag/${encodeURIComponent(s.tag)}" target="_blank" rel="noopener">#${esc(s.tag)} ↗</a>`;
  if (!d) return note || `<p class="muted">Sự kiện này chưa có số&nbsp;liệu.</p>`;
  const said = (s) => `<br>Nhắc tên trên YouTube: ${isNum(s.said) ? `<b class="num">${fmt(s.said)}</b> video mới` : `<span class="faint">${NA}</span>`}`;
  const stat = (label, value, text, share = null) => `<div class="cdn-measure"><h4>${label}</h4><div class="cdn-big num">${value}</div><small>${text}</small>${share === null ? "" : `<ul class="cdn-bars"><li style="--c:var(--red)"><i><i style="width:${share}%"></i></i></li></ul>`}</div>`;
  const grown = (s, from) => stat(esc(s.name), s.all ? signed(s.all.videos) : NA, `video TikTok gắn #${esc(s.tag)} từ&nbsp;${fmtDT(from)}`);
  const sum = [...d.shows.map((s) => grown(s, d.from)), ...d.artists.map((s) => grown(s, d.artists_from)),
    ...d.artists.filter((s) => s.clips?.count).map((s) => stat("Clip viral 48 giờ qua", fmt(s.clips.views), `lượt xem của ${fmt(s.clips.count)} clip tìm&nbsp;được`)),
    ...d.artists.filter((s) => s.clips?.stage?.count).map((s) => {
      const share = Math.round(s.clips.stage.views / Math.max(1, s.clips.views) * 100);
      return stat(`Clip nhắc cả ${esc(s.name)} lẫn ${esc(s.show)}`, fmt(s.clips.stage.views), `lượt xem của ${fmt(s.clips.stage.count)} clip, bằng ${share}% clip&nbsp;viral`, share);
    }),
    ...d.artists.filter((s) => isNum(s.said)).map((s) => stat("YouTube", fmt(s.said), `video mới nhắc tên ${esc(s.name)}`))];
  return `${note}<div class="grid g2">${d.shows.map((s) => `<div class="card cdn-show">${evPhoto(s, "cdn-photo")}
      <h3 class="card-title">${esc(s.name)}</h3><small>${tag(s)}</small>
      <div class="cdn-big num">${signed(s.all?.videos ?? 0)}</div><small>video TikTok mới từ ${fmtDT(d.from)}</small>
      <p>Lượt xem tăng: ${cdNum(s.all, "views")}<br>1 giờ qua: ${cdNum(s.hour, "videos")}${evNight(d, s)}${said(s)}</p>
      <p>${esc(s.place)}<br>${esc(s.time)}</p><p class="faint">${esc(s.who)}</p>
      <p class="faint">Tổng <span class="num">${fmt(s.videos)}</span> video, <span class="num">${fmt(s.views)}</span> lượt&nbsp;xem</p></div>`).join("")}
    ${d.artists.map((s) => `<div class="card cdn-show">${evPhoto(s, "cdn-photo person wide")}
      <h3 class="card-title">${esc(s.name)}</h3><small>${tag(s)}</small>
      <div class="cdn-big num">${s.all ? signed(s.all.videos) : NA}</div><small>video TikTok tăng thêm từ ${fmtDT(d.artists_from)}</small>
      <p>1 giờ qua: ${cdNum(s.hour, "videos")}${evNight(d, s)}${said(s)}</p>
      <p class="faint">Tổng <span class="num">${fmt(s.videos)}</span> video&nbsp;TikTok</p></div>`).join("")}</div>
    ${cdClips(d)}
    <div class="section"><h2 class="h3">Video mới theo thời gian</h2><div class="grid g2"><div class="card"><h3 class="card-title">${d.shows.map((s) => esc(s.name)).join(", ")}</h3><div class="chart-box sm"><canvas id="cdChart"></canvas></div></div>
      ${d.artists.length ? `<div class="card"><h3 class="card-title">${d.artists.map((s) => `#${esc(s.tag)}`).join(", ")}</h3><div class="chart-box sm"><canvas id="cdArtists"></canvas></div></div>` : ""}</div></div>
    <div class="section"><h2 class="h3">Tóm tắt</h2><div class="card cdn-sum"><div class="cdn-measures">${sum.join("")}</div></div></div>
    ${methodNote("Cách đo:", [
      "Đếm số video của hashtag chính thức của show và hashtag tên Sơn&nbsp;Tùng&nbsp;M-TP trên TikTok, tính từ lần đọc đầu&nbsp;tiên.",
      "Số tăng thêm đã trừ video bị xoá, nên có lúc&nbsp;âm. Hashtag tên nghệ sĩ nói về nghệ sĩ nói chung, không chỉ về&nbsp;show.",
      "Phần nhắc tên đếm trên YouTube: video mới có tên show hoặc tên nghệ sĩ trong tiêu đề hay mô tả, không cần hashtag. Đây là mẫu YouTube trả về, không phải tất&nbsp;cả.",
      "Clip nhiều thảo luận: lấy từ mục “TikTok đang nói gì về Sơn&nbsp;Tùng” ở tab&nbsp;TikTok, dù nói về chuyện gì. Danh sách không hiện một số clip nhắc tới nghệ sĩ&nbsp;khác.",
      "Tổng lượt xem có thể gồm cả video quảng&nbsp;cáo. Chưa có Facebook và&nbsp;Threads.",
      ...d.shows.filter((s) => s.also).map((s) => `#${esc(s.tag)} ${esc(s.also)}.`),
      `Đọc lại khoảng 15 phút một lần, tới ${fmtDT(d.until)}. TikTok có thể cập nhật số&nbsp;trễ.`,
    ])}
    ${src([["TikTok", TT_ROOT]])}
    <p class="faint wk-made">Số đọc lúc ${fmtDT(Math.min(...d.shows.map((s) => s.at)))}</p>`;
}
function eventBody(e) {
  if (NEUTRAL || (e.battle && e.battle.shows.length < 2 && e.battle.artists.length < 2)) return ownBody(e); // nobody to compare with
  const d = e.battle, note = e.note ? `<p>${esc(e.note)}</p>` : "";
  if (!d) return note || `<p class="muted">Sự kiện này không so sánh với đối&nbsp;thủ.</p>`;
  const sum = d.shows.reduce((n, s) => n + Math.max(0, s.all?.videos || 0), 0), at = Math.min(...d.shows.map((s) => s.at));
  const night = d.shows.some((s) => s.night), rank = (s) => 1 + d.shows.filter((x) => (x.all?.videos ?? 0) > (s.all?.videos ?? 0)).length;
  const verdict = d.verdict?.length ? `<div class="section"><h2 class="h3">Tổng kết</h2>${d.verdict.map((v) => {
    const shows = v.kind === "Show", rows = shows ? d.shows : d.artists;
    return `<div class="card cdn-sum"><small>${v.kind}</small><h3 class="card-title">${esc(v.text)}</h3><div class="cdn-measures${shows ? "" : " two"}">${shows ? cdRing(rows) : ""}${v.lines.map((m) => cdBars(m, rows)).join("")}</div></div>`;
  }).join("")}<p class="faint wk-made">Ai dẫn nhiều mục hơn thì nhỉnh hơn. Chênh không quá 2 video hoặc dưới 10% là ngang nhau. Mục nào số còn quá ít thì chưa&nbsp;tính.</p></div>` : "";
  return `${note}<p class="muted nr-range">Show nào có nhiều video TikTok mới hơn, tính từ&nbsp;<b>${fmtDT(d.from)}</b></p>
    <div class="grid g3">${d.shows.map((s) => `<div class="card cdn-show">${evPhoto(s, "cdn-photo")}
      <div class="cdn-top"><span class="rank ${sum && rank(s) === 1 ? "top" : ""}">${sum ? rank(s) : "–"}</span><h3 class="card-title">${esc(s.name)}</h3></div>
      <div class="cdn-big num">${signed(s.all?.videos ?? 0)}</div><small>video mới${sum ? `, chiếm ${Math.round(Math.max(0, s.all?.videos || 0) / sum * 100)}% của cả ${d.shows.length} show` : ""}</small>
      <p>1 giờ qua: ${cdNum(s.hour, "videos")}${evNight(d, s)}</p><p>${esc(s.place)}<br>${esc(s.time)}</p><p class="faint">${esc(s.who)}</p></div>`).join("")}</div>
    <div class="section"><h2 class="h3">Số chi tiết</h2><div class="table-wrap"><table class="cdn-table"><thead><tr><th>Show</th><th class="r">Video mới</th><th class="r">Lượt xem tăng</th><th class="r">Video mới 1 giờ qua</th>${night ? `<th class="r">${evHours(d)}</th>` : ""}<th class="r">Tổng video</th><th class="r">Tổng lượt xem</th></tr></thead>
      <tbody>${d.shows.map((s) => `<tr><td>${evWho(s, `<br><a class="src-link" href="${TT_ROOT}/tag/${encodeURIComponent(s.tag)}" target="_blank" rel="noopener">#${esc(s.tag)} ↗</a>`)}</td><td class="r">${cdNum(s.all, "videos")}</td><td class="r">${cdNum(s.all, "views")}</td><td class="r">${cdNum(s.hour, "videos")}</td>${night ? `<td class="r">${cdNum(s.night, "videos")}</td>` : ""}<td class="r num">${fmt(s.videos)}</td><td class="r num">${fmt(s.views)}</td></tr>`).join("")}</tbody></table></div></div>
    ${d.artists.length ? `<div class="section"><h2 class="h3">Thảo luận về từng nghệ sĩ</h2><div class="grid g3">${d.artists.map((s) => `<div class="card cdn-show">${evPhoto(s, "cdn-photo person")}
      <h3 class="card-title">${esc(s.name)}</h3><small>${esc(s.show)} · <a class="src-link" href="${TT_ROOT}/tag/${encodeURIComponent(s.tag)}" target="_blank" rel="noopener">#${esc(s.tag)} ↗</a></small>
      <div class="cdn-big num">${s.all ? signed(s.all.videos) : NA}</div><small>video TikTok tăng thêm từ ${fmtDT(s.points[0][0])}</small>
      <p>1 giờ qua: ${cdNum(s.hour, "videos")}${evNight(d, s)}<br>Nhắc tên trên YouTube: ${isNum(s.said) ? `<b class="num">${fmt(s.said)}</b> video mới${s.said_unclear ? `, bỏ ${fmt(s.said_unclear)} video không rõ là&nbsp;ai` : ""}` : `<span class="faint">${NA}</span>`}</p>
      <p class="faint">Tổng <span class="num">${fmt(s.videos)}</span> video TikTok${s.hint ? `<br>${esc(s.hint)}` : ""}</p></div>`).join("")}</div>
      <div class="card cdn-chart"><h3 class="card-title">Video TikTok tăng thêm: ${d.artists.filter((s) => !s.mixed).map((s) => `#${esc(s.tag)}`).join(", ")}</h3><div class="chart-box sm"><canvas id="cdArtists"></canvas></div></div></div>` : ""}
    ${cdClips(d)}
    <div class="section"><h2 class="h3">Nhắc tên show, không cần hashtag (YouTube)</h2><div class="table-wrap"><table class="cdn-table"><thead><tr><th>Show</th><th class="r">Video mới tìm thấy</th></tr></thead>
      <tbody>${d.shows.map((s) => `<tr><td>${evWho(s)}</td><td class="r">${isNum(s.said) ? `<b class="num">${fmt(s.said)}</b>` : `<span class="faint">${NA}</span>`}</td></tr>`).join("")}</tbody></table></div>
      <p class="faint wk-made">${d.searched ? `Tìm lúc ${fmtDT(d.searched)}, tính video đăng từ ${fmtDT(d.from)}` : "Chưa tìm lần&nbsp;nào"}</p></div>
    <div class="section"><h2 class="h3">Video mới theo thời gian</h2><div class="card"><div class="chart-box"><canvas id="cdChart"></canvas></div></div></div>
    ${verdict}
    ${methodNote("Cách đo:", [
      "Mỗi show đếm đúng một hashtag: tên chính thức kèm năm. Xếp hạng theo số video mới, bằng nhau thì xét lượt xem&nbsp;tăng.",
      "Đây là phần thảo luận đọc được trên TikTok, không phải bảng xếp hạng chính thức. Chưa có Facebook và&nbsp;Threads.",
      "TikTok không cho tìm theo caption khi chưa đăng nhập, nên phần xếp hạng show chưa có video không gắn&nbsp;hashtag.",
      "Phần nhắc tên đếm trên YouTube: video mới có tên show, hoặc “countdown” kèm địa điểm, trong tiêu đề hay mô tả. Mỗi video chỉ tính một lần cho mỗi show. Đây là mẫu YouTube trả về, không phải tất cả, nên không dùng để xếp&nbsp;hạng.",
      "Thứ tự nghệ sĩ xếp theo tổng lượt xem của clip nhiều thảo luận đã tìm&nbsp;được.",
      "Mỗi nghệ sĩ đếm một hashtag. Số tăng thêm đã trừ video bị xoá, nên có lúc&nbsp;âm. Hashtag này nói về nghệ sĩ nói chung, nên không cộng vào số của&nbsp;show.",
      "Clip nhiều thảo luận: cùng lượt đọc với mục “TikTok đang nói gì về Sơn&nbsp;Tùng”, tính mọi kênh có nhắc tên nghệ sĩ trong caption, kể cả fanpage, trừ kênh của chính nghệ&nbsp;sĩ. Ai được đọc nhiều kênh hơn hẳn thì mục này không tính vào kết&nbsp;luận.",
      "Không tính lượt xem của hashtag nghệ sĩ, vì TikTok trả số lệch nhau hàng chục triệu giữa các lần&nbsp;đọc.",
      "Tổng lượt xem có thể gồm cả video quảng cáo, nên không dùng để xếp&nbsp;hạng.",
      ...d.shows.filter((s) => s.also).map((s) => `#${esc(s.tag)} ${esc(s.also)}.`),
      "Clip nhắc cả tên lẫn show: caption có tên nghệ sĩ và tên show của người đó, hoặc “countdown” mà không ghi show khác. Đây là một phần của clip nhiều thảo luận nên không cộng thêm vào kết&nbsp;luận.",
      ...(d.notes || []).map(esc),
      `Đọc lại khoảng 15 phút một lần, tới ${fmtDT(d.until)}. TikTok có thể cập nhật số trễ, và số giảm khi video bị&nbsp;xoá.`,
    ])}
    ${src([["TikTok", TT_ROOT]])}
    <p class="faint wk-made">Số đọc lúc ${fmtDT(at)}</p>`;
}
async function afterEvents() {
  $$(".nr-open").forEach((b) => (b.onclick = () => {
    const id = b.closest(".nr-item").dataset.event;
    S.event = S.event === id ? "" : id;
    history.replaceState(null, "", S.event ? `#/su-kien/${id}` : "#/su-kien");
    render(true);
  }));
  $$(".cdn-more").forEach((b) => (b.onclick = () => {
    const box = b.closest("[data-clips]"), tag = box.dataset.clips, open = !S.clipsOpen.has(tag);
    S.clipsOpen[open ? "add" : "delete"](tag);
    $$(".cdn-clip", box).forEach((c, i) => (c.hidden = i >= CD_CLIPS && !open));
    b.setAttribute("aria-expanded", open);
    b.textContent = cdMore(open, b.dataset.more);
    if (!open) box.scrollIntoView({ block: "nearest" });
  }));
  const canvas = $("#cdChart");
  if (!canvas) return;
  const { shows, artists } = (await api("/api/events")).events.map((e) => (e.id === S.event ? e.battle || e.own : null)).find(Boolean);
  lineChart(canvas, shows.map((s, i) => ({ name: s.name, points: s.points, color: s.color || SONG_COLORS[i % SONG_COLORS.length] })));
  if ($("#cdArtists")) lineChart($("#cdArtists"), artists.filter((s) => !s.mixed).map((s, i) => ({ name: s.name, points: s.points, color: s.color || SONG_COLORS[i % SONG_COLORS.length] })));
}

/* ======================================================= chrome & render */
const PAGES = {
  dashboard: [pageDashboard, afterDashboard], milestones: [pageMilestones, afterMilestones], weekly: [pageWeekly, afterWeekly], wrapped: [pageWrapped, afterWrapped], events: [pageEvents, afterEvents], compare: [pageCompare, afterCompare], songs: [pageSongs, afterSongs],
  tiktok: [pageTikTok, afterTikTok], youtube: [pageYoutube, afterYoutube], newsong: [pageNewSong, afterNewSong], social: [pageSocial, afterSocial],
  rivals: [pageRivals, afterRivals], top: [pageTop, afterTop], records: [pageRecords, afterRecords],
  viberate: [pageViberate, afterViberate], alerts: [pageAlerts, afterAlerts], settings: [pageSettings, afterSettings],
};
let renderSeq = 0;
// An iframe restarts whenever it leaves the page, so a live embed marked data-keep (the subscriber counter) stays where
// it is and the rest of the page is rebuilt around it. Returns false when the new page has no such embed.
function patchAround(root, html) {
  const old = root.querySelector("[data-keep]");
  if (!old) return false;
  const tpl = document.createElement("template");
  tpl.innerHTML = html;
  const fresh = tpl.content.querySelector(`[data-keep="${CSS.escape(old.dataset.keep)}"]`);
  if (!fresh) return false;
  const chain = (el, top) => { const c = [el]; while (el !== top) c.unshift((el = el.parentNode)); return c; };
  const a = chain(old, root), b = chain(fresh, tpl.content);
  if (a.length !== b.length || a.some((n, i) => i && n.tagName !== b[i].tagName)) return false;
  for (let i = 0; i < a.length - 1; i++) {
    const keep = a[i + 1], pivot = b[i + 1];
    [...a[i].childNodes].forEach((n) => n !== keep && n.remove());
    let before = true;
    for (const n of [...b[i].childNodes]) {
      if (n === pivot) before = false;
      else if (before) a[i].insertBefore(n, keep);
      else a[i].appendChild(n);
    }
    if (i + 1 < a.length - 1) {
      for (const at of [...keep.attributes]) if (!pivot.hasAttribute(at.name)) keep.removeAttribute(at.name);
      for (const at of [...pivot.attributes]) keep.setAttribute(at.name, at.value);
    }
  }
  return true;
}
async function render(keepScroll = false, refocus = null) {
  const seq = ++renderSeq;
  const [view, after] = PAGES[S.page] || PAGES.dashboard;
  const y = window.scrollY;
  let html;
  try { html = await view(); } catch (e) { html = `<section class="page"><div class="empty">Lỗi: ${esc(e.message)}</div></section>`; }
  if (seq !== renderSeq) return;
  destroyCharts();
  const caret = refocus && $(refocus) ? $(refocus).selectionStart : null;
  if (!patchAround($("#app"), html)) $("#app").innerHTML = html;
  if (keepScroll) window.scrollTo(0, y);
  if (refocus && $(refocus)) { $(refocus).focus(); if (caret != null) $(refocus).setSelectionRange(caret, caret); }
  fitHeadings();
  if (after) { try { await after(); } catch (e) { console.error(e); } }
}
function route() {
  // private link / #khoa opened in a tab that was already open
  if (STATIC && (KEY_HASH.test(location.hash) || location.hash === "#khoa") && applyKeyHash(true)) return;
  if (LOCKED) return;
  const key = location.hash.replace(/^#\/?/, "").split("?")[0];
  const [tab, song] = key.split("/");
  let page = ROUTES[tab] || "dashboard";
  if (STATIC && (page === "settings" || (NEUTRAL && ["rivals", "weekly", "wrapped"].includes(page)))) {
    page = "dashboard";
    history.replaceState(null, "", "#/");
  }
  S.page = page;
  if (page !== "newsong") liveClose(); // the premiere's live counts are only listened to on New Songs
  $$("#tabs a").forEach((a) => a.classList.toggle("active", a.dataset.page === S.page));
  const shown = render(false);
  if (tab === "tong-ket") shown.then(() => {
    const r = S.page === "newsong" && $("#nsRecap") && (recapsOf(S.nsData).find((x) => slugify(x.title) === song) || recapsOf(S.nsData)[0]);
    if (!r) return;
    openRecap(S.nsData, r.release_at);
    $(`.nr-item[data-rel="${r.release_at}"]`).scrollIntoView();
  });
  if (window.scrollY > $(".cover").offsetHeight) window.scrollTo({ top: $(".cover").offsetHeight - 2 });
  routed = true;
  countView();
}
/* Visitor counter (GoatCounter, no cookies; the stats are only visible in the owner's GoatCounter account).
   Public website only — never the owner's private view (rieng.html) or a local copy. Each tab counts as its own
   page ("/new-songs"…); the raw #hash is never sent, as the private link carries a key there. */
let counterReady = false, routed = false;
function countView() {
  if (!counterReady || !routed) return;
  const key = location.hash.replace(/^#\/?/, "").split(/[?/]/)[0];
  const tab = $(`#tabs a[data-page="${S.page}"]`);
  window.goatcounter.count({ path: ROUTES[key] ? `/${key}` : "/", title: tab ? tab.textContent.trim() : document.title });
}
function loadCounter() {
  if (!STATIC || PRIVATE_PAGE || !CFG.goatcounter) return;
  window.goatcounter = { no_onload: true };
  const s = document.createElement("script");
  s.async = true;
  s.src = "https://gc.zgo.at/count.js";
  s.dataset.goatcounter = CFG.goatcounter;
  s.onload = () => { counterReady = !!(window.goatcounter && window.goatcounter.count); countView(); };
  document.head.appendChild(s);
}
async function refreshState(rerender = true) {
  try {
    const st = await api("/api/state");
    if (STATIC) prepareStaticState(st);
    S.state = st;
    updateChrome();
    if (rerender && !isTyping()) render(true);
  } catch (e) {
    setLive("err", STATIC ? "Chưa tải được dữ liệu — đang thử lại…" : "Mất kết nối máy chủ");
  }
}

/* website: poll the JSON snapshot, unseen alerts are remembered per device */
// Installed private app with no key on this phone yet: paste the private link once.
function renderUnlock() {
  $("#tabs").hidden = true;
  setLive("err", "Bản riêng chưa mở khoá");
  $("#app").innerHTML = `<section class="page"><div class="card unlock">
    <h3 class="card-title">🔒 Mở khoá bản riêng</h3>
    <p class="muted" style="margin-top:-4px">App này chưa có khoá trên máy. Dán <b>link riêng</b> của bạn (link có <code>#k=</code>) rồi bấm <b>Mở khoá</b> — chỉ cần làm 1 lần.</p>
    <input class="input" id="unlockInput" placeholder="…/rieng.html#k=…" autocomplete="off" autocapitalize="off" spellcheck="false">
    <div class="row" style="margin-top:12px"><button class="btn" id="unlockBtn">Mở khoá</button><button class="btn ghost" id="unlockPaste">Dán link đã copy</button><a class="btn ghost" href="./">Xem bản public</a></div>
    <p class="faint" id="unlockMsg" style="font-size:13px;margin:10px 0 0"></p>
  </div></section>`;
  const msg = (t) => ($("#unlockMsg").textContent = t);
  $("#unlockPaste").onclick = async () => {
    try { $("#unlockInput").value = await navigator.clipboard.readText(); msg(""); }
    catch (e) { msg("Không đọc được link đã copy — nhấn giữ ô ở trên rồi chọn Dán."); }
  };
  $("#unlockBtn").onclick = async () => {
    const v = $("#unlockInput").value.trim();
    const m = v.match(/#(?:k|rieng)=([A-Za-z0-9_-]{43})/) || v.match(/^([A-Za-z0-9_-]{43})$/);
    if (!m) return msg("Không thấy khoá trong link này — copy lại nguyên link riêng nhé.");
    msg("Đang kiểm tra…");
    try {
      await unsealVault(await getJSON("data/private.json"), m[1]);
    } catch (e) {
      return msg(e.message === "bad key" ? "Khoá không đúng." : "Chưa tải được dữ liệu — kiểm tra mạng rồi thử lại.");
    }
    localStorage.setItem("st_vault_key", m[1]);
    location.reload();
  };
}
/* website: poll the JSON snapshot, unseen alerts are remembered per device */
function prepareStaticState(st) {
  if (!st.rivals) st.rivals = st.peers || [];
  const ids = (st.alerts && st.alerts.ids) || [];
  const latest = ids.length ? Math.max(...ids) : 0;
  if (localStorage.getItem("st_seen_alert") === null) localStorage.setItem("st_seen_alert", String(latest));
  const seen = Number(localStorage.getItem("st_seen_alert")) || 0;
  st.alerts.unseen = ids.filter((id) => id > seen).length;
  if (S.lastAlertId != null) (st.alerts.recent || []).filter((a) => a.id > S.lastAlertId).reverse().forEach((a) => onAlert(a, false));
  S.lastAlertId = Math.max(S.lastAlertId || 0, latest);
}
function markAlertsSeen() {
  const ids = (S.state && S.state.alerts.ids) || [];
  localStorage.setItem("st_seen_alert", String(ids.length ? Math.max(...ids) : 0));
  if (S.state) S.state.alerts.unseen = 0;
  updateChrome();
}
async function pollData(manual = false) {
  try {
    const res = await fetch(`data/meta.json?t=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const meta = await res.json();
    const changed = String(meta.version) !== dataVersion;
    if (changed) {
      dataVersion = String(meta.version);
      await loadVault();
      await refreshState(S.state != null);
    }
    if (manual) toast({ title: changed ? "Đã tải số mới nhất" : "Đang là số mới nhất", body: `Dữ liệu lúc ${fmtDT(meta.generated_at, true)}`, level: "info" });
  } catch (e) {
    setLive("err", "Mất kết nối — đang thử lại…");
  }
}
function isTyping() {
  const el = document.activeElement;
  return el && (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type !== "checkbox") || el.tagName === "SELECT") || !$("#modal").hidden;
}
function setLive(kind, text) {
  const chip = $("#liveChip");
  chip.className = "live-chip " + kind;
  chip.querySelector("span").textContent = text;
}
function updateChrome() {
  const st = S.state;
  if (!st) return;
  const s = st.status || {};
  if (STATIC) {
    const at = st.generated_at || s.finished_at;
    setLive(nowSec() - at > 3 * 3600 ? "err" : "ok", `LIVE · cập nhật ${fmtDT(at, true)} · tự động ~${CFG.refresh_minutes || 15} phút/lần`);
  } else if (s.state === "running") setLive("busy", s.message || "Đang cập nhật…");
  else if (s.state === "error") setLive("err", s.message || "Lỗi cập nhật");
  else setLive("ok", `LIVE · kiểm tra ${fmtDT(s.finished_at || (st.main && st.main.last_checked_at), true)}${s.next_run_at ? ` · lần tới ${fmtDT(s.next_run_at).slice(0, 5)}` : ""}`);
  const badge = $("#alertBadge");
  badge.hidden = !st.alerts.unseen;
  badge.textContent = st.alerts.unseen;
  $("#refreshBtn").classList.toggle("spin", s.state === "running");
  tickCountdown();
}

/* New Songs tab: big countdown, time since the release, the cyclo's place on the road */
function tickNewSong() {
  const cd = $("#nsCountdown");
  if (cd) {
    const left = Number(cd.dataset.at) - nowSec();
    if (left <= 0) {
      if (!cd.dataset.done) { cd.dataset.done = "1"; render(true); } // released: switch to the tracking layout
    } else {
      const d = Math.floor(left / 86400), h = Math.floor((left % 86400) / 3600), m = Math.floor((left % 3600) / 60);
      cd.innerHTML = [[d, "ngày"], [h, "giờ"], [m, "phút"], [left % 60, "giây"]]
        .map(([v, u]) => `<div class="cdb"><b>${pad(v)}</b><span>${u}</span></div>`).join("");
    }
  }
  const since = $("#nsSince");
  if (since) {
    const s = Math.max(0, nowSec() - Number(since.dataset.at));
    since.textContent = `${s >= 86400 ? `${Math.floor(s / 86400)} ngày ` : ""}${pad(Math.floor((s % 86400) / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
  }
  const race = $("#nsRace");
  if (race && !race.classList.contains("arrived")) race.style.setProperty("--p", roadProgress(Number(race.dataset.at)).toFixed(5));
}
/* countdown on the cover */
function tickCountdown() {
  tickNewSong();
  const up = S.state && S.state.upcoming;
  const box = $("#countdown");
  if (!up || !up.release_at) { box.hidden = true; return; }
  box.hidden = false;
  const left = up.release_at - nowSec();
  const label = `<div class="cd-label"><small>${left > 0 ? "SẮP RA MẮT" : "ĐÃ RA MẮT"}</small><strong>${esc(up.title)}</strong></div>`;
  if (left > 0) {
    const d = Math.floor(left / 86400), h = Math.floor((left % 86400) / 3600), m = Math.floor((left % 3600) / 60), sec = left % 60;
    const boxes = [[d, "ngày"], [h, "giờ"], [m, "phút"], [sec, "giây"]].map(([v, u]) => `<div class="cd-box"><b>${pad(v)}</b><span>${u}</span></div>`).join("");
    box.innerHTML = label + `<div class="cd-boxes">${boxes}</div>`;
    const inline = $("#cdInline");
    if (inline) {
      inline.innerHTML = `<div class="big-number" style="font-size:40px">${d} ngày ${pad(h)}:${pad(m)}:${pad(sec)}</div>`;
      fitNumbers(inline);
    }
  } else {
    const t = up.track;
    // A new song shows 0 until Spotify publishes its first public count (once a day): not "0 stream".
    box.innerHTML = label + `<div class="cd-done num">${t ? (t.playcount > 0 ? `${fmt(t.playcount)} stream` : "Chờ Spotify công bố stream") : "Đang chờ lên Spotify…"}</div>`;
  }
}

/* toasts, browser notifications, sound */
function toast(a) {
  const el = document.createElement("div");
  el.className = "toast " + (a.level || "");
  el.innerHTML = `<b>${esc(a.title)}</b>${a.body ? `<small>${esc(a.body)}</small>` : ""}`;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), 8000);
}
function chime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [880, 1318].forEach((f, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = f; o.type = "sine";
      g.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.18);
      g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + i * 0.18 + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.18 + 0.5);
      o.connect(g).connect(ctx.destination);
      o.start(ctx.currentTime + i * 0.18); o.stop(ctx.currentTime + i * 0.18 + 0.55);
    });
  } catch (e) { /* ignore */ }
}
function onAlert(a, bump = true) {
  toast(a);
  if (S.state && S.state.settings.notify_sound) chime();
  if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
    try { new Notification(a.title, { body: a.body || "", icon: "assets/icon-192.png" }); } catch (e) { /* ignore */ }
  }
  if (bump && S.state) { S.state.alerts.unseen = (S.state.alerts.unseen || 0) + 1; updateChrome(); }
}
function connectEvents() {
  const es = new EventSource("/api/events");
  const onRefresh = debounce(() => refreshState(true), 1200);
  es.addEventListener("refresh", onRefresh);
  es.addEventListener("status", (e) => { if (S.state) { S.state.status = JSON.parse(e.data); updateChrome(); } });
  es.addEventListener("alert", (e) => onAlert(JSON.parse(e.data)));
  es.onerror = () => setLive("err", "Mất kết nối — đang thử lại…");
}
function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

/* theme */
function applyThemeLabel() {
  const t = document.documentElement.getAttribute("data-theme");
  $("#themeLabel").textContent = t === "light" ? "Light" : "Dark";
}
$("#themeBtn").onclick = () => {
  const t = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("theme", t);
  applyThemeLabel();
  render(true);
};
$("#refreshBtn").onclick = async () => {
  if (STATIC) return pollData(true);
  await api("/api/refresh", { method: "POST", body: {} });
  toast({ title: "Đang cập nhật số liệu từ Spotify…", level: "info" });
};
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-close]")) return closeModal();
  const historyButton = e.target.closest("[data-rival-history]");
  if (historyButton) {
    const rival = streamRival(historyButton.dataset.rivalHistory);
    if (rival) return openStreamHistory(rival, historyButton);
  }
  const pic = e.target.closest("[data-share]");
  if (pic) return openShare(SHARES.get(pic.dataset.share), wrOnJoke(pic, e));
  const csv = e.target.closest("[data-csv]");
  if (csv) return downloadCsv(csv.dataset.csv, csv.dataset.metric).catch((err) => toast({ title: err.message, level: "warning" }));
  if (e.target.closest("button, a, input, textarea, select, label")) return;
  const song = e.target.closest("[data-song]");
  if (song) return openSong(song.dataset.song);
  const yt = e.target.closest("[data-yt]");
  if (yt) return openVideo(yt.dataset.yt);
  const artist = e.target.closest("[data-artist]");
  if (artist) return openArtist(artist.dataset.artist);
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });
window.addEventListener("hashchange", route);

if (window.Chart) {
  Chart.defaults.font.family = "'Be Vietnam Pro', system-ui, sans-serif";
  Chart.defaults.font.size = 12;
  Chart.defaults.animation = false; // charts re-render on every live update; draw instantly
}
$("#year").textContent = new Date().getFullYear();
applyThemeLabel();
window.addEventListener("resize", debounce(fitHeadings, 150));
if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitHeadings);
(async function init() {
  if (LEAVING) return;
  if (STATIC) {
    $$('#tabs a[data-page="settings"]').forEach((a) => a.remove());
    if (NEUTRAL) $$('#tabs a:is([data-page="rivals"], [data-page="weekly"], [data-page="wrapped"])').forEach((a) => a.remove());
    if (PRIVATE_PAGE || localStorage.getItem("st_vault_key")) {
      // Only on the owner's devices: says which version this is and switches to the other one.
      const chip = Object.assign(document.createElement("a"), PRIVATE_PAGE
        ? { className: "vault-chip", href: "./", title: "Đang xem BẢN RIÊNG — bấm để xem bản public" }
        : { className: "vault-chip public", href: "rieng.html", title: "Đang xem BẢN PUBLIC — bấm để mở bản riêng" });
      chip.innerHTML = PRIVATE_PAGE ? `🔒<span class="vc-text"> Bản riêng</span>` : `🔓<span class="vc-text"> Bản public</span>`;
      $(".top-actions").prepend(chip);
    }
    if (LOCKED) {
      renderUnlock();
      fitHeadings();
      return;
    }
    if (PRIVATE_PAGE && IN_APP_BROWSER) {
      const note = document.createElement("div");
      note.className = "owner-note";
      note.innerHTML = `📲 Đang mở trong trình duyệt của ứng dụng khác (Messenger, Zalo…). Muốn cài <b>app riêng</b>: bấm <b>⋮</b> → <b>Mở bằng Chrome</b>, rồi trong Chrome chọn <b>Cài đặt ứng dụng</b>.`;
      $("#app").before(note);
    }
    $("#refreshBtn").title = "Tải số mới nhất";
    loadCounter();
    await pollData();
    route();
    setInterval(pollData, 60 * 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) pollData(); });
  } else {
    await refreshState(false);
    route();
    connectEvents();
    setInterval(() => refreshState(true), 5 * 60 * 1000);
  }
  setInterval(tickCountdown, 1000);
})();
