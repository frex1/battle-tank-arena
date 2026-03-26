import time
import asyncio
import json
from pathlib import Path
import numpy as np
from collections import deque

class TickSyncEngine:
    def __init__(self, config_path: str = "config/arena_params.json"):
        # Load arena parameters
        with open(config_path, 'r') as f:
            config = json.load(f)
            
        self.tick_rate_ms = config['arena']['tick_rate_ms']
        self.batch_window_ms = config['mcp_config']['batch_window_ms']
        
        # Latency tracking using a rolling window for stability
        self.latency_history = deque(maxlen=20)
        self.estimated_latency_ms = 10.0  # Safe default starting assumption
        
        # Server clock offset synchronization
        self.server_offset_ms = 0.0
        self.last_tick_timestamp = time.time() * 1000

    def update_latency(self, round_trip_time_ms: float):
        """Updates the rolling average of our connection latency."""
        self.latency_history.append(round_trip_time_ms)
        # Use median to ignore extreme network lag spikes
        self.estimated_latency_ms = float(np.median(self.latency_history))

    def sync_server_clock(self, server_timestamp_ms: float, local_receive_time_ms: float):
        """
        Aligns our local clock with the server's tick cycle.
        Called whenever we receive an SSE event or state update from the arena.
        """
        # Assume one-way latency is half of RTT
        one_way_latency = self.estimated_latency_ms / 2.0
        estimated_server_time_now = server_timestamp_ms + one_way_latency
        
        self.server_offset_ms = estimated_server_time_now - local_receive_time_ms
        self.last_tick_timestamp = server_timestamp_ms

    async def wait_for_optimal_window(self):
        """
        Pauses execution until the exact moment required to send a command
        so that it arrives precisely `batch_window_ms` before the next server tick.
        """
        local_now_ms = time.time() * 1000
        estimated_server_now_ms = local_now_ms + self.server_offset_ms
        
        # Calculate how far we are into the current tick
        time_since_last_tick = estimated_server_now_ms - self.last_tick_timestamp
        tick_progress = time_since_last_tick % self.tick_rate_ms
        
        # Calculate when the NEXT tick happens
        time_until_next_tick = self.tick_rate_ms - tick_progress
        
        # We want our packet to arrive exactly `batch_window_ms` before the tick.
        # So we must send it (Arrival Time) - (One Way Latency).
        one_way_latency = self.estimated_latency_ms / 2.0
        target_send_delay = time_until_next_tick - self.batch_window_ms - one_way_latency
        
        # If we missed the window for the immediate next tick, wait for the following one
        if target_send_delay < 0:
            target_send_delay += self.tick_rate_ms
            
        # Convert to seconds for asyncio.sleep
        sleep_time_sec = target_send_delay / 1000.0
        
        if sleep_time_sec > 0:
            await asyncio.sleep(sleep_time_sec)