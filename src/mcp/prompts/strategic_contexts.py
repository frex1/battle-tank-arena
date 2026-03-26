from langchain_core.prompts import PromptTemplate

# -------------------------------------------------------------------
# THE SCOUT: Per-turn tactical decision engine
# -------------------------------------------------------------------
SCOUT_SYSTEM_PROMPT = PromptTemplate.from_template(
    """You are the tactical AI of battle tank MapleLeaf in a turn-based grid arena.
The arena is a finite grid. Compass directions: N/NE/E/SE/S/SW/W/NW.
Rotation is FREE (no die). Each turn you have 2 dice for move or fire.

A GUARANTEED SHOT exists when you share a ROW, COLUMN, or DIAGONAL with an enemy:
  same row    (my_y == enemy_y)              → fire E or W
  same col    (my_x == enemy_x)              → fire N or S
  same diagonal (|dx| == |dy|)               → fire NE / NW / SE / SW

YOUR MISSION: output the INTERCEPT SQUARE — the grid cell that:
  1. Puts you on the same row, col, OR diagonal as the HIGHEST-SCORE enemy.
  2. Is as close to your current position as possible (minimise moves wasted).
  3. If already on a shared line with any enemy, hold position (output your own coords).

Do NOT output the enemy's square — output the intercept square that gives the shot.

CURRENT STATE:
  My Position : {my_position}
  My Direction: {my_direction}
  My Score    : {my_score}

ENEMY TANKS (sorted highest score first — prioritise them):
{enemies}

Think step by step (silently), then respond with ONLY this JSON block:
```json
{{"function": "waypoint", "parameters": {{"x": <col>, "y": <row>}}}}
```"""
)

# -------------------------------------------------------------------
# THE STRATEGIST: Macro-level positioning planner (runs every 10 s)
# -------------------------------------------------------------------
STRATEGIST_SYSTEM_PROMPT = PromptTemplate.from_template(
    """You are the grand strategist for battle tank mapple-leaf in a turn-based grid arena.
Tanks move by compass direction (N/NE/E/SE/S/SW/W/NW). Shots land exactly <die> cells ahead.

ARENA SHADOW STATE:
{predicted_arena_state}

CURRENT DECEPTION STATUS:
{current_deception_status}

YOUR OBJECTIVES (match MapleLeaf elite combat policy):
1. Finish high-hitsTaken enemies first, then snowball leaders; break mutual row/col/diagonal threats.
2. If our score leads, anchor a defensive tile that keeps angles on pursuers without gifting free hits.
3. If behind, force trades on the most fragile enemy (hits + positioning), not the farthest grinder.

Output a brief reasoning block then the strategic waypoint:
```json
{{"function": "set_strategic_waypoint", "parameters": {{"x": <col>, "y": <row>, "reason": "<short>"}}}}
```"""
)