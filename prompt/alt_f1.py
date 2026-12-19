"""
Support alt-f1 toggle left, right mouse down
F_left = left mouse down
F_right = right mouse down

Update the mouse_full mode according to my pseudocode
"""

e = {}

MOUSE_BUTTONS = {
    "BTN_LEFT":     e.BTN_LEFT,
    "BTN_RIGHT":    e.BTN_RIGHT,
    "F_left":       e.BTN_LEFT,
    "F_right":      e.BTN_RIGHT,
}
MOUSE_CLICK_LAYER = "F_left"
MOUSE_LAYER = ""
MOUSE_KEYS = {}

class VirtualMouse:
    def get_modifier(self): pass
    def set_modifier(self): pass

    def button_down(self, name, btn=e.BTN_LEFT, layer=MOUSE_LAYER):
        if layer in self._mods:
            self._mouse_uses = True
            self._emit(e.EV_KEY, btn, 1)
        else:
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 1)
            self._mouse_keys_down.add(name)

    def button_up(self, name, btn=e.BTN_LEFT):
        if name in self._mouse_keys_down:
            self._mouse_keys_down.discard(name)
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 0)
        else:
            self._emit(e.EV_KEY, btn, 0)

def on_layer_enter(mouse: VirtualMouse, name):
    if name == "BTN_LEFT":
        mouse.button_down(name, e.BTN_LEFT)
        return "left button down"
    elif name == "BTN_RIGHT":
        mouse.button_down(name, e.BTN_RIGHT)
        return "right button down"
    elif name == "F_left":
        mouse.button_down(name, e.BTN_LEFT, MOUSE_CLICK_LAYER)
        return "f1 left button down"
    elif name == "F_right":
        mouse.button_down(name, e.BTN_RIGHT, MOUSE_CLICK_LAYER)
        return "f2 right button down"
    
    return None

def on_layer_exit(mouse: VirtualMouse, name): pass

def run(source, mouse : VirtualMouse):
    toggle_layers = set()

    try:
        for line in source:
            ev = {}
            kind, name = ev

            alt_pressed = "alt" in mouse.get_modifier() \
                or "altgr" in mouse.get_modifier()

            if name == MOUSE_CLICK_LAYER:
                if kind == "+" and alt_pressed:
                    if MOUSE_CLICK_LAYER in toggle_layers:
                        toggle_layers.discard(MOUSE_CLICK_LAYER)
                        mouse.set_modifier(MOUSE_CLICK_LAYER, False)
                    else:
                        toggle_layers.add(MOUSE_CLICK_LAYER)
                        mouse.set_modifier(MOUSE_CLICK_LAYER, True)

    finally: pass