"""SQLite storage. Every metric change is kept as a timestamped data point."""
from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .util import now

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS artists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    image TEXT,
    header_image TEXT,
    bio TEXT,
    role TEXT NOT NULL DEFAULT 'pool',          -- main | rival | pool
    in_pool INTEGER NOT NULL DEFAULT 0,          -- part of the Top Vpop leaderboard
    color TEXT,
    added_at INTEGER NOT NULL,
    total INTEGER, lead INTEGER, solo INTEGER, feature INTEGER,
    track_count INTEGER, release_count INTEGER, top10_sum INTEGER,
    monthly_listeners INTEGER, followers INTEGER, world_rank INTEGER, top_cities TEXT,
    zone TEXT, signature TEXT, scan_state TEXT, last_error TEXT,
    last_checked_at INTEGER, last_scan_at INTEGER, last_change_at INTEGER
);

-- One row each time a value changes (kind='initial' for the first observation).
CREATE TABLE IF NOT EXISTS series (
    entity TEXT NOT NULL,          -- 'a:<artist id>' | 't:<track id>'
    metric TEXT NOT NULL,          -- total | lead | ml | followers | plays | viberate
    ts INTEGER NOT NULL,
    value INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'change',
    PRIMARY KEY (entity, metric, ts)
);

CREATE TABLE IF NOT EXISTS tracks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    artists TEXT,
    album_id TEXT, album_name TEXT, album_type TEXT, release_date TEXT, cover TEXT,
    duration_ms INTEGER, aliases TEXT,
    playcount INTEGER,
    pinned INTEGER NOT NULL DEFAULT 0,
    added_at INTEGER NOT NULL,
    last_checked_at INTEGER, last_change_at INTEGER
);

CREATE TABLE IF NOT EXISTS artist_tracks (
    artist_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    role TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (artist_id, track_id)
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    kind TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    title TEXT NOT NULL,
    body TEXT,
    artist_id TEXT, track_id TEXT, value INTEGER,
    seen INTEGER NOT NULL DEFAULT 0,
    dedupe TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS viberate (
    ts INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    name TEXT NOT NULL,
    slug TEXT,
    image TEXT,
    genre TEXT,
    popularity INTEGER,
    spotify_id TEXT,
    PRIMARY KEY (ts, rank)
);

CREATE TABLE IF NOT EXISTS top_tracks (
    artist_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    pos INTEGER,
    PRIMARY KEY (artist_id, track_id)
);

-- Every release ever listed for an artist, in any country. Spotify shows a slightly different
-- catalogue per country, so totals count the union of everything seen (see Engine.scan_artist).
CREATE TABLE IF NOT EXISTS releases (
    artist_id TEXT NOT NULL,
    id TEXT NOT NULL,
    name TEXT, type TEXT, date TEXT, cover TEXT,
    appears_on INTEGER NOT NULL DEFAULT 0,
    first_seen_at INTEGER NOT NULL,
    last_listed_at INTEGER,
    misses INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (artist_id, id)
);

-- Long videos of the main artist's YouTube channel (+ videos added by the owner). ``kind`` is set
-- for music videos only (mv | visualizer | remix | version | lyric); the rest just add to the total.
CREATE TABLE IF NOT EXISTS yt_videos (
    id TEXT PRIMARY KEY,
    channel_id TEXT,
    title TEXT NOT NULL DEFAULT '',
    song TEXT,
    kind TEXT,
    tab TEXT,                       -- videos | live | manual
    published TEXT,                 -- the date on the watch page (California time)
    published_at INTEGER,           -- the exact moment, from the official API
    duration_s INTEGER,
    thumb TEXT,
    views INTEGER, likes INTEGER, comments INTEGER,
    comments_exact INTEGER NOT NULL DEFAULT 1,
    upcoming INTEGER NOT NULL DEFAULT 0,
    pinned INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    added_at INTEGER NOT NULL,
    last_listed_at INTEGER, last_checked_at INTEGER, last_change_at INTEGER
);

-- Small pictures the website serves itself (TikTok's own links to them expire after two days).
CREATE TABLE IF NOT EXISTS pictures (id TEXT PRIMARY KEY, data BLOB NOT NULL);

CREATE INDEX IF NOT EXISTS idx_artist_tracks_track ON artist_tracks(track_id);
CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(ts);
"""

ARTIST_COLUMNS = {
    "name", "image", "header_image", "bio", "role", "in_pool", "color", "auto", "dismissed",
    "total", "lead", "solo", "feature",
    "track_count", "release_count", "top10_sum", "monthly_listeners", "followers", "world_rank",
    "top_cities", "zone", "signature", "scan_state", "last_error", "last_checked_at", "last_scan_at",
    "last_change_at",
}
TRACK_COLUMNS = {
    "name", "artists", "album_id", "album_name", "album_type", "release_date", "cover", "duration_ms",
    "aliases", "playcount", "pinned", "last_checked_at", "last_change_at",
}
YT_COLUMNS = {
    "channel_id", "title", "song", "kind", "tab", "published", "published_at", "duration_s", "thumb", "views", "likes",
    "comments", "comments_exact", "upcoming", "pinned", "active", "last_listed_at", "last_checked_at",
    "last_change_at",
}


class DB:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=30)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.conn.executescript(SCHEMA)
            cols = {r[1] for r in self.conn.execute("PRAGMA table_info(artists)").fetchall()}
            if "bio" not in cols:
                self.conn.execute("ALTER TABLE artists ADD COLUMN bio TEXT")
            if "auto" not in cols:
                self.conn.execute("ALTER TABLE artists ADD COLUMN auto INTEGER NOT NULL DEFAULT 0")
            if "dismissed" not in cols:
                self.conn.execute("ALTER TABLE artists ADD COLUMN dismissed INTEGER NOT NULL DEFAULT 0")
            if "published_at" not in {r[1] for r in self.conn.execute("PRAGMA table_info(yt_videos)").fetchall()}:
                self.conn.execute("ALTER TABLE yt_videos ADD COLUMN published_at INTEGER")
            if "artists" in tables and "releases" not in tables:
                self._start_union_catalogue()

    def _start_union_catalogue(self) -> None:
        """One-off for databases from before the ``releases`` table.

        Their totals mix catalogues listed in different countries (local machine vs. cloud
        runner), which shows up as fake jumps. Remember the release of every stored song, then
        drop the total/lead history and force a recount so each artist restarts from one
        consistent union count. Song playcounts are per recording and stay untouched.
        """
        with self.tx():
            self.conn.execute(
                "INSERT OR IGNORE INTO releases(artist_id, id, name, type, date, cover, appears_on, first_seen_at) "
                "SELECT at.artist_id, t.album_id, t.album_name, t.album_type, t.release_date, t.cover, 0, ? "
                "FROM artist_tracks at JOIN tracks t ON t.id = at.track_id WHERE t.album_id IS NOT NULL",
                (now(),))
            self.conn.execute("DELETE FROM series WHERE metric IN ('total', 'lead')")
            self.conn.execute("UPDATE artists SET signature=NULL")

    # ------------------------------------------------------------- primitives
    def q(self, sql: str, args: Sequence = ()) -> List[Dict[str, Any]]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def q1(self, sql: str, args: Sequence = ()) -> Optional[Dict[str, Any]]:
        with self.lock:
            row = self.conn.execute(sql, args).fetchone()
            return dict(row) if row else None

    def x(self, sql: str, args: Sequence = ()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, args)
            return cur.lastrowid or cur.rowcount

    def tx(self):
        db = self

        class _Tx:
            def __enter__(self):
                db.lock.acquire()
                db.conn.execute("BEGIN")
                return db

            def __exit__(self, exc_type, *_):
                try:
                    db.conn.execute("ROLLBACK" if exc_type else "COMMIT")
                finally:
                    db.lock.release()
                return False

        return _Tx()

    def close(self) -> None:
        """Fold the WAL back into the main file so ``tracker.db`` alone holds everything."""
        with self.lock:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.conn.close()

    # --------------------------------------------------------------- settings
    def get_setting(self, key: str, default=None):
        row = self.q1("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def set_setting(self, key: str, value) -> None:
        self.x("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value, ensure_ascii=False)))

    def settings(self, defaults: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(defaults)
        for row in self.q("SELECT key, value FROM settings"):
            if row["key"] in defaults:
                out[row["key"]] = json.loads(row["value"])
        return out

    # ---------------------------------------------------------------- artists
    def artist(self, artist_id: str) -> Optional[Dict[str, Any]]:
        return self.q1("SELECT * FROM artists WHERE id=?", (artist_id,))

    def artists(self) -> List[Dict[str, Any]]:
        return self.q("SELECT * FROM artists ORDER BY added_at, name")

    def upsert_artist(self, artist_id: str, **fields) -> None:
        fields = {k: v for k, v in fields.items() if k in ARTIST_COLUMNS}
        with self.lock:
            if self.artist(artist_id) is None:
                cols = ["id", "added_at"] + list(fields)
                self.x("INSERT INTO artists(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols))),
                       [artist_id, now()] + list(fields.values()))
            elif fields:
                self.update_artist(artist_id, **fields)

    def update_artist(self, artist_id: str, **fields) -> None:
        fields = {k: v for k, v in fields.items() if k in ARTIST_COLUMNS}
        if fields:
            self.x("UPDATE artists SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                   list(fields.values()) + [artist_id])

    def delete_artist(self, artist_id: str) -> None:
        with self.tx():
            self.conn.execute("DELETE FROM artists WHERE id=?", (artist_id,))
            self.conn.execute("DELETE FROM artist_tracks WHERE artist_id=?", (artist_id,))
            self.conn.execute("DELETE FROM releases WHERE artist_id=?", (artist_id,))

    # --------------------------------------------------------------- releases
    def known_releases(self, artist_id: str) -> List[Dict[str, Any]]:
        rows = self.q("SELECT id, name, type, date, cover, appears_on FROM releases WHERE artist_id=?", (artist_id,))
        for r in rows:
            r["appears_on"] = bool(r["appears_on"])
        return rows

    def save_releases(self, artist_id: str, listed: Iterable[Dict[str, Any]], ts: int,
                      loaded: Iterable[str] = (), missed: Iterable[str] = ()) -> None:
        """``listed``: releases Spotify lists right now. ``loaded``/``missed``: remembered releases
        that are not listed here and did / did not load. Three misses in a row = gone for good."""
        with self.tx():
            for r in listed:
                self.conn.execute(
                    "INSERT INTO releases(artist_id, id, name, type, date, cover, appears_on, first_seen_at, "
                    "last_listed_at, misses) VALUES(?,?,?,?,?,?,?,?,?,0) ON CONFLICT(artist_id, id) DO UPDATE SET "
                    "name=excluded.name, type=excluded.type, date=excluded.date, cover=excluded.cover, "
                    "appears_on=excluded.appears_on, last_listed_at=excluded.last_listed_at, misses=0",
                    (artist_id, r["id"], r.get("name"), r.get("type"), r.get("date"), r.get("cover"),
                     1 if r.get("appears_on") else 0, ts, ts))
            for rid in loaded:
                self.conn.execute("UPDATE releases SET misses=0 WHERE artist_id=? AND id=?", (artist_id, rid))
            for rid in missed:
                self.conn.execute("UPDATE releases SET misses=misses+1 WHERE artist_id=? AND id=?", (artist_id, rid))
            self.conn.execute("DELETE FROM releases WHERE artist_id=? AND misses>=3", (artist_id,))

    # ----------------------------------------------------------------- series
    def last_point(self, entity: str, metric: str) -> Optional[Dict[str, Any]]:
        return self.q1("SELECT ts, value, kind FROM series WHERE entity=? AND metric=? ORDER BY ts DESC LIMIT 1",
                       (entity, metric))

    def record(self, entity: str, metric: str, value: Optional[int], ts: Optional[int] = None
               ) -> Tuple[Optional[int], bool]:
        """Store ``value`` if it differs from the last one. Returns (previous, changed)."""
        if value is None:
            return None, False
        ts = ts or now()
        with self.lock:
            last = self.last_point(entity, metric)
            if last is None:
                self.x("INSERT OR REPLACE INTO series(entity, metric, ts, value, kind) VALUES(?,?,?,?, 'initial')",
                       (entity, metric, ts, int(value)))
                return None, False
            if last["value"] == int(value):
                return last["value"], False
            if ts <= last["ts"]:
                ts = last["ts"] + 1
            self.x("INSERT INTO series(entity, metric, ts, value, kind) VALUES(?,?,?,?, 'change')",
                   (entity, metric, ts, int(value)))
            return last["value"], True

    def record_bucketed(self, entity: str, metric: str, value: Optional[int], ts: int, bucket: int
                        ) -> Tuple[Optional[int], bool]:
        """Like ``record`` for numbers that change on every check (YouTube views): keeps at most one
        point per ``bucket`` seconds — the latest one — so history stays small."""
        if value is None:
            return None, False
        with self.lock:
            rows = self.q("SELECT ts, value, kind FROM series WHERE entity=? AND metric=? ORDER BY ts DESC LIMIT 2",
                          (entity, metric))
            if len(rows) == 2 and rows[0]["kind"] == "change" and rows[0]["ts"] // bucket == ts // bucket \
                    and ts > rows[0]["ts"]:
                if rows[0]["value"] == int(value):
                    return rows[0]["value"], False
                self.x("UPDATE series SET ts=?, value=? WHERE entity=? AND metric=? AND ts=?",
                       (ts, int(value), entity, metric, rows[0]["ts"]))
                return rows[0]["value"], True
        return self.record(entity, metric, value, ts)

    def points(self, entity: str, metric: str, since: int = 0) -> List[Tuple[int, int, str]]:
        rows = self.q("SELECT ts, value, kind FROM series WHERE entity=? AND metric=? AND ts>=? ORDER BY ts",
                      (entity, metric, since))
        return [(r["ts"], r["value"], r["kind"]) for r in rows]

    def backfill(self, entity: str, metric: str, rows: Iterable[Tuple[int, int]]) -> int:
        """Insert historical points older than anything we observed ourselves."""
        with self.lock:
            first = self.q1("SELECT MIN(ts) AS ts FROM series WHERE entity=? AND metric=? AND kind!='backfill'",
                            (entity, metric))
            limit = first["ts"] if first and first["ts"] else None
            n = 0
            for ts, value in rows:
                if limit is not None and ts >= limit:
                    continue
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO series(entity, metric, ts, value, kind) VALUES(?,?,?,?,'backfill')",
                    (entity, metric, int(ts), int(value)))
                n += cur.rowcount if cur.rowcount > 0 else 0
            return n

    def points_many(self, entities: Iterable[str], metric: str) -> Dict[str, List[Tuple[int, int, str]]]:
        ents = list(entities)
        out: Dict[str, List[Tuple[int, int, str]]] = {e: [] for e in ents}
        if not ents:
            return out
        for i in range(0, len(ents), 500):
            chunk = ents[i:i + 500]
            rows = self.q("SELECT entity, ts, value, kind FROM series WHERE metric=? AND entity IN (%s) ORDER BY ts"
                          % ",".join("?" * len(chunk)), [metric] + chunk)
            for r in rows:
                out[r["entity"]].append((r["ts"], r["value"], r["kind"]))
        return out

    # ----------------------------------------------------------------- tracks
    def track(self, track_id: str) -> Optional[Dict[str, Any]]:
        return self.q1("SELECT * FROM tracks WHERE id=?", (track_id,))

    def upsert_track(self, track_id: str, **fields) -> bool:
        """Returns True when the track is new."""
        fields = {k: v for k, v in fields.items() if k in TRACK_COLUMNS}
        for k in ("artists", "aliases"):
            if k in fields and not isinstance(fields[k], str) and fields[k] is not None:
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        with self.lock:
            if self.track(track_id) is None:
                cols = ["id", "added_at"] + list(fields)
                self.x("INSERT INTO tracks(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols))),
                       [track_id, now()] + list(fields.values()))
                return True
            if fields:
                self.x("UPDATE tracks SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                       list(fields.values()) + [track_id])
            return False

    def link_track(self, artist_id: str, track_id: str, role: Optional[str]) -> None:
        self.x("INSERT INTO artist_tracks(artist_id, track_id, role, active) VALUES(?,?,?,1) "
               "ON CONFLICT(artist_id, track_id) DO UPDATE SET role=excluded.role, active=1",
               (artist_id, track_id, role))

    def deactivate_missing(self, artist_id: str, keep: Iterable[str]) -> None:
        keep = list(keep)
        with self.lock:
            self.x("UPDATE artist_tracks SET active=0 WHERE artist_id=? AND track_id NOT IN (%s)"
                   % ",".join("?" * len(keep) or "''"), [artist_id] + keep)

    def artist_track_ids(self, artist_id: str) -> List[str]:
        return [r["track_id"] for r in self.q("SELECT track_id FROM artist_tracks WHERE artist_id=?", (artist_id,))]

    def tracks_of(self, artist_id: str) -> List[Dict[str, Any]]:
        return self.q(
            "SELECT t.*, at.role FROM tracks t JOIN artist_tracks at ON at.track_id=t.id "
            "WHERE at.artist_id=? AND at.active=1 ORDER BY t.playcount DESC", (artist_id,))

    def pinned_tracks(self) -> List[Dict[str, Any]]:
        return self.q("SELECT * FROM tracks WHERE pinned=1 ORDER BY added_at DESC")

    # ---------------------------------------------------------------- youtube
    def yt_video(self, vid: str) -> Optional[Dict[str, Any]]:
        return self.q1("SELECT * FROM yt_videos WHERE id=?", (vid,))

    def yt_videos(self, music_only: bool = False) -> List[Dict[str, Any]]:
        return self.q("SELECT * FROM yt_videos %s ORDER BY views DESC" % ("WHERE kind IS NOT NULL" if music_only else ""))

    def upsert_yt_video(self, vid: str, **fields) -> bool:
        """Returns True when the video is new."""
        fields = {k: v for k, v in fields.items() if k in YT_COLUMNS}
        with self.lock:
            if self.yt_video(vid) is None:
                cols = ["id", "added_at"] + list(fields)
                self.x("INSERT INTO yt_videos(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols))),
                       [vid, now()] + list(fields.values()))
                return True
            if fields:
                self.x("UPDATE yt_videos SET %s WHERE id=?" % ",".join("%s=?" % k for k in fields),
                       list(fields.values()) + [vid])
            return False

    # --------------------------------------------------------------- pictures
    def save_picture(self, pid: str, data: bytes) -> None:
        self.x("INSERT OR REPLACE INTO pictures(id, data) VALUES(?,?)", (pid, data))

    def pictures(self, prefix: str) -> List[Dict[str, Any]]:
        return self.q("SELECT id, data FROM pictures WHERE substr(id, 1, ?)=?", (len(prefix), prefix))

    def keep_pictures(self, prefix: str, ids: Iterable[str]) -> None:
        """Drop the pictures under ``prefix`` that nothing uses any more."""
        keep = set(ids)
        for r in self.q("SELECT id FROM pictures WHERE substr(id, 1, ?)=?", (len(prefix), prefix)):
            if r["id"] not in keep:
                self.x("DELETE FROM pictures WHERE id=?", (r["id"],))

    def set_top_tracks(self, artist_id: str, tracks: List[Dict[str, Any]], ts: int) -> None:
        """Remember an artist's current top 10 (used for the Vpop records boards)."""
        with self.lock:
            self.x("DELETE FROM top_tracks WHERE artist_id=?", (artist_id,))
            for pos, t in enumerate(tracks, 1):
                if not t.get("id"):
                    continue
                self.x("INSERT OR REPLACE INTO top_tracks(artist_id, track_id, pos) VALUES(?,?,?)",
                       (artist_id, t["id"], pos))
                if self.track(t["id"]) is None:
                    self.upsert_track(t["id"], name=t.get("name") or "", artists=t.get("artists") or [],
                                      cover=t.get("cover"), playcount=t.get("playcount"), last_checked_at=ts)
                else:
                    self.upsert_track(t["id"], playcount=t.get("playcount"), last_checked_at=ts)
                _prev, changed = self.record("t:" + t["id"], "plays", t.get("playcount"), ts)
                if changed:
                    self.upsert_track(t["id"], last_change_at=ts)

    def record_tracks(self) -> List[Dict[str, Any]]:
        """Songs considered for records: tracked catalogues + every artist's top 10."""
        return self.q("SELECT * FROM tracks WHERE id IN (SELECT track_id FROM top_tracks) "
                      "OR id IN (SELECT track_id FROM artist_tracks WHERE active=1)")

    def first_ts(self) -> Optional[int]:
        row = self.q1("SELECT MIN(ts) AS ts FROM series WHERE kind != 'backfill'")
        return row["ts"] if row else None

    # ----------------------------------------------------------------- alerts
    def add_alert(self, kind: str, level: str, title: str, body: str = "", dedupe: Optional[str] = None,
                  artist_id: Optional[str] = None, track_id: Optional[str] = None,
                  value: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self.lock:
            try:
                aid = self.x("INSERT INTO alerts(ts, kind, level, title, body, artist_id, track_id, value, dedupe) "
                             "VALUES(?,?,?,?,?,?,?,?,?)",
                             (now(), kind, level, title, body, artist_id, track_id, value, dedupe))
            except sqlite3.IntegrityError:
                return None
            return self.q1("SELECT * FROM alerts WHERE id=?", (aid,))

    def alerts(self, limit: int = 100) -> List[Dict[str, Any]]:
        return self.q("SELECT * FROM alerts ORDER BY ts DESC, id DESC LIMIT ?", (limit,))

    def unseen_alerts(self) -> int:
        row = self.q1("SELECT COUNT(*) AS n FROM alerts WHERE seen=0")
        return row["n"] if row else 0

    # --------------------------------------------------------------- viberate
    def save_viberate(self, ts: int, rows: List[Dict[str, Any]]) -> None:
        with self.tx():
            for r in rows:
                self.conn.execute(
                    "INSERT OR REPLACE INTO viberate(ts, rank, name, slug, image, genre, popularity, spotify_id) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (ts, r["rank"], r["name"], r.get("slug"), r.get("image"), r.get("genre"),
                     r.get("popularity"), r.get("spotify_id")))

    def latest_viberate(self) -> Tuple[Optional[int], List[Dict[str, Any]]]:
        row = self.q1("SELECT MAX(ts) AS ts FROM viberate")
        if not row or not row["ts"]:
            return None, []
        return row["ts"], self.q("SELECT * FROM viberate WHERE ts=? ORDER BY rank", (row["ts"],))
