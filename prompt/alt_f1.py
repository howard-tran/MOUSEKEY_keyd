"""
Toggle mousekey with side-effects

This is a pseudo code
"""

from evdev import UInput, ecodes as e

TOGGLE_LAYER = "MOUSE_ARROW"

def parse_line(_):
    return "", ""

def run(source, mouse):
    side_effects = []
    for line in source:
        ev = parse_line(line)
        kind, name = ev
        if kind == "+": pass
        elif kind == "-":
            if name == TOGGLE_LAYER:
                def side_effect_fun():
                    mouse.button_down(e.BTN_LEFT)
                    mouse.button_up(e.BTN_LEFT)

                side_effects.append(side_effects)
        
