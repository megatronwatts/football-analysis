"""Fixed on-screen regions of the game HUD in 1280x720 frames (x1, y1, x2, y2)."""

FRAME_SIZE = (1280, 720)

# Scoreboard: "04:03 PSG 1 - 0 MCI" (top-left)
SCOREBOARD = (60, 32, 375, 68)

# Minimap pitch rectangle (the outer pitch lines, bottom-centre)
MINIMAP = (550, 577, 730, 683)

# Name bars: player currently controlled by each side (bottom-left = home, bottom-right = away)
NAMEBAR_HOME = (60, 622, 315, 685)
NAMEBAR_AWAY = (970, 622, 1225, 685)

PITCH_LENGTH_M = 105.0
PITCH_WIDTH_M = 68.0


def crop(frame, region):
    x1, y1, x2, y2 = region
    return frame[y1:y2, x1:x2]
