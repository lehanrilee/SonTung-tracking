"""Pure helpers: rival danger zones, milestones and growth estimates."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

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
