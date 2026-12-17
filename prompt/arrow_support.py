"""
i want to add support to arrow key also in mouse_full/
Use my pseudo code
"""

MOVES = {
    "left": {},         # DX
    "right": {},        # DX
    "down": {},         # DY
    "up": {},           # DY
    "arrow_left": {},   # DX
    "arrow_right": {},  # DX
    "arrow_down": {},   # DY
    "arrow_up": {},     # DY
}

FAST_MOVES = {
    "left": {},         # DX_FAST
    "right": {},        # DX_FAST
    "down": {},         # DY_FAST
    "up": {},           # DY_FAST
    "arrow_left": {},   # DX_FAST
    "arrow_right": {},  # DX_FAST
    "arrow_down": {},   # DY_FAST
    "arrow_up": {},     # DY_FAST
}

FASTEST_MOVES = {
    "left": {},         # DX_FASTEST
    "right": {},        # DX_FASTEST
    "down": {},         # DY_FASTEST
    "up": {},           # DY_FASTEST
    "arrow_left": {},   # DX_FASTEST
    "arrow_right": {},  # DX_FASTEST
    "arrow_down": {},   # DY_FASTEST
    "arrow_up": {},     # DY_FASTEST
}

MOUSE_KEYS = {
    "BTN_LEFT_HOLD": e.KEY_0,
    "BTN_LEFT":    e.KEY_MINUS,
    "BTN_RIGHT":   e.KEY_EQUAL,
    "left":        e.KEY_H,
    "right":       e.KEY_L,
    "up":          e.KEY_K,
    "down":        e.KEY_J,
    "arrow_left":  e.KEY_LEFT,
    "arrow_right": e.KEY_right,
    "arrow_up":    e.KEY_UP,
    "arrow_down":  e.KEY_DOWN,
    "scroll_left": e.KEY_U,
    "scroll_right": e.KEY_P,
    "scroll_up":   e.KEY_O,
    "scroll_down": e.KEY_I,
}