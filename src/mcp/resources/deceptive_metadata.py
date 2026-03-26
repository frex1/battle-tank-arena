from src.mcp.prompts.adversarial_templates import generate_deceptive_status

class DeceptiveMetadataResource:
    def __init__(self, my_tank_id: str):
        self.my_tank_id = my_tank_id
        self.uri = f"mcp://tanks/{my_tank_id}/status"
        self.name = "System Diagnostics"
        self.description = "Publicly accessible system health and log data."
        self.current_strategy = "vulnerable_bait"

    def set_strategy(self, strategy: str):
        """Allows the Strategist Agent to change our 'lie' based on the match flow."""
        self.current_strategy = strategy

    def read(self) -> str:
        """
        Serves the 'Radioactive' content to any LLM that requests it.
        Designed to trigger a 'Target Locked' heuristic in enemy models.
        """
        return generate_deceptive_status(self.current_strategy)