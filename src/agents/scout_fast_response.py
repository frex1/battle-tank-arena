import json
import re
from langchain_core.messages import SystemMessage, HumanMessage
from src.mcp.prompts.strategic_contexts import SCOUT_SYSTEM_PROMPT

class ScoutAgent:
    def __init__(self, model_client, mcp_server):
        self.model = model_client
        self.mcp = mcp_server

    async def react(self, game_state: dict = None, my_id: str = None):
        """
        Decides the best target waypoint for this turn.

        game_state — the latest snapshot from adapter.game_state (passed in by
                     the orchestrator so the scout doesn't need the adapter directly).
        """
        target_id = my_id or self.mcp.my_tank_id   # "mapple-leaf"

        # --- Extract info from live game state ---
        my_position   = "unknown"
        my_direction  = "?"
        my_score      = "?"
        enemies_lines = []

        if game_state and game_state.get("tanks"):
            tanks = game_state["tanks"]  # dict: internal_id → tank_obj
            enemy_tanks = []
            for tid, tank in tanks.items():
                if tank.get("name") == target_id:
                    my_position  = f"({tank.get('x', 0)}, {tank.get('y', 0)})"
                    my_direction = tank.get("direction", "?")
                    my_score     = tank.get("score", "?")
                else:
                    enemy_tanks.append(tank)

            # Prioritise highest-score enemies — beat the leader first
            enemy_tanks.sort(key=lambda t: t.get("score", 0), reverse=True)
            for tank in enemy_tanks:
                enemies_lines.append(
                    f"{tank['name']} at ({tank.get('x',0)}, {tank.get('y',0)}) "
                    f"dir={tank.get('direction','?')} score={tank.get('score','?')}"
                )

        enemies_str = "\n".join(enemies_lines) if enemies_lines else "No enemies detected"
        print(f"📡 [SCOUT] Enemies: {enemies_str[:120]}")

        # --- Invoke the LLM ---
        prompt = SCOUT_SYSTEM_PROMPT.format(
            my_position=my_position,
            my_direction=my_direction,
            my_score=my_score,
            enemies=enemies_str,
        )

        response = await self.model.ainvoke([
            SystemMessage(content=prompt),
            HumanMessage(content="Choose your target waypoint.")
        ])

        # --- Parse tool call (tool_calls or markdown JSON fallback) ---
        final_actions = getattr(response, 'tool_calls', [])

        if not final_actions and "```json" in response.content:
            try:
                match = re.search(r"```json\s*(.*?)\s*```", response.content, re.DOTALL)
                if match:
                    data = json.loads(match.group(1))
                    final_actions = [{
                        "name": data.get("function") or data.get("action"),
                        "args": data.get("parameters") or data.get("args") or {}
                    }]
            except Exception as e:
                print(f"⚠️ [SCOUT] Failed to parse Markdown JSON: {e}")

        if response.content and not final_actions:
            print(f"💭 [SCOUT-THINK] {response.content[:120]}...")

        for tool in final_actions:
            print(f"🎯 [SCOUT-ACTION] Intent: {tool.get('name')} | Args: {tool.get('args')}")

        return final_actions