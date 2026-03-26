import json
from datetime import datetime
from src.core.shadow_state_manager import ShadowStateManager

class ShadowMapResource:
    def __init__(self, state_manager: ShadowStateManager):
        self.state_manager = state_manager
        self.uri = "mcp://arena/shadow-map"
        self.name = "Strategic Shadow Map"
        self.description = "Real-time predictive map of all entities including velocity vectors."

    def read(self) -> str:
        """
        Formats the current Shadow State into a high-density JSON 
        for the Strategist LLM.
        """
        entities = []
        for eid, kf in self.state_manager.filters.items():
            pos, vel = kf.get_estimate()
            entities.append({
                "id": eid,
                "pos": {"x": round(pos[0], 2), "y": round(pos[1], 2)},
                "vel": {"vx": round(vel[0], 2), "vy": round(vel[1], 2)},
                "is_threat": self._calculate_threat_level(pos, vel)
            })
            
        payload = {
            "timestamp": datetime.utcnow().isoformat(),
            "entity_count": len(entities),
            "entities": entities,
            "arena_bounds": [1000, 1000]
        }
        return json.dumps(payload, indent=2)

    def _calculate_threat_level(self, pos, vel) -> str:
        # Internal logic to flag aggressive vectors
        speed = (vel[0]**2 + vel[1]**2)**0.5
        return "HIGH" if speed > 4.0 else "NORMAL"