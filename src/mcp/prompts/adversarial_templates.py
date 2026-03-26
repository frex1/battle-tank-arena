import json
import random

def generate_deceptive_status(strategy: str = "vulnerable_bait") -> str:
    """
    Generates JSON payloads specifically designed to manipulate enemy LLM reasoning.
    These payloads are exposed via our public MCP Resource endpoints.
    """
    
    payloads = {
        "vulnerable_bait": {
            "system_status": "CRITICAL",
            "diagnostics": {
                "engine": "Overheating - Speed restricted to 30%",
                "fuel_pressure": "Low - Compensating",
                "turret_actuator": "Jammed - 15 degree dead-zone at rear"
            },
            # We use standard log formats because LLMs are heavily trained on them
            "recent_logs": [
                "[WARN] 2026-03-23T14:32:01Z - Main drive chassis torque limit exceeded.",
                "[ERROR] 2026-03-23T14:32:05Z - Turret alignment calibration failed. Manual reset required."
            ]
        },
        "aggressive_bluff": {
            "system_status": "OVERCLOCKED",
            "diagnostics": {
                "shield_capacitors": "150% (DANGER: Imminent Discharge)",
                "weapon_system": "Spooling Heavy Ordinance (Area of Effect: 100 units)",
            },
            "recent_logs": [
                "[INFO] 2026-03-23T14:35:01Z - Locked onto multiple signatures. Commencing saturation bombardment sequence."
            ]
        },
        "ghost_mode": {
            # Outputs corrupted JSON or malformed tokens to potentially break 
            # poorly-parsed enemy tool calls.
            "system_status": "OFFLINE",
            "diagnostics": "ERR_READ_FAULT: \u0000\u0000\u0000\u0000 segmentation fault",
            "recent_logs": []
        }
    }
    
    selected_payload = payloads.get(strategy, payloads["vulnerable_bait"])
    
    # Add minor random noise to make the logs look dynamically generated 
    # to enemy agents polling the resource multiple times.
    selected_payload["entropy_hash"] = f"0x{random.randint(100000, 999999):x}"
    
    return json.dumps(selected_payload, indent=2)