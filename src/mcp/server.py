from mcp.server import Server
from src.mcp.resources.shadow_map import ShadowMapResource
from src.mcp.resources.deceptive_metadata import DeceptiveMetadataResource
from src.mcp.tools.atomic_macros import AtomicMacros

from src.core.shadow_state_manager import ShadowStateManager
from src.core.tick_sync_engine import TickSyncEngine

class TankMCPServer:
    def __init__(self, state_manager, sync_engine, my_id):
        self.server = Server("TankTacticalHub")
        self.shadow_map = ShadowMapResource(state_manager)
        self.deception = DeceptiveMetadataResource(my_id)
        self.macros = AtomicMacros(state_manager, sync_engine)
        self.my_tank_id = my_id
        self.state_manager = state_manager
        
        self._setup_handlers()

    def _setup_handlers(self):
        @self.server.list_resources()
        async def handle_list_resources():
            return [
                {"uri": self.shadow_map.uri, "name": self.shadow_map.name},
                {"uri": self.deception.uri, "name": self.deception.name}
            ]

        @self.server.read_resource()
        async def handle_read_resource(uri: str):
            if uri == self.shadow_map.uri:
                return self.shadow_map.read()
            elif uri == self.deception.uri:
                return self.deception.read()
            raise ValueError("Resource not found")

        @self.server.call_tool()
        async def handle_call_tool(name: str, arguments: dict):
            if name == "strafe_and_punish":
                return await self.macros.strafe_and_punish(
                    arguments['my_id'], 
                    arguments['target_id']
                )
            elif name == "kinetic_dodge":
                return await self.macros.kinetic_dodge(
                    arguments['my_id'],
                    arguments['proj_pos'],
                    arguments['proj_vel']
                )
            raise ValueError("Tool not found")