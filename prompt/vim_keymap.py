
"""

I want to replace the new keycode system in mouse_full
Using vim-like navigation, as defined in keyd.conf
Rewrite the code as this pseudo

"""

from evdev import UInput, ecodes as e

class YamlLoader:
    def _parse_line(self, lineno, line):
        body = "key:value"
        # boilerplate

        key, sep, value = body.partition(":")
        if not sep or not key.strip():
            raise ValueError(f"line {lineno}: expected 'key: value'")
        key, value = key.strip(), value.strip().lower()
        key, value = key.strip(), value.strip()

        # boilerplate

MOUSE_KEY = e.KEY_1
MOVES = {}
MOUSE_KEYS = {
    "BTN_LEFT_HOLD": e.KEY_0,
    "BTN_LEFT": e.KEY_MINUS,
    "BTN_RIGHT": e.KEY_EQUAL,
    "left": e.KEY_H,
    "right": e.KEY_L,
    "up": e.KEY_K,
    "down": e.KEY_J,
    "scroll_left": e.KEY_U,
    "scroll_right": e.KEY_P,
    "scroll_up": e.KEY_O,
    "scroll_down": e.KEY_I
}
MOUSE_BUTTONS = {
    "BTN_LEFT": e.BTN_LEFT,
    "BTN_RIGHT": e.BTN_RIGHT,
}
MOUSE_SCROLLS = {
    "scroll_left",
    "scroll_right",
    "scroll_up",
    "scroll_down"
}
MOUSE_LAYER = "MOUSE"
MOD_LAYERS = {"shift", "control", "MOUSE", "alt", "altgr"}

class VirtualMouse:
    def __init__(self):
        self._mouse_keys_down = set()

    def button_click_down(self, name, btn=e.BTN_LEFT):
        if name in self._mouse_keys_down:
            self._mouse_keys_down.discard(name)
            self._emit(e.EV_KEY, btn, 0)
        else:
            self._mouse_keys_down.add(name)
            self._emit(e.EV_KEY, btn, 1)

    def button_down(self, name, btn=e.BTN_LEFT):
        if MOUSE_LAYER in self._mods:
            self._emit(e.EV_KEY, btn, 1)   # press
        else:
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 1)
            self._mouse_keys_down.add(name)

    def scroll_hold(self, amount, horizontal=False):
        if MOUSE_LAYER in self._mods:
            self.scroll_release()
            self.scroll(amount, horizontal)
            self._ui.syn()
            self.scroll_repeater.add_event(
                REPEAT_EVENT(
                    KEY_STATE.DOWN,
                    REPEAT_TYPE.SCROLL,
                    lambda: self.scroll(amount * SCROLL_REPEAT_SPEED, horizontal),
                ),
                delay=SCROLL_REPEAT_DELAY,
            )
        else:
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 1)
            self._mouse_keys_down.add(name)

    def _move_steps(self, name):
        if "alt" in self._mods and "altgr" in self._mods:
            return FASTEST_MOVES[name]
        if "alt" in self._mods:
            return FAST_MOVES[name]
        return MOVES[name]

    def move_hold(self, name):
        if MOUSE_LAYER in self._mods:
            self._mouse_used = True
            dx, dy = self._move_steps(name)
            self.move_release(name)
            self.move(dx, dy)
            self._ui.syn()
            self.move_repeater.add_event(
                REPEAT_EVENT(
                    KEY_STATE.DOWN,
                    REPEAT_TYPE.from_name(name),
                    lambda: self.move(dx, dy),
                ),
                delay=MOVE_REPEAT_DELAY,
            )
        else:
            # Plain arrow: press and hold the real key, so the desktop's own
            # auto-repeat takes over. move_release() sends the key up.
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 1)
            self._mouse_keys_down.add(name)

    def move_release(self, name):
        self.move_repeater.add_event(
            REPEAT_EVENT(KEY_STATE.UP, REPEAT_TYPE.from_name(name), lambda: None)
        )
        if name in self._mouse_keys_down:
            self._mouse_keys_down.discard(name)
            self._emit(e.EV_KEY, MOUSE_KEYS[name], 0)
    pass

def on_layer_enter(mouse : VirtualMouse, name):
    if name == "BTN_LEFT":
        mouse.button_down(name, e.BTN_LEFT)
        return "left button down"
    elif name == "BTN_RIGHT":
        mouse.button_down(name, e.BTN_RIGHT)
        return "right button down"
    elif name == "BTN_LEFT_DOWN":
        # This is a special case
        # Only click to hold, then another click to toggle and unhold
        # do not handle on_layer_exit for this
        mouse.button_click_down(name, e.BTN_LEFT)
        return "toggle left button down"
    elif name == "scroll_up":
        mouse.scroll_hold(1)
        return "scroll up (hold)"
    elif name == "scroll_down":
        mouse.scroll_hold(-1)
        return "scroll down (hold)"
    elif name == "scroll_left":
        mouse.scroll_hold(-1, horizontal=True)
        return "scroll left (hold)"
    elif name == "scroll_right":
        mouse.scroll_hold(1, horizontal=True)
        return "scroll right (hold)"
    elif name in MOVES:
        mouse.move_hold(name)
        return f"move {name} hold"
    return None

