from src.mcp.prompts.strategic_contexts import STRATEGIST_SYSTEM_PROMPT
from langchain_core.messages import SystemMessage, HumanMessage

class StrategistAgent:
    def __init__(self, model_client, mcp_server):
        self.model = model_client  # e.g., O1-preview or Claude 3 Opus
        self.mcp = mcp_server

    async def plan_macro_strategy(self):
        """
        Reads the predictive Shadow Map and updates the global waypoint
        and deception status.
        """
        # Read the 'True' predictive map from our internal MCP Resource
        shadow_map_data = self.mcp.shadow_map.read()
        current_deception = self.mcp.deception.current_strategy
        
        prompt = STRATEGIST_SYSTEM_PROMPT.format(
            predicted_arena_state=shadow_map_data,
            current_deception_status=current_deception
        )
        
        # Anthropic requires at least one user/assistant message (system-only fails with 400).
        response = await self.model.ainvoke(
            [
                SystemMessage(content=prompt),
                HumanMessage(
                    content="Apply the objectives to the shadow state above and respond in the required JSON format."
                ),
            ]
        )
        
        # Example logic: If the model suggests changing bait
        if "switch_to_aggressive" in response.content:
            self.mcp.deception.set_strategy("aggressive_bluff")
            
        return response.content