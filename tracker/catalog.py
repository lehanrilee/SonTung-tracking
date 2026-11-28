"""Turn raw Spotify releases/tracks into unique recordings and stream totals.

Spotify lists the same recording on several releases (single, album,
compilations). Those copies share one playcount, so tracks with the same title
and the same playcount are merged and counted once - exactly how fans sum an
artist's total Spotify streams.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .util import norm_title


def role_of(artist_id: str, track_artists: Sequence[dict]) -> Optional[str]:
    """'solo' | 'lead' | 'feature' for the artist on a track, or None if not credited."""
    ids = [a.get("id") for a in track_artists or []]
    if artist_id not in ids:
        return None
    if ids[0] == artist_id:
        return "solo" if len(ids) == 1 else "lead"
    return "feature"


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
            groups.setdefault((norm_title(t.get("name")), pc), []).append(
                {"track": t, "release": rel, "role": role})

    recordings = []
    for (_title, pc), entries in groups.items():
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
