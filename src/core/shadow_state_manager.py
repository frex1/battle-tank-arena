import numpy as np
from typing import Dict, List, Optional
from src.core.kalman_filter import TankKalmanFilter
from src.core.vector_db import ArenaVectorDB
from src.utils.math_helpers import predict_intercept
import time

class ShadowStateManager:
    def __init__(self, dt: float = 0.1):
        self.db = ArenaVectorDB()
        self.last_update = 0.0
        self.filters: Dict[str, TankKalmanFilter] = {}
        self.dt = dt
        self.projectiles: Dict[str, dict] = {} 

    def update_arena(self, raw_entities: List[dict]):
            """Processes raw JSON with production-grade key tolerance."""
            active_ids = []
            self.last_update = time.time()
            
            for entity in raw_entities:
                # 1. SURGICAL FIX: Robust ID extraction
                eid = entity.get('id') or entity.get('uid') or entity.get('name')
                if not eid:
                    continue
                
                # 2. SURGICAL FIX: Robust Position extraction
                # Handles {'x': 0, 'y': 0} OR {'position': {'x': 0, 'y': 0}}
                x = entity.get('x')
                y = entity.get('y')
                
                if x is None or y is None:
                    pos_obj = entity.get('position', {})
                    x = pos_obj.get('x', entity.get('pos_x'))
                    y = pos_obj.get('y', entity.get('pos_y'))

                if x is None or y is None:
                    continue # Skip entities with no valid coordinates

                active_ids.append(eid)
                pos = np.array([float(x), float(y)])
                
                # Initialize filter if new entity appears
                if eid not in self.filters:
                    self.filters[eid] = TankKalmanFilter(dt=self.dt)
                    self.filters[eid].x[:2] = pos
                
                self.filters[eid].update(pos)
                
                predicted_state = self.filters[eid].predict()
                self.db.upsert_tank(eid, predicted_state, entity.get('metadata', {}))
            
            self.db.clear_stale_data(active_ids)
            self.filters = {eid: f for eid, f in self.filters.items() if eid in active_ids}

    def get_firing_solution(self, my_id: str, target_id: str, bullet_speed: float) -> Optional[np.ndarray]:
        """Calculates where to fire to hit a moving target based on the Shadow State."""
        if my_id not in self.filters or target_id not in self.filters:
            return None
            
        my_pos, _ = self.filters[my_id].get_estimate()
        target_pos, target_vel = self.filters[target_id].get_estimate()
        
        return predict_intercept(target_pos, target_vel, my_pos, bullet_speed)
    

    def get_nearest_enemies(self, my_id: str = None, k: int = 2) -> List[dict]:
        """
        Queries the internal Vector DB for the closest enemy tanks 
        based on the latest Kalman-predicted positions.
        """
        # Fallback to a default if the ID isn't provided (e.g., during testing)
        source_id = my_id or next(iter(self.filters.keys()), "player_1")
        
        if source_id not in self.filters:
            return []

        my_pos, _ = self.filters[source_id].get_estimate()
        
        # Query the spatial database
        return self.db.find_nearest_enemies(
            my_pos=my_pos,
            my_team="BLUE", # This should ideally come from your .env
            k=k
        )