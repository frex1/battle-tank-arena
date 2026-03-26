import numpy as np
from src.core.tick_sync_engine import TickSyncEngine

class NavigationTools:
    def __init__(self, sync_engine: TickSyncEngine):
        self.sync_engine = sync_engine

    async def move_to_waypoint(self, current_pos: np.ndarray, target_pos: np.ndarray):
        """Calculates the vector and moves the tank toward a strategist-defined point."""
        direction = target_pos - current_pos
        distance = np.linalg.norm(direction)
        
        if distance < 1.0:
            return "Arrived at waypoint."

        # Wait for the optimal server window before sending
        await self.sync_engine.wait_for_optimal_window()
        
        # This would call the actual Arena API via httpx
        return f"Moving toward {target_pos} with distance {distance:.2f}"

    def rotate_turret_to_angle(self, angle: float):
        """Snaps the turret to a specific global bearing."""
        return f"Turret rotating to {angle} degrees."