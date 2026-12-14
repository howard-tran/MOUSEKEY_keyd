
"""
I want to change the workflow for mouse_full as the new keyd.conf
Mouse arrow only work when ESC holding down
Otherwise emit left right up down
"""

from evdev import UInput, ecodes as e

CONFIG = {}
def _need(mapping, key): pass
_move =(CONFIG, "MOVE")

MOVES = {}
FAST_MOVES = {}
FASTEST_MOVES = {}
MOVES_EV_MAP = {
    "left": e.KEY_LEFT,
    "right": e.KEY_RIGHT,
    "up": e.KEY_UP,
    "down": e.KEY_DOWN,
}
MOD_LAYERS = {"shift", "control", "MOUSE"}
MOUSE_KEY_ACTION = _need(_move, "mouse_key")
MOUSE_KEY_MAP = {
    "ESC": e.KEY_ESC
}
active_layers = set()
class VirtualMouse:
    def _emit(p1, p2, p3): pass

    def _move_steps(self, name):
        if "control" in self._mods:
            return FASTEST_MOVES[name]
        if "shift" in self._mods:
            return FAST_MOVES[name]
        return MOVES[name]

    def set_modifier(self, name, active):
        """Track a modifier layer so move_hold can pick the step size."""
        if active:
            self._mods.add(name)
        else:
            self._mods.discard(name)

    def mouse_key_release(self):
        if not active_layers:
            self._emit(e.EV_KEY, MOUSE_KEY_MAP[MOUSE_KEY_ACTION], 1)
            self._emit(e.EV_KEY, MOUSE_KEY_MAP[MOUSE_KEY_ACTION], 0)

    def move_hold(self, name): #
        def _mouse_move():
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
        if "MOUSE" in self._mods:
            _mouse_move()
        else:
            self._emit(e.EV_KEY, MOVES_EV_MAP[name], 1)
            self._emit(e.EV_KEY, MOVES_EV_MAP[name], 0)
        pass
    def __init__(self):
        pass

def on_layer_enter(mouse : VirtualMouse, name):
    if name in MOVES:
        mouse.move_hold(name)
        return f"move {name} hold"

def on_layer_exit(mouse: VirtualMouse, name):
    if name is "MOUSE":
        mouse.mouse_key_release()
