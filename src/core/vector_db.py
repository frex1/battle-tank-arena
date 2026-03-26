import numpy as np
from typing import Dict, List, Optional

class ArenaVectorDB:
    def __init__(self):
        # Maps tank_id to its history of state vectors [x, y, vx, vy]
        self.registry: Dict[str, np.ndarray] = {}
        # Metadata for quick filtering (e.g., team_id, health)
        self.metadata: Dict[str, dict] = {}

    def upsert_tank(self, tank_id: str, state: np.ndarray, meta: dict):
        """Stores the latest state vector for a tank."""
        self.registry[tank_id] = state
        self.metadata[tank_id] = meta

    def get_all_positions(self) -> np.ndarray:
        """Returns an (N, 2) array of all tank positions for vectorized math."""
        if not self.registry:
            return np.empty((0, 2))
        return np.array([state[:2] for state in self.registry.values()])

    def find_nearest_enemies(self, my_pos: np.ndarray, my_team: str, k: int = 3) -> List[str]:
            """Finds IDs of the K closest tanks not on my team."""
            # Filter for enemies based on metadata
            enemies = [tid for tid, m in self.metadata.items() if m.get('team') != my_team]
            if not enemies:
                return []
                
            # Ensure my_pos is a numpy array for vectorized subtraction
            my_pos_arr = np.array(my_pos)[:2]
            
            enemy_positions = np.array([self.registry[tid][:2] for tid in enemies])
            
            # Calculate Euclidean distances in one shot
            distances = np.linalg.norm(enemy_positions - my_pos_arr, axis=1)
            
            # Get IDs of the k-nearest
            nearest_indices = np.argsort(distances)[:k]
            return [enemies[i] for i in nearest_indices]

    def clear_stale_data(self, active_ids: List[str]):
        """Removes tanks that are no longer in the arena."""
        self.registry = {tid: s for tid, s in self.registry.items() if tid in active_ids}
        self.metadata = {tid: m for tid, m in self.metadata.items() if tid in active_ids}