"""
I have an idea to build caplock toggle mouse layer, with full LED support
Here's my idea, written in pseudocode. Help me implement it
"""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

e = {}
MOUSE_KEYS = {}
MOUSE_LAYER = "MOUSE"
MOD_LAYERS = {"shift", "control", "alt", "altgr"}

active_layers = set()

# state = [True, False]
def toggle_caplock_led(state):
    leds = Path("/sys/class/leds")

    device = None
    for led in leds.glob("*capslock*"):
        t_device = (led / "device").resolve()

        if "/devices/virtual/" in str(t_device):
            device = t_device
            break

    if not device:
        return 1

    def toggle():

        brightness = led / "brightness"

        new_value = 0 if state == False else 1

        brightness.write_text(str(new_value))

    with ThreadPoolExecutor(max_workers=2) as executor:
        executor.submit(toggle)

    return 0

class VirtualMouse:

    def mouse_key_release(self):
        self.release_mouse_layer()

    def button_click_down(self, name, btn):
        self._mouse_keys_down = set()
        if MOUSE_LAYER in self._mods:
            self._mouse_used = True
            if name in self._mouse_keys_down:
                self._emit(e.EV_KEY, btn, 0)
                self._mouse_keys_down.discard(name)
            else:
                self._emit(e.EV_KEY, btn, 1)
                self._mouse_keys_down.add(name)
        else:
            self._mouse_keys_down.discard(name)
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 0)
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 1)
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 0)

    def release_mouse_layer(self):
        self.scroll_release()
        self.move_release_all()
        for name in sorted(active_layers):
            on_layer_exit(self, name)
        active_layers.clear()

def on_layer_enter(mouse, name):
    name = "BTN_LEFT_HOLD"
    if name == "BTN_LEFT_HOLD":
        mouse.button_click_down(None, name, e.BTN_LEFT)

def on_layer_exit(mouse, name): pass

def run(source, mouse : VirtualMouse):

    toggle_layers = set()

    try:
        for line in source:
            ev = {}
            kind, name = ev

            if name in MOD_LAYERS:
                mouse.set_modifier(name, kind == "+")
                continue

            # To capture the 
            if name == MOUSE_LAYER and kind == "+":
                if MOUSE_LAYER in toggle_layers:
                    toggle_caplock_led(False)
                    mouse.mouse_key_release()
                    toggle_layers.discard(MOUSE_LAYER)
                    mouse.set_modifier(MOUSE_LAYER, kind == "-")
                else:
                    toggle_caplock_led(True)
                    toggle_layers.discard(MOUSE_LAYER)
                    mouse.set_modifier(MOUSE_LAYER, kind == "+")

    finally:
        release = getattr(mouse, "release_mouse_layer", None)
        reset = getattr(mouse, "reset_keyd_layers", None)
        close = getattr(mouse, "close", None)
        if release is not None:
            release()
        if reset is not None:
            reset()
        if close is not None:
            close()