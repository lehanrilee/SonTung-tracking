"""Pure helpers: rival danger zones, milestones and growth estimates."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

DAY = 86400
ZONE_RANK = {"safe": 0, "potential": 1, "danger": 2, "overtaken": 3}
ZONE_LABEL = {
    "overtaken": "ĐÃ VƯỢT MẶT",
    "danger": "NGUY HIỂM",
    "potential": "TIỀM NĂNG NGUY HIỂM",
    "safe": "CHƯA CÓ VẤN ĐỀ",
}

Point = Tuple[int, int, str]  # (ts, value, kind) where kind is 'initial' | 'change'


def classify_gap(gap: Optional[int], danger_max: int, potential_max: int) -> Optional[str]:
    """gap = main artist streams - rival streams."""
    if gap is None:
        return None
    if gap < 0:
        return "overtaken"
    if gap <= danger_max:
        return "danger"
    if gap <= potential_max:
        return "potential"
    return "safe"


def crossed_milestones(prev: Optional[int], new: Optional[int], step: int) -> List[int]:
    """Multiples of ``step`` reached when a value moves from ``prev`` to ``new``."""
    if prev is None or new is None or step <= 0 or new <= prev:
        return []
    first = (prev // step + 1) * step
    return list(range(first, new + 1, step))


def next_milestone(value: int, step: int) -> int:
    return (value // step + 1) * step


def last_change(points: Sequence[Point]) -> Optional[Tuple[int, int, int]]:
    """(delta, ts, prev_ts) of the most recent change, or None.

    Spotify refreshes counts about once a day, so this is the latest daily gain.
    """
    if len(points) < 2 or points[-1][2] != "change":
        return None
    (t0, v0, _), (t1, v1, _) = points[-2], points[-1]
    return v1 - v0, t1, t0


def daily_rate(points: Sequence[Point], window_days: int = 7) -> Optional[float]:
    """Average streams/day from Spotify update events inside the window.

    Only 'change' points mark real Spotify refreshes; the very first observation
    can be taken at any time of day, so it is never used as a time anchor.
    """
    changes = [p for p in points if p[2] == "change"]
    if not changes:
        return None
    end = changes[-1][0]
    window = [p for p in changes if p[0] >= end - window_days * DAY]
    if len(window) >= 2 and window[-1][0] - window[0][0] >= DAY // 2:
        span = window[-1][0] - window[0][0]
        return (window[-1][1] - window[0][1]) / span * DAY
    # Single refresh known: its delta is (about) one day of streams.
    lc = last_change(points)
    if lc is None:
        return None
    delta, t1, t0 = lc
    days = max(1, round((t1 - t0) / DAY))
    return delta / days


def per_day_series(points: Sequence[Point]) -> List[Tuple[int, int]]:
    """Daily gains between consecutive Spotify refreshes (normalised to /day)."""
    out = []
    for (t0, v0, _), (t1, v1, k1) in zip(points, points[1:]):
        if k1 != "change":
            continue
        days = max(1, round((t1 - t0) / DAY))
        out.append((t1, int(round((v1 - v0) / days))))
    return out


def value_at(points: Sequence[Point], ts: int) -> Optional[int]:
    """Value known at time ``ts`` (last point at or before it)."""
    val = None
    for t, v, _ in points:
        if t <= ts:
            val = v
        else:
            break
    return val


def interpolate(points: Sequence[Point], ts: int) -> Optional[float]:
    """Value at ``ts`` for a counter that grows steadily (YouTube views), between two known points."""
    if not points or ts < points[0][0]:
        return None
    prev = points[0]
    for p in points:
        if p[0] >= ts:
            if p[0] == ts or p[0] == prev[0]:
                return float(p[1])
            return prev[1] + (p[1] - prev[1]) * (ts - prev[0]) / (p[0] - prev[0])
        prev = p
    return float(points[-1][1])


def gain_24h(points: Sequence[Point]) -> Tuple[Optional[int], int]:
    """(gain over the last 24 hours, seconds actually covered). Before a full day of history the
    gain since the first point is returned with the shorter span."""
    if len(points) < 2:
        return None, 0
    t1, v1 = points[-1][0], points[-1][1]
    start = max(points[0][0], t1 - DAY)
    v0 = interpolate(points, start)
    return int(round(v1 - v0)), t1 - start


def daily_channel_views(points: Sequence[Point], checked_at: Optional[int]) -> List[Dict]:
    """Actual last non-Shorts total per Vietnam date. Never spread a gap over missing days."""
    if not points:
        return []
    offset = 7 * 3600
    closes = {(ts + offset) // DAY: (ts, value) for ts, value, _ in points}
    start, initial, _ = points[0]
    first = (start + offset) // DAY
    last = (max(checked_at or 0, points[-1][0]) + offset) // DAY
    rows = []
    baseline, previous_gain = initial, None
    for day in range(first, last + 1):
        at, total = closes.get(day, (None, None))
        gain = total - baseline if total is not None and at != start and baseline is not None else None
        partial = day == first and (start + offset) % DAY != 0
        complete_gain = None if partial or day == last else gain
        diff = complete_gain - previous_gain if complete_gain is not None and previous_gain is not None else None
        rows.append({"date": (date(1970, 1, 1) + timedelta(days=day)).isoformat(),
                     "at": at, "total": total, "gain": gain, "diff": diff,
                     "partial": partial, "provisional": day == last})
        baseline, previous_gain = total, complete_gain
    return rows


def daily_gains(points: Sequence[Point], tz_offset: int = 7 * 3600) -> List[Tuple[int, int, bool]]:
    """(day start, gain, partial) per calendar day in Vietnam time for a growing counter.
    The first and the current day are partial (only part of the day was observed)."""
    if len(points) < 2:
        return []
    first, last = points[0][0], points[-1][0]
    day = (first + tz_offset) // DAY * DAY - tz_offset
    out = []
    while day <= last:
        start, end = max(day, first), min(day + DAY, last)
        if end > start:
            gain = interpolate(points, end) - interpolate(points, start)
            out.append((day, int(round(gain)), start > day or end < day + DAY))
        day += DAY
    return out


def eta_days(remaining: Optional[int], rate: Optional[float]) -> Optional[float]:
    if remaining is None:
        return None
    if remaining <= 0:
        return 0.0
    if not rate or rate <= 0:
        return None
    return remaining / rate


def overtake_days(gap: Optional[int], main_rate: Optional[float], rival_rate: Optional[float]) -> Optional[float]:
    """Days until a rival catches up if both keep their current pace."""
    if gap is None or gap <= 0 or main_rate is None or rival_rate is None:
        return None
    closing = rival_rate - main_rate
    if closing <= 0:
        return None
    return gap / closing


def milestone_times(points: Sequence[Point], start: int, marks: Sequence[int]) -> List[Dict]:
    """When a counter that started at ``start`` (a new MV's views) first reached each mark.

    The moment is interpolated between the samples just below and above the mark; ``within`` is
    their distance in seconds (60 while a release is sampled minute by minute); ``seen`` is the first
    sample at or above it. When the very first sample is already past the mark, only an upper bound is
    known (``upper``)."""
    pts = [p for p in points if p[1] is not None]
    out: List[Dict] = []
    for mark in marks:
        i = next((k for k, p in enumerate(pts) if p[1] >= mark), None)
        if i is None:
            break
        t1, v1 = pts[i][0], pts[i][1]
        if i == 0:
            at, within, upper = t1, None, True
        else:
            t0, v0 = pts[i - 1][0], pts[i - 1][1]
            at = int(t0 + (mark - v0) * (t1 - t0) / (v1 - v0)) if v1 > v0 else t1
            within, upper = t1 - t0, False
        out.append({"mark": mark, "at": at, "after": max(0, at - start), "within": within, "upper": upper,
                    "seen": t1})
    return out


def chart_first_week(days: Sequence[Sequence], release: int, tz_offset: int = 7 * 3600) -> Optional[Dict]:
    """A new song's first 7 days on a daily chart: the 7 chart days from the release day (Vietnam time).

    ``days``: [["YYYY-MM-DD", rank, streams], ...] (kworb's copy of Spotify's daily chart). Returns the
    streams of those days added up, the Peak 24h (the day with the most streams) and the best rank (the
    first day it was reached), or None before the song charts."""
    from datetime import datetime, timedelta, timezone
    first = datetime.fromtimestamp(release + tz_offset, timezone.utc).date()
    span = (first.isoformat(), (first + timedelta(days=6)).isoformat())
    rows = sorted((d for d in days if d and span[0] <= d[0] <= span[1] and d[1]), key=lambda d: d[0])
    if not rows:
        return None
    row = lambda d: {"date": d[0], "pos": d[1], "streams": d[2]}
    peak = max(rows, key=lambda d: (d[2] or 0, -rows.index(d)))
    best = min(rows, key=lambda d: (d[1], d[0]))
    return {"from": span[0], "to": span[1], "days": len(rows), "last": rows[-1][0],
            "streams": sum(d[2] or 0 for d in rows), "peak": row(peak), "best": row(best)}
