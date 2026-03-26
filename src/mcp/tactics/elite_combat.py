"""
Multi-opponent combat brain for turn-based grid arena.

Priorities (tunable): finish wounded tanks, deny angles to mutual threats,
pressure score leaders, minimise pointless cross-map chases.
"""
from __future__ import annotations

from typing import Any

_COMPASS = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]


def shared_aim_line(mx: int, my: int, ex: int, ey: int) -> bool:
    """True if a tank at (mx,my) shares a row, column, or diagonal with (ex,ey)."""
    return mx == ex or my == ey or abs(mx - ex) == abs(my - ey)


def _turn_steps(current: str, target: str) -> int:
    if current not in _COMPASS or target not in _COMPASS:
        return 8
    i, j = _COMPASS.index(current), _COMPASS.index(target)
    return min((i - j) % 8, (j - i) % 8)


def _tank_value_for_shot(tank: dict[str, Any]) -> float:
    """Higher = better candidate when we already have a guaranteed hit."""
    if not tank or tank.get("inactive"):
        return -1e6
    hits = float(tank.get("hitsTaken") or 0)
    score = float(tank.get("score") or 0)
    # Finish wounded first; then remove high-score threats.
    return hits * 1_000.0 + score * 25.0


def _tank_value_for_focus(tank: dict[str, Any], mx: int, my: int) -> float:
    """Who to close on / build intercept geometry against."""
    if not tank or tank.get("inactive"):
        return -1e9
    ex = int(tank.get("x", 0))
    ey = int(tank.get("y", 0))
    dist = abs(ex - mx) + abs(ey - my)
    hits = float(tank.get("hitsTaken") or 0)
    score = float(tank.get("score") or 0)
    aligned = shared_aim_line(mx, my, ex, ey)
    # Mutual line-of-fire is existential — resolve or break it urgently.
    threat = 180.0 + score * 18.0 if aligned else 0.0
    execution = hits * 95.0
    snowball = score * 38.0
    proximity = -dist * 0.65
    return threat + execution + snowball + proximity


def rank_enemies_elite(enemies: list[dict[str, Any]], mx: int, my: int) -> list[dict[str, Any]]:
    return sorted(enemies, key=lambda e: _tank_value_for_focus(e, mx, my), reverse=True)


def tanks_by_name(tanks: dict[str, Any], exclude: str | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for t in tanks.values():
        n = t.get("name")
        if n and n != exclude:
            out[str(n)] = t
    return out


def pick_best_fire_direction(
    shots: dict[str, str],
    name_to_tank: dict[str, dict[str, Any]],
    current_dir: str,
    valid_rotations: set[str],
) -> str | None:
    """
    Choose firing bearing: best victim by damage/score, tie-break by rotation cost.
    """
    if not shots:
        return None
    ranked: list[tuple[float, int, str, str]] = []
    for direction, victim_name in shots.items():
        victim = name_to_tank.get(victim_name) or {}
        pri = _tank_value_for_shot(victim)
        rot = 0 if direction == current_dir else _turn_steps(current_dir, direction)
        ranked.append((pri, rot, direction, victim_name))
    ranked.sort(key=lambda r: (-r[0], r[1]))
    for pri, rot, direction, victim_name in ranked:
        if direction == current_dir or direction in valid_rotations:
            return direction
    return ranked[0][2]


def best_intercept_square(mx: int, my: int, ranked_enemies: list[dict[str, Any]]) -> tuple[int, int]:
    """
    Nearest grid cell that shares row/col/diagonal with the highest-priority enemy
    (pre-ranked). Falls back to rushing that enemy's cell.
    """
    if not ranked_enemies:
        return mx, my
    best_sq: tuple[int, int] | None = None
    best_dist = float("inf")
    for enemy in ranked_enemies:
        ex, ey = int(enemy.get("x", 0)), int(enemy.get("y", 0))
        candidates = [
            (ex, my),
            (mx, ey),
        ]
        for sign_x in (1, -1):
            for sign_y in (1, -1):
                steps = max(abs(ex - mx), abs(ey - my))
                for k in range(steps + 1):
                    cx = ex + sign_x * k
                    cy = ey + sign_y * k
                    if abs(cx - ex) == abs(cy - ey):
                        candidates.append((cx, cy))
        for cx, cy in candidates:
            d = abs(cx - mx) + abs(cy - my)
            if d < best_dist:
                best_dist = d
                best_sq = (cx, cy)
        if best_sq is not None:
            break
    if best_sq:
        return best_sq
    e0 = ranked_enemies[0]
    return int(e0.get("x", mx)), int(e0.get("y", my))
