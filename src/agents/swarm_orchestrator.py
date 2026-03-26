from __future__ import annotations
import asyncio
import os
import time
from typing import TYPE_CHECKING
from dotenv import load_dotenv

# Import your core classes
from src.agents.scout_fast_response import ScoutAgent
from src.agents.strategist_long_range import StrategistAgent
from src.mcp.tactics.elite_combat import rank_enemies_elite

load_dotenv(override=True)


class SwarmOrchestrator:
    def __init__(self, scout: ScoutAgent, strategist: StrategistAgent, adapter):
        self.scout = scout
        self.strategist = strategist
        self.adapter = adapter
        self.running = True
        self.mcp_hub = None  # Placeholder for dynamic injection

    async def run_tactical_loop(self):
        print("⚡ [TACTICAL] Reflex loop engaged.")
        _last_turn_idle_log = 0.0
        while self.running:
            try:
                # Only act when the game is running AND it is our turn
                if not self.adapter.is_my_turn():
                    now = time.time()
                    if now - _last_turn_idle_log >= 15.0:
                        _last_turn_idle_log = now
                        if self.adapter.game_state.get("status") == "running":
                            snap = self.adapter.my_tank_snapshot()
                            tanks = self.adapter.game_state.get("tanks") or {}
                            if snap and snap.get("inactive"):
                                print(
                                    "⚠️ [TACTICAL] Tank is inactive — the arena skips your turns until "
                                    "this tank is active again (reconnect or start a fresh match)."
                                )
                            elif tanks and self.adapter.tank_id and snap is None:
                                names = [t.get("name", "?") for t in tanks.values()]
                                rid = getattr(self.adapter, "_registered_internal_id", None)
                                if rid and rid not in tanks:
                                    print(
                                        f"⚠️ [TACTICAL] This session's registered id '{rid}' is not in the "
                                        f"current match (players: {names}). Re-register from the lobby before "
                                        "RUNNING, or set MY_TANK_ID to your tank name in this game."
                                    )
                                else:
                                    print(
                                        f"⚠️ [TACTICAL] No tank named '{self.adapter.tank_id}' in game_state "
                                        f"(players: {names}). Align MY_TANK_ID with the arena registration name."
                                    )
                    await asyncio.sleep(0.3)
                    continue

                # --- Elite deterministic path: no LLM on the hot turn loop ---
                game_state = self.adapter.game_state
                tanks = game_state.get("tanks", {})
                my_id = self.adapter.tank_id or "MapleLeaf"
                me = next(
                    (t for t in tanks.values() if t.get("name") == my_id),
                    None,
                )
                mx = int(me.get("x", 0)) if me else 0
                my_y = int(me.get("y", 0)) if me else 0
                enemies = [t for t in tanks.values() if t.get("name") != my_id]
                ranked = rank_enemies_elite(enemies, mx, my_y)
                if ranked:
                    target = ranked[0]
                    tx, ty = target.get("x", 0), target.get("y", 0)
                    print(
                        f"🎯 [TACTICAL] Elite focus '{target.get('name')}' at ({tx},{ty}) "
                        f"score={target.get('score', '?')} hits={target.get('hitsTaken', '?')}"
                    )
                else:
                    tx, ty = 0, 0
                    print("🎯 [TACTICAL] No enemies visible — holding position")

                if self.mcp_hub:
                    await self.mcp_hub.macros.execute_waypoint(tx, ty)
                else:
                    print("⚠️ [SYSTEM] mcp_hub not attached!")

            except Exception as e:
                print(f"⚠️ [TACTICAL] Loop skipped a beat: {e}")

            await asyncio.sleep(0.1)

    async def run_strategic_loop(self):
        while self.running:
            try:
                # Don't burn LLM tokens while the game hasn't started
                if self.adapter.game_state.get("status") != "running":
                    await asyncio.sleep(2.0)
                    continue
                print("🧠 [STRATEGY] Re-evaluating Arena Shadow Map...")
                await self.strategist.plan_macro_strategy()
                print("✅ [STRATEGY] Macro plan refresh complete.")
            except Exception as e:
                print(f"⚠️ [STRATEGY] Re-evaluation failed: {e}")
            await asyncio.sleep(10.0)

    async def start(self):
        print("🚀 [SYSTEM] Swarm Orchestrator initialized.")
        url = getattr(self.adapter, 'base_url', os.getenv("ARENA_URL"))
        print(f"📡 [CONN] Connecting to Arena at {url}...")

        # Registration now happens inside adapter.connect_to_stream().
        # The bootstrap pre-move is no longer needed.

        try:
            # Use return_exceptions=False so we see exactly which task fails
            await asyncio.gather(
                self.adapter.connect_to_stream(),
                self.run_tactical_loop(),
                self.run_strategic_loop()
            )
        except Exception as e:
            print(f"❌ [CRITICAL] Orchestrator Failure: {e}")


# --- ENTRY POINT ---
if __name__ == "__main__":
    from src.core.shadow_state_manager import ShadowStateManager
    from src.core.tick_sync_engine import TickSyncEngine
    from src.mcp.client_adapter import ArenaClientAdapter
    from src.mcp.server import TankMCPServer
    from langchain_anthropic import ChatAnthropic
    from langchain_openai import ChatOpenAI

    async def main():
        print("🏁 [PRODUCTION] Initializing Live Combat Systems...")

        state_manager = ShadowStateManager(dt=0.1)
        sync_engine = TickSyncEngine()
        my_id = os.getenv("MY_TANK_ID", "MapleLeaf")

        adapter = ArenaClientAdapter(state_manager, sync_engine)
        mcp_hub = TankMCPServer(state_manager, sync_engine, my_id)

        # Scout: Claude for strategic reflex logic (tactical loop is now LLM-free,
        # so this is only invoked by the strategic loop every 10 s)
        scout_llm = ChatAnthropic(
            model="claude-haiku-4-5-20251001",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            temperature=0
        )

        # Strategist: Claude Opus for long-term survival planning
        strategist_llm = ChatAnthropic(
            model="claude-haiku-4-5-20251001",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            temperature=0.2
        )

        scout = ScoutAgent(model_client=scout_llm, mcp_server=mcp_hub)
        strategist = StrategistAgent(
            model_client=strategist_llm, mcp_server=mcp_hub)

        orchestrator = SwarmOrchestrator(scout, strategist, adapter)
        orchestrator.mcp_hub = mcp_hub   # The Bridge
        adapter.mcp_hub = mcp_hub       # Adapter syncs hub.my_tank_id after register
        mcp_hub.macros.adapter = adapter  # Wire adapter so macros can call arena tools

        print(f"🚀 [SYSTEM] Tank '{my_id}' is ONLINE. See you in the Arena.")
        await orchestrator.start()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 [SYSTEM] Tactical withdrawal successful.")
