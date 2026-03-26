import math
import numpy as np
from typing import Optional

from src.core.shadow_state_manager import ShadowStateManager
from src.core.tick_sync_engine import TickSyncEngine
from src.mcp.tactics.elite_combat import (
    best_intercept_square,
    pick_best_fire_direction,
    rank_enemies_elite,
    tanks_by_name,
)
from src.utils.math_helpers import get_distance, normalize_vector
from dotenv import load_dotenv
import os

load_dotenv(override=True)

# Compass rose ordered by angle (East = 0°, clockwise for grid where row increases southward)
_COMPASS = ['E', 'SE', 'S', 'SW', 'W', 'NW', 'N', 'NE']


def _vec_to_compass(dx: float, dy: float) -> str | None:
    """Convert a (dx, dy) delta into the nearest compass direction string."""
    if abs(dx) < 0.5 and abs(dy) < 0.5:
        return None  # Already at destination
    angle = (math.degrees(math.atan2(dy, dx)) + 360) % 360  # 0–360, East = 0°
    return _COMPASS[round(angle / 45) % 8]


class AtomicMacros:
    def __init__(self, state_manager: ShadowStateManager, sync_engine: TickSyncEngine):
        self.state_manager = state_manager
        self.sync_engine = sync_engine
        self.adapter = None  # Injected by the orchestrator after creation

    async def execute_waypoint(self, x: float, y: float, my_id: str = None):
        """
        Full turn executor for the turn-based arena.

        Elite turn plan:
          1–2. Fire guaranteed hits on the best victim (finish wounded, then leaders),
               tie-breaking rotations to save free spins when possible.
          3. Move along an intercept that priorities mutual threats, then execution,
             then score — see `elite_combat.rank_enemies_elite`.
        """
        if self.adapter is None:
            print("⚠️ [MACROS] No adapter attached — cannot send commands")
            return {"status": "error", "reason": "adapter not set"}

        my_id = my_id or self.adapter.tank_id or os.getenv("MY_TANK_ID", "MapleLeaf")

        # Fetch the authoritative valid-actions snapshot for this turn
        valid = await self.adapter.call_tool("get_valid_actions", {})
        if not valid or "error" in valid:
            print(f"⚠️ [MACROS] get_valid_actions failed: {valid}")
            return {"status": "no valid actions"}

        my_tank        = valid.get("myTank") or {}
        current_dir    = my_tank.get("direction", "N")
        valid_rotations = set(valid.get("validRotations") or [])

        die1 = valid.get("die1") or {}
        die2 = valid.get("die2") or {}

        # Build guaranteed-hit shot maps {direction: target_name}
        shots_d1 = {d: t for d, t in (die1.get("validShots") or {}).items() if t}
        shots_d2 = {d: t for d, t in (die2.get("validShots") or {}).items() if t}

        name_to_tank: dict[str, dict] = {}
        if self.adapter:
            name_to_tank = tanks_by_name(
                self.adapter.game_state.get("tanks") or {}, exclude=my_id
            )

        # Build valid move sets (may be list or dict)
        def _move_dirs(raw) -> set:
            if isinstance(raw, dict):
                return set(raw.keys())
            return set(raw or [])

        moves_d1 = _move_dirs(die1.get("validMoves"))
        moves_d2 = _move_dirs(die2.get("validMoves"))

        die1_used = False
        die2_used = False

        # --- Priority 1: fire die 1 if a guaranteed target exists ---
        if shots_d1:
            fire_dir = pick_best_fire_direction(
                shots_d1, name_to_tank, current_dir, valid_rotations
            ) or next(iter(shots_d1))
            if fire_dir != current_dir and fire_dir in valid_rotations:
                await self.adapter.call_tool("rotate", {"direction": fire_dir})
                current_dir = fire_dir
            result = await self.adapter.call_tool("fire", {"die": 1})
            print(f"🔥 [MACROS] fire(die=1) → {shots_d1[fire_dir]}: {result}")
            die1_used = True

        # --- Priority 2: fire die 2 if a guaranteed target exists ---
        if shots_d2:
            fire_dir = pick_best_fire_direction(
                shots_d2, name_to_tank, current_dir, valid_rotations
            ) or next(iter(shots_d2))
            if fire_dir != current_dir and fire_dir in valid_rotations:
                await self.adapter.call_tool("rotate", {"direction": fire_dir})
                current_dir = fire_dir
            result = await self.adapter.call_tool("fire", {"die": 2})
            print(f"🔥 [MACROS] fire(die=2) → {shots_d2[fire_dir]}: {result}")
            die2_used = True

        # --- Priority 3: move toward intercept square with remaining dice ---
        if not die1_used or not die2_used:
            # Use the authoritative position from get_valid_actions (most accurate in-turn),
            # fall back to the Kalman filter estimate, then fall back to game_state.
            my_x = my_tank.get("x")
            my_y = my_tank.get("y")
            if my_x is None and my_id in self.state_manager.filters:
                my_pos, _ = self.state_manager.filters[my_id].get_estimate()
                my_x, my_y = my_pos[0], my_pos[1]
            elif my_x is None and self.adapter:
                tanks = self.adapter.game_state.get("tanks", {})
                for tid, t in tanks.items():
                    if t.get("name") == my_id:
                        my_x, my_y = t.get("x", 0), t.get("y", 0)
                        break
            my_x = int(my_x or 0)
            my_y = int(my_y or 0)

            # Override LLM waypoint with the geometrically optimal intercept square
            # so we always move onto a row/col/diagonal that yields a guaranteed shot.
            if self.adapter:
                tanks = self.adapter.game_state.get("tanks", {})
                enemies = [t for t in tanks.values() if t.get("name") != my_id]
                ranked = rank_enemies_elite(enemies, my_x, my_y)
                ix, iy = best_intercept_square(my_x, my_y, ranked)
            else:
                ix, iy = int(x), int(y)

            # If already at intercept square, trust LLM waypoint (move toward enemy)
            if ix == my_x and iy == my_y:
                ix, iy = int(x), int(y)

            dx = float(ix) - my_x
            dy = float(iy) - my_y
            print(f"🧭 [MACROS] Intercept target: ({ix}, {iy}) from ({my_x}, {my_y})")

            move_dir = _vec_to_compass(dx, dy)
            if move_dir and move_dir != current_dir and move_dir in valid_rotations:
                await self.adapter.call_tool("rotate", {"direction": move_dir})
                current_dir = move_dir

            if not die1_used and (not moves_d1 or current_dir in moves_d1):
                result = await self.adapter.call_tool("move", {"die": 1})
                print(f"🚗 [MACROS] move(die=1): {result}")
                die1_used = True

            if not die2_used and (not moves_d2 or current_dir in moves_d2):
                result = await self.adapter.call_tool("move", {"die": 2})
                print(f"🚗 [MACROS] move(die=2): {result}")
                die2_used = True

        print(f"✅ [MACROS] Turn complete — die1_used={die1_used}, die2_used={die2_used}")
        return {"status": "turn_complete", "die1_used": die1_used, "die2_used": die2_used}

    async def strafe_and_punish(self, my_id: str, target_id: str):
        """
        THE SMART TRICK:
        1. Predict target position 2 ticks ahead.
        2. Calculate perpendicular 'strafe' vector to dodge incoming fire.
        3. Execute move + fire in one synchronized burst.
        """
        my_pos, _ = self.state_manager.filters[my_id].get_estimate()
        target_pos, target_vel = self.state_manager.filters[target_id].get_estimate()

        # 1. Prediction (2 ticks ahead)
        intercept_pos = self.state_manager.get_firing_solution(my_id, target_id, bullet_speed=15.0)

        if intercept_pos is None:
            return "Target unreachable for firing solution."

        # 2. Perpendicular Strafe Logic
        to_target = normalize_vector(target_pos - my_pos)
        strafe_vec = np.array([-to_target[1], to_target[0]]) * 5.0  # Perpendicular

        # 3. Execution
        await self.sync_engine.wait_for_optimal_window()

        return {
            "action": "COMPOUND_STRIKE",
            "move_to": (my_pos + strafe_vec).tolist(),
            "fire_at": intercept_pos.tolist(),
            "status": "Strafing perpendicular to target while firing at intercept.",
        }

    async def kinetic_dodge(self, my_id: str, projectile_pos: np.ndarray, projectile_vel: np.ndarray):
        """Calculates the smallest possible move to exit a projectile's path."""
        my_pos, _ = self.state_manager.filters[my_id].get_estimate()

        # Find the point on the projectile line closest to us
        line_vec = normalize_vector(projectile_vel)
        relative_pos = my_pos - projectile_pos
        projection = np.dot(relative_pos, line_vec) * line_vec
        closest_point_on_path = projectile_pos + projection

        # Move away from that point
        escape_vec = normalize_vector(my_pos - closest_point_on_path) * 3.0

        await self.sync_engine.wait_for_optimal_window()
        return f"Dodge executed toward {my_pos + escape_vec}"