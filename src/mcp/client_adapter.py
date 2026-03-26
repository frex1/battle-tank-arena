import asyncio
import json
import time
import os
import httpx
from src.core.shadow_state_manager import ShadowStateManager
from src.core.tick_sync_engine import TickSyncEngine


class ArenaClientAdapter:
    """
    MCP Streamable HTTP client for the Battle Tank Arena.

    The arena uses MCP Streamable HTTP transport (NOT SSE-only).  Every request
    must carry `Accept: application/json, text/event-stream`; omitting either
    value causes a 406.  The server always responds with a short SSE-formatted
    body that contains a single `data:` line with the JSON-RPC result.
    """

    def __init__(self, state_manager: ShadowStateManager, sync_engine: TickSyncEngine):
        self.base_url = os.getenv("ARENA_URL").rstrip('/')
        self.state_manager = state_manager
        self.sync_engine = sync_engine
        # Set to the tank name after successful registration; used as bearer token.
        self.tank_id: str | None = None
        # Server tank id from the last successful `register` (matches `tanks` keys / currentTurnId).
        self._registered_internal_id: str | None = None
        self.game_state: dict = {}          # latest snapshot from get_game_state
        self._client = httpx.AsyncClient(timeout=15.0)
        # Set by orchestrator so we can sync TankMCPServer.my_tank_id after register.
        self.mcp_hub = None
        self._last_lobby_register_attempt: float = 0.0
        self._last_running_register_attempt: float = 0.0

    # ------------------------------------------------------------------
    # Transport helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _register_accepted(reg: dict | None) -> bool:
        """True when the arena `register` tool actually enrolled us (not an {'error': ...} payload)."""
        if not reg or reg.get("error"):
            return False
        return any(k in reg for k in ("id", "name", "reconnected"))

    async def _try_register(self, my_id: str, *, quiet: bool = False) -> bool:
        """
        Call register and apply identity on success. Returns False if the tool
        returned an error object or empty result.

        Reconnect while a game is RUNNING typically requires ``x-player-token``
        (same as ``self.tank_id``) to be set *before* this call — otherwise the
        arena treats it as a new signup and returns "registration is closed".
        """
        reg = await self.call_tool("register", {"name": my_id})
        if not self._register_accepted(reg):
            if not quiet:
                if reg and reg.get("error"):
                    print(f"⚠️  [ADAPTER] Registration rejected: {reg.get('error')}")
                else:
                    print(f"⚠️  [ADAPTER] Registration unavailable (no result from server).")
            return False
        canon = reg.get("name") or my_id
        print(f"🎖️  [ADAPTER] Registered as '{canon}': {reg}")
        self.tank_id = canon
        self._registered_internal_id = reg.get("id")
        hub = getattr(self, "mcp_hub", None)
        if hub is not None:
            hub.my_tank_id = canon
        return True

    def _headers(self) -> dict:
        """Build the headers required by MCP Streamable HTTP transport."""
        h = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        if self.tank_id:
            h["x-player-token"] = self.tank_id
        return h

    def _parse_sse_result(self, body: str) -> dict | None:
        """Extract the JSON-RPC result from a single-shot SSE response body."""
        for line in body.splitlines():
            if line.startswith("data:"):
                try:
                    msg = json.loads(line[5:].strip())
                    if "error" in msg:
                        print(f"⚠️ [ADAPTER] Server error: {msg['error']}")
                        return None
                    return msg.get("result")
                except json.JSONDecodeError:
                    continue
        return None

    async def _send(self, method: str, params: dict | None = None, req_id: int = 1) -> dict | None:
        """POST a single MCP JSON-RPC request and return the parsed result."""
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        try:
            resp = await self._client.post(self.base_url, json=payload, headers=self._headers())
            return self._parse_sse_result(resp.text)
        except Exception as e:
            print(f"❌ [ADAPTER] '{method}' request failed: {e}")
            return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def call_tool(self, tool_name: str, arguments: dict) -> dict | None:
        """Call an MCP tool on the arena and return its content."""
        result = await self._send("tools/call", {"name": tool_name, "arguments": arguments})
        if result is None:
            return None
        # MCP wraps tool output in content blocks; extract the first text block.
        for block in result.get("content", []):
            text = block.get("text", "")
            if text:
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return {"raw": text}
        return result

    # ------------------------------------------------------------------
    # Turn-state helpers (used by the tactical loop)
    # ------------------------------------------------------------------

    def _my_internal_id(self) -> str | None:
        """Return the server-assigned internal tank ID for our tank."""
        tanks = self.game_state.get("tanks") or {}
        rid = self._registered_internal_id
        if rid and rid in tanks:
            return rid
        if not self.tank_id:
            return None
        for tid, tank in tanks.items():
            if tank.get("name") == self.tank_id:
                return tid
        return None

    def my_tank_snapshot(self) -> dict | None:
        """Latest `tanks` entry for this client, or None if not in the snapshot."""
        tid = self._my_internal_id()
        if not tid:
            return None
        return (self.game_state.get("tanks") or {}).get(tid)

    def is_my_turn(self) -> bool:
        """True only when the game is running and it is our tank's turn."""
        if self.game_state.get("status") != "running":
            return False
        my_id = self._my_internal_id()
        return my_id is not None and self.game_state.get("currentTurnId") == my_id

    # ------------------------------------------------------------------
    # Game-state polling
    # ------------------------------------------------------------------

    def _tanks_to_entities(self, tanks: dict) -> list:
        """
        Convert the arena's tanks dict (id → tank_obj) into the flat list
        the ShadowStateManager expects.  We key by tank NAME (not internal ID)
        so that lookups by `my_tank_id = "mapple-leaf"` work correctly.
        We also label our own tank "BLUE" and all others "RED" so that
        `find_nearest_enemies(my_team="BLUE")` excludes us.
        """
        entities = []
        for tid, tank in tanks.items():
            is_me = (tank.get("name") == self.tank_id)
            entities.append({
                "id":       tank.get("name") or tid,   # name as stable key
                "x":        float(tank.get("x", 0)),
                "y":        float(tank.get("y", 0)),
                "metadata": {
                    "team": "BLUE" if is_me else "RED",
                    "name": tank.get("name"),
                },
            })
        return entities

    async def _poll_game_state(self):
        """Periodically fetches the full game state and feeds it to the shadow map."""
        _last_heartbeat = 0.0
        _last_status = None
        while True:
            await asyncio.sleep(0.5)
            try:
                data = await self.call_tool("get_game_state", {})
                if not data:
                    continue
                self.game_state = data                        # cache for is_my_turn()
                tanks = data.get("tanks", {}) or {}          # dict, not list
                status = data.get("status", "unknown")

                # Print a heartbeat every 10 s in lobby, or on status change
                now = time.time()

                # If we're in the snapshot but register failed earlier, bind internal id here.
                if self.tank_id and self._registered_internal_id is None:
                    for tid, tank in tanks.items():
                        if tank.get("name") == self.tank_id:
                            self._registered_internal_id = tid
                            print(
                                f"🔗 [ADAPTER] Linked '{self.tank_id}' to server tank {tid} "
                                "via game_state."
                            )
                            break
                if status != _last_status:
                    print(f"📊 [ARENA] Status changed → {status.upper()} | tanks: {list(tanks.keys())}")
                    # New lobby after a match: server drops our tank until we register again.
                    if status == "lobby" and _last_status not in (None, "lobby"):
                        self._registered_internal_id = None
                        print(
                            "📥 [ADAPTER] Lobby open — will register for the next match "
                            "when the server accepts."
                        )
                    _last_status = status
                elif status == "lobby" and (now - _last_heartbeat) >= 10.0:
                    names = [t.get("name", tid) for tid, t in tanks.items()]
                    print(f"⏳ [LOBBY] Waiting for game to start… players: {names}")
                    _last_heartbeat = now

                # Missed register while a game was running — retry in lobby only.
                if status == "lobby" and self._registered_internal_id is None:
                    if now - self._last_lobby_register_attempt >= 5.0:
                        self._last_lobby_register_attempt = now
                        await self._try_register(os.getenv("MY_TANK_ID", "MapleLeaf"))

                # Reconnect path: token + register while RUNNING (quiet retries; first attempt in connect is loud).
                if status == "running" and self._registered_internal_id is None and self.tank_id:
                    if now - self._last_running_register_attempt >= 4.0:
                        self._last_running_register_attempt = now
                        await self._try_register(self.tank_id, quiet=True)

                if tanks:
                    local_ms = now * 1000
                    self.sync_engine.sync_server_clock(local_ms, local_ms)
                    self.state_manager.update_arena(self._tanks_to_entities(tanks))
            except Exception as e:
                print(f"⚠️ [ADAPTER] State poll error: {e}")

    # ------------------------------------------------------------------
    # Connection lifecycle (called by the orchestrator)
    # ------------------------------------------------------------------

    async def connect_to_stream(self):
        """
        1. MCP handshake (initialize)
        2. Register the tank  ← this is what puts it on the dashboard
        3. Run the game-state polling loop forever
        """
        print(f"📡 [ADAPTER] Opening stream to {self.base_url}...")
        try:
            # 1. Handshake
            init = await self._send(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "battle-tank-arena-mcp", "version": "0.1.0"},
                },
            )
            if not init:
                raise RuntimeError("MCP initialize returned no result")
            print(f"✅ [ADAPTER] Arena handshake OK — server: {init.get('serverInfo', {})}")

            # 2. Register — set token first so RUNNING reconnect is not treated as new signup.
            my_id = os.getenv("MY_TANK_ID", "MapleLeaf")
            self.tank_id = my_id
            hub = getattr(self, "mcp_hub", None)
            if hub is not None:
                hub.my_tank_id = my_id
            if not await self._try_register(my_id):
                print(
                    "⚠️  [ADAPTER] Not in the roster yet — x-player-token is set; "
                    "retrying register while RUNNING / LOBBY when the server accepts reconnect."
                )
                self._registered_internal_id = None

            # Trip heartbeat so tactical/strategic loops can start
            self.state_manager.last_update = time.time()

            # 3. Poll game state indefinitely
            await self._poll_game_state()

        except Exception as e:
            print(f"⚠️ [ADAPTER] Connection error: {e}. Retrying in 5s...")
            await asyncio.sleep(5)
            await self.connect_to_stream()

    async def post_action(self, action_payload: dict):
        """Legacy shim — now routes through call_tool."""
        return await self.call_tool("move", action_payload)