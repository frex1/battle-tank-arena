import asyncio
import json
import time
import numpy as np
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()

@app.get("/api/mcp/stream")
async def mcp_stream():
    async def event_generator():
        print("🟢 [MOCK] Client connected to stream.")
        try:
            while True:
                server_time = time.time() * 1000
                # Simulate a dummy target moving in a circle
                data = {
                    "server_time": server_time,
                    "entities": [
                        {
                            "id": "target_dummy",
                            "x": 500 + (50 * np.sin(time.time())),
                            "y": 500 + (50 * np.cos(time.time())),
                            "metadata": {"team": "RED", "health": 100}
                        }
                    ],
                    "rtt": 15.0
                }
                # CRITICAL: Format as proper SSE with double newlines
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(0.1) # 100ms tick
        except asyncio.CancelledError:
            print("🔴 [MOCK] Client disconnected.")

    return StreamingResponse(
        event_generator(), 
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Transfer-Encoding": "chunked",
        }
    )

@app.post("/api/mcp/action")
async def mcp_action(action: dict):
    """Log actions to verify if they land within the Tick-Sync window."""
    receive_time = time.time() * 1000
    print(f"[MOCK SERVER] Action received at {receive_time}: {action}")
    return {"status": "success", "received_at": receive_time}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)