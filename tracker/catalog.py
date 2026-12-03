"""Turn raw Spotify releases/tracks into unique recordings and stream totals.

Spotify lists the same recording on several releases (single, album,
compilations). Those copies share one playcount, so tracks with the same title
and the same playcount are merged and counted once - exactly how fans sum an
artist's total Spotify streams. Versions with a slightly different title
("[feat. X]", "(Remix)", " - From …") but the very same count share it too.

While Spotify updates its counts (once a day, and in big catch-ups after pauses
such as Wrapped) one copy can briefly still show the previous count. Copies with
the same title and length whose counts are that close are the same recording too,
counted once with the newest (highest) count.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .util import norm_title

SAME_RECORDING_GAP = 0.03      # counts at most 3% apart (a day or two of streams)…
SAME_LENGTH_MS = 1500          # … and the same length (within 1.5 s)
UNKNOWN_LENGTH_GAP = 0.005     # length unknown: counts at most 0.5% apart
SHARED_COUNT_MIN = 10_000      # from this many plays an identical count means one shared count


def base_title(name: Optional[str]) -> str:
    """The title without what versions add to it: "(feat. X)", "[feat. X]", "(Remix)", " - From …", " - live piano ver."
    and punctuation. Spotify gives such linked versions one shared count; with an identical count they are one song."""
    full = norm_title(name)
    s = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", " ", full)
    s = re.split(r"\s+-\s+", s)[0]
    s = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()
    return s or full


def role_of(artist_id: str, track_artists: Sequence[dict]) -> Optional[str]:
    """'solo' | 'lead' | 'feature' for the artist on a track, or None if not credited."""
    ids = [a.get("id") for a in track_artists or []]
    if artist_id not in ids:
        return None
    if ids[0] == artist_id:
        return "solo" if len(ids) == 1 else "lead"
    return "feature"


def _same_recording(top: int, pc: int, kept: List[dict], entries: List[dict]) -> bool:
    """Is a copy counted ``pc`` the recording already counted ``top`` (the highest, newest count)?"""
    if pc <= 0 or top <= 0:
        return False
    lengths = [e["track"].get("duration_ms") for e in kept if e["track"].get("duration_ms")]
    other = [e["track"].get("duration_ms") for e in entries if e["track"].get("duration_ms")]
    if lengths and other:
        if not any(abs(a - b) <= SAME_LENGTH_MS for a in lengths for b in other):
            return False
        return top - pc <= top * SAME_RECORDING_GAP
    return top - pc <= top * UNKNOWN_LENGTH_GAP


def build_catalog(artist_id: str, releases: Iterable[Tuple[dict, List[dict]]],
                  known_ids: Iterable[str] = ()) -> Tuple[List[dict], Dict[str, int]]:
    """``releases`` is a list of ``(release_info, tracks)``.

    Returns ``(recordings, totals)``. The canonical id of a recording prefers an
    id we already track (keeps history continuous), then the earliest original
    release (single/album before compilations).
    """
    known = set(known_ids)
    groups: Dict[Tuple[str, int], List[dict]] = {}
    for rel, tracks in releases:
        for t in tracks:
            role = role_of(artist_id, t.get("artists") or [])
            if role is None or not t.get("id"):
                continue
            pc = t.get("playcount") or 0
            # Versions sharing one count ("Song" / "Song [feat. X]" / "Song - From …"): one song.
            title = base_title(t.get("name")) if pc >= SHARED_COUNT_MIN else norm_title(t.get("name"))
            groups.setdefault((title, pc), []).append(
                {"track": t, "release": rel, "role": role})

    # Copies read while Spotify was updating its counts: merged into the highest count.
    by_title: Dict[str, List[Tuple[int, List[dict]]]] = {}
    for (title, pc), entries in groups.items():
        by_title.setdefault(title, []).append((pc, entries))
    clusters: List[Tuple[int, List[dict]]] = []
    for items in by_title.values():
        kept: List[Tuple[int, List[dict]]] = []
        for pc, entries in sorted(items, key=lambda x: -x[0]):
            for top, members in kept:
                if _same_recording(top, pc, members, entries):
                    members.extend(entries)
                    break
            else:
                kept.append((pc, list(entries)))
        clusters.extend(kept)

    recordings = []
    for pc, entries in clusters:
        def rank(e):
            rel = e["release"]
            return (
                0 if e["track"]["id"] in known else 1,
                1 if rel.get("appears_on") else 0,
                rel.get("date") or "9999",
                e["track"]["id"],
            )

        best = min(entries, key=rank)
        t, rel = best["track"], best["release"]
        ids = sorted({e["track"]["id"] for e in entries})
        dates = [e["release"].get("date") for e in entries if e["release"].get("date")]
        recordings.append({
            "id": t["id"],
            "aliases": [i for i in ids if i != t["id"]],
            "name": t.get("name") or "",
            "playcount": pc,
            "artists": t.get("artists") or [],
            "role": best["role"],
            "duration_ms": t.get("duration_ms"),
            "album_id": rel.get("id"),
            "album_name": rel.get("name"),
            "album_type": rel.get("type"),
            "release_date": min(dates) if dates else None,
            "cover": rel.get("cover"),
        })
    recordings.sort(key=lambda r: (-(r["playcount"] or 0), r["name"]))
    return recordings, summarize(recordings)


def summarize(recordings: Iterable[dict]) -> Dict[str, int]:
    tot = {"total": 0, "lead": 0, "solo": 0, "feature": 0, "tracks": 0}
    for r in recordings:
        pc = r.get("playcount") or 0
        if pc <= 0:
            continue
        tot["total"] += pc
        tot["tracks"] += 1
        if r["role"] in ("solo", "lead"):
            tot["lead"] += pc
        if r["role"] == "solo":
            tot["solo"] += pc
        if r["role"] == "feature":
            tot["feature"] += pc
    return tot
