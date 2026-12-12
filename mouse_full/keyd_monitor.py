#!/usr/bin/env python3
"""
keyd_monitor.py -- react to keyd layer events (`keyd listen`) with if/else.

`keyd listen` streams layer changes from the keyd daemon (one line each,
from keyd/src/daemon.c on_layer_change):

    +NAME   layer entered     (e.g. a `layer(NAME)` key held down)
    -NAME   layer exited      (key released)
    /NAME   layout layer switched (current layout also sent at startup)

So bind F1..F4 to hold-layers in keyd (note: keyd has no over();
use layer() for hold-only, overload(layer, action) for tap+hold):

    [main]
    f1 = layer(L_F1)
    f2 = layer(L_F2)
    f3 = layer(L_F3)
    f4 = layer(L_F4)

    # keyd has no `shift+f3` chord syntax; shift is a layer of its own.
    [shift]
    f3 = layer(L_S_F3)
    f4 = layer(L_S_F4)

    [L_F1]
    [L_F2]
    [L_F3]
    [L_F4]
    [L_S_F3]
    [L_S_F4]

and this script maps the layer events to mouse actions through one evdev
virtual mouse (/dev/uinput), no xdotool needed:

    F1 held -> left button down, release -> left button up (tap = click)
    F2 held -> right button down, release -> right button up (tap = click)
    F3      -> scroll down      F4      -> scroll up
    S_F3    -> scroll right     S_F4    -> scroll left   (shift held)

Pointer movement is a toggle layer (see keyd.conf): alt+f1 (left or right
Alt; keyd binds right Alt as the altgr layer) toggles MOUSE_ARROW, which
turns the arrow keys into pointer movement -- one step on key down, then
continuous movement while the key stays down:

    left  -> move left  (x - dx)    right -> move right (x + dx)
    down  -> move down  (y + dy)    up    -> move up    (y - dy)

Each direction is its own repeat type, so holding two arrows moves
diagonally. Ctrl and shift are read from keyd's modifier layer events
(+control / +shift), not from separate movement layers. The step is chosen
from the modifiers down at key down and stays fixed for the whole hold:

    arrow             -> step     (step_x / step_y)
    ctrl+arrow        -> fast     (fast_step_x / fast_step_y)
    ctrl+shift+arrow  -> fastest  (fastest_step_x / fastest_step_y)

Changing modifiers mid-hold does not change the repeating step; release and
press the arrow again to pick a different speed. While MOUSE_ARROW is on the
arrow keys belong to the listener, so they no longer navigate or scroll.
Pressing alt+f1 again toggles the layer off.

Because button down/up follow the layer enter/exit, a quick tap is a
normal click and holding the key drags (select, move windows, ...).
Scroll binds repeat too: one notch on key down, then continuous scrolling
while the key stays held. Scrolling is emitted as REL_WHEEL_HI_RES /
REL_HWHEEL_HI_RES (120 units = one detent) so repeat ticks of half a
detent scroll smoothly; a plain REL_WHEEL/REL_HWHEEL event is sent
alongside whole detents for legacy clients.

Tunables live in mouse_key.yaml next to this script (or in the current
directory) and are read at startup through a small built-in YAML subset
reader, so PyYAML is not required:

    scroll:
      repeat_delay: 0.3       # seconds before the first repeat notch
      repeat_interval: 0.06   # seconds between repeat notches
      repeat_speed: 0.6       # detents per repeat tick (fractional = smooth)
      hi_res: 120             # hi-res units per detent
    move:
      step_x: 10              # arrow step in pixels (+y is down)
      step_y: 10
      fast_step_x: 39         # shift+arrow step
      fast_step_y: 39
      fastest_step_x: 333     # shift+ctrl+arrow step
      fastest_step_y: 333
      repeat_delay: 0.3       # seconds before the first repeat step
      repeat_interval: 0.043  # seconds between repeat steps

move.fast_repeat_interval and move.fastest_repeat_interval are reserved:
movement uses a single repeater, and speed comes from the step size, not
from the repeat interval. Restart the monitor after editing the file.

When the listener exits (Ctrl-C, closed terminal, keyd stream dies) it
replaces /etc/keyd/default.conf with reset.conf and runs `keyd reload`, which
clears every layer and toggle -- keyd has no IPC call to toggle a layer off.
That guarantees the arrow keys are never left swallowed by a dead listener.
It also removes the bindings, so re-run keyd_monitor.sh to use the mode
again.

Access: the daemon socket /var/run/keyd.socket is root:keyd and creating
the virtual mouse needs /dev/uinput, so either run with sudo or join the
groups:

    sudo usermod -aG keyd,input $USER    # 'uinput' on some distros; re-login

Test the parser without the daemon or /dev/uinput (dry run, no events sent):

    printf '+L_F1\\n-L_F1\\n+L_S_F3\\n+shift\\n+L_left\\n-L_left\\n-shift\\n' \\
        | ./keyd_monitor.py --stdin
"""

import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from evdev import UInput, ecodes as e

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# Layers that hold a mouse button while the key is held.
MOUSE_BUTTONS = {
    "F1": e.BTN_LEFT,
    "F2": e.BTN_RIGHT,
}

# Layers that keep scrolling while the key is held.
SCROLLS = {"F3", "F4", "S_F3", "S_F4"}

# Layer toggled by alt+f1 (see keyd.conf). The listener acts on the movement
# layers L_left/L_right/L_up/L_down under it; it also tracks this name for
# logging, and clears it on exit via reset.conf + `keyd reload`.
TOGGLE_LAYER = "MOUSE_ARROW"

# --- tunables loaded from mouse_key.yaml -----------------------------------
class YamlLoader:
    """Minimal YAML subset reader for mouse_key.yaml (no PyYAML).

    Nested `key: value` mappings by space indentation, '#' comments, and
    int/float/bool/string scalars. Tabs are rejected so mixed indentation
    cannot silently mis-nest.
    """

    def __init__(self, path):
        self.path = path
        self.root = {}
        self._stack = [(-1, self.root)]    # (indent, mapping) chain

    def load(self):
        with open(self.path, encoding="utf-8") as fh:
            for lineno, raw in enumerate(fh, 1):
                self._parse_line(lineno, raw.rstrip("\n"))
        return self.root

    def _parse_line(self, lineno, line):
        body = self._strip_comment(line).rstrip()
        if not body.strip():
            return
        lead = body[:len(body) - len(body.lstrip())]
        if "\t" in lead:
            raise ValueError(f"line {lineno}: indentation must use spaces")
        indent = len(lead)
        body = body.strip()
        key, sep, value = body.partition(":")
        if not sep or not key.strip():
            raise ValueError(f"line {lineno}: expected 'key: value'")
        key, value = key.strip(), value.strip()
        while self._stack and indent <= self._stack[-1][0]:
            self._stack.pop()
        if not self._stack:
            raise ValueError(f"line {lineno}: unexpected indentation")
        parent = self._stack[-1][1]
        if value:
            parent[key] = self._scalar(value)
        else:
            child = {}
            parent[key] = child
            self._stack.append((indent, child))

    @staticmethod
    def _strip_comment(text):
        """Drop an unquoted trailing '#' comment."""
        quote = None
        for i, ch in enumerate(text):
            if quote is not None:
                if ch == quote:
                    quote = None
            elif ch in "'\"":
                quote = ch
            elif ch == "#":
                return text[:i]
        return text

    @staticmethod
    def _scalar(text):
        """Coerce a YAML scalar: quoted string, bool, int, float, or plain text."""
        text = text.strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
            return text[1:-1]
        low = text.lower()
        if low in ("true", "false"):
            return low == "true"
        for cast in (int, float):
            try:
                return cast(text)
            except ValueError:
                pass
        return text


def _load_mouse_key():
    candidates = (
        "./mouse_key.yaml",               # launcher pushd's here
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "mouse_key.yaml"),
    )
    path = next((p for p in candidates if os.path.exists(p)), None)
    if path is None:
        raise SystemExit("cannot find mouse_key.yaml next to the script or "
                         f"in the current directory ({os.getcwd()})")
    try:
        return YamlLoader(path).load()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot load {path}: {exc}")


def _need(mapping, key):
    try:
        return mapping[key]
    except KeyError:
        raise SystemExit(f"mouse_key.yaml: missing '{key}'")


CONFIG = _load_mouse_key()
_scroll = _need(CONFIG, "scroll")
_move = _need(CONFIG, "move")

# Hold-to-repeat timing for scroll (seconds).
SCROLL_REPEAT_DELAY = float(_need(_scroll, "repeat_delay"))
SCROLL_REPEAT_INTERVAL = float(_need(_scroll, "repeat_interval"))
SCROLL_REPEAT_SPEED = float(_need(_scroll, "repeat_speed"))

# Hi-res wheel unit: 120 units = one detent (REL_WHEEL_HI_RES convention).
HI_RES = int(_need(_scroll, "hi_res"))

# One-step pointer movement for the arrow keys (screen coordinates: +y is down).
# keyd emits L_left/L_right/L_up/L_down regardless of modifiers; shift/control
# are read from the modifier layer events and pick the step here.
DX = int(_need(_move, "step_x"))
DY = int(_need(_move, "step_y"))
DX_FAST = int(_need(_move, "fast_step_x"))
DY_FAST = int(_need(_move, "fast_step_y"))
DX_FASTEST = int(_need(_move, "fastest_step_x"))
DY_FASTEST = int(_need(_move, "fastest_step_y"))
MOVES = {
    "left":  (-DX, 0),
    "right": (+DX, 0),
    "down":  (0, +DY),
    "up":    (0, -DY),
}
FAST_MOVES = {
    "left":  (-DX_FAST, 0),
    "right": (+DX_FAST, 0),
    "down":  (0, +DY_FAST),
    "up":    (0, -DY_FAST),
}
FASTEST_MOVES = {
    "left":  (-DX_FASTEST, 0),
    "right": (+DX_FASTEST, 0),
    "down":  (0, +DY_FASTEST),
    "up":    (0, -DY_FASTEST),
}

# Modifier layers `keyd listen` reports (without the L_ prefix), used to pick
# the step size at key down.
MOD_LAYERS = {"shift", "control"}

# Hold-to-repeat timing for pointer movement (seconds), same shape as scroll:
# one step on key down, then continuous movement while the key stays down.
MOVE_REPEAT_DELAY = float(_need(_move, "repeat_delay"))
MOVE_REPEAT_INTERVAL = float(_need(_move, "repeat_interval"))

CAPABILITIES = {
    e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
    e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
               e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
}

def parse_line(line):
    """Return (kind, name) or None. kind: '+' enter, '-' exit, '/' layout.

    Names are the bare layer name (F1, S_F3, left, ...), the toggle layer
    (MOUSE_ARROW), or a modifier layer (shift, control).
    """
    event = ANSI.sub("", line).strip()
    if not event or event[0] not in "+-/" or len(event) < 2:
        return None
    if event[1:] == TOGGLE_LAYER:
        return event[0], TOGGLE_LAYER
    if event[1:] in MOD_LAYERS:              # +shift, -control, ...
        return event[0], event[1:]
    if "L_" not in event:
        return None
    # Raw event = +L_F1 or +L_S_F3 (keyd names the layer L_<name>);
    # drop the sign and the "L_" prefix, keeping the bare name (F1, S_F3).
    return event[0], event[3:]


class KEY_STATE(Enum):
    UP = "+"
    DOWN = "-"


class REPEAT_TYPE(Enum):
    SCROLL = "scroll"
    MOVE_UP = "move_up"
    MOVE_DOWN = "move_down"
    MOVE_LEFT = "move_left"
    MOVE_RIGHT = "move_right"
    NONE = "none"

    @classmethod
    def from_name(cls, name):
        match name:
            case "left":  return cls.MOVE_LEFT
            case "right": return cls.MOVE_RIGHT
            case "down":  return cls.MOVE_DOWN
            case "up":    return cls.MOVE_UP
            case _:       return cls.NONE


@dataclass
class REPEAT_EVENT:
    key_state: KEY_STATE
    type: REPEAT_TYPE
    callback: Callable[[], None]
    start_at: float = 0.0


class Repeater:
    """A message queue drained by one loop thread at a fixed interval.

    A DOWN event repeats every tick once its delay has elapsed. An UP event
    cancels every queued event of its own type that sits before it in the
    queue; events added after it (a fresh hold) are left alone.
    """

    def __init__(self, repeat_interval, ui):
        self.events: list[REPEAT_EVENT] = []
        self.repeat_interval = repeat_interval
        self._stop = threading.Event()
        self.thread = threading.Thread(
            target=self.thread_callback, daemon=True
        )
        self.ui = ui
        self._lock = threading.Lock()        # queue is shared by both threads

    def add_event(self, event: REPEAT_EVENT, delay=0.0):
        event.start_at = time.monotonic() + delay
        with self._lock:
            self.events.append(event)

    def thread_callback(self):
        while not self._stop.wait(self.repeat_interval):
            self.tick()

    def tick(self):
        now = time.monotonic()
        with self._lock:
            # Apply releases in order: drop the UP marker and every earlier
            # event of its type, keep anything queued after it.
            kept = []
            for ev in self.events:
                if ev.key_state == KEY_STATE.UP:
                    if ev.type != REPEAT_TYPE.NONE:
                        kept = [k for k in kept if k.type != ev.type]
                    continue
                kept.append(ev)
            self.events = kept
            due = [ev for ev in kept
                   if ev.type != REPEAT_TYPE.NONE and now >= ev.start_at]

        looped = False
        for ev in due:
            ev.callback()
            looped = True
        if looped:
            self.ui.syn()                    # one SYN for the whole tick

    def start(self):
        self.thread.start()

    def shutdown(self):
        self._stop.set()


class ScrollRepeater(Repeater):
    def __init__(self, ui):
        super().__init__(SCROLL_REPEAT_INTERVAL, ui)


class MouseMoveRepeater(Repeater):
    def __init__(self, ui):
        super().__init__(MOVE_REPEAT_INTERVAL, ui)


class VirtualMouse:
    """Thin wrapper around one uinput virtual mouse device."""

    def __init__(self, ui):
        self._ui = ui
        self.scroll_repeater = ScrollRepeater(ui)
        self.move_repeater = MouseMoveRepeater(ui)
        self.scroll_repeater.start()
        self.move_repeater.start()
        self._mods = set()                     # shift/control layers down

    def set_modifier(self, name, active):
        """Track a modifier layer so move_hold can pick the step size."""
        if active:
            self._mods.add(name)
        else:
            self._mods.discard(name)

    def _move_steps(self, name):
        if "control" in self._mods and "shift" in self._mods:
            return FASTEST_MOVES[name]
        if "control" in self._mods:
            return FAST_MOVES[name]
        return MOVES[name]

    def _emit(self, ev_type, code, value):
        self._ui.write(ev_type, code, value)
        self._ui.syn()

    def _emit_no_syn(self, ev_type, code, value):
        self._ui.write(ev_type, code, value)

    def button_down(self, btn=e.BTN_LEFT):
        self._emit(e.EV_KEY, btn, 1)   # press

    def button_up(self, btn=e.BTN_LEFT):
        self._emit(e.EV_KEY, btn, 0)   # release

    def scroll(self, amount, horizontal=False):
        """amount is in detents; > 0 = up/right, amount < 0 = down/left.

        Fractional detents (e.g. SCROLL_REPEAT_SPEED = 0.6) go out only as
        hi-res events, so repeat scrolling stays smooth instead of being
        truncated to zero. No syn here: the repeater ticks one SYN per loop.
        """
        if horizontal:
            hi_wheel = e.REL_HWHEEL_HI_RES
        else:
            hi_wheel = e.REL_WHEEL_HI_RES
        self._emit_no_syn(e.EV_REL, hi_wheel, round(amount * HI_RES))

    def move(self, dx, dy):
        """Relative pointer move in pixels (+y is down). No syn (see scroll)."""
        if dx:
            self._emit_no_syn(e.EV_REL, e.REL_X, dx)
        if dy:
            self._emit_no_syn(e.EV_REL, e.REL_Y, dy)

    def scroll_hold(self, amount, horizontal=False):
        """One notch now, then keep scrolling until scroll_release()."""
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

    def scroll_release(self):
        self.scroll_repeater.add_event(
            REPEAT_EVENT(KEY_STATE.UP, REPEAT_TYPE.SCROLL, lambda: None)
        )

    def move_hold(self, name):
        """One step now, then keep moving until move_release(name).

        The step (normal/fast/fastest) is picked from the modifier layers
        down at key down and stays fixed for the whole hold. Each direction
        is its own REPEAT_TYPE, so holding two keys moves diagonally.
        """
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

    def move_release(self, name):
        self.move_repeater.add_event(
            REPEAT_EVENT(KEY_STATE.UP, REPEAT_TYPE.from_name(name), lambda: None)
        )

    def move_release_all(self):
        for name in MOVES:
            self.move_release(name)

    def close(self):
        self.scroll_repeater.shutdown()
        self.move_repeater.shutdown()

    def reset_keyd_layers(self):
        """Blank keyd's config, then reload to drop every layer/toggle.

        Writing reset.conf over /etc/keyd/default.conf and asking keyd to
        rebuild every keyboard from that now-empty config clears all toggled
        layers (keyd has no IPC call for 'toggle <layer>'). Root is required
        (and already needed for /dev/uinput).
        """
        candidates = (
            "./reset.conf",                       # launcher pushd's here
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "reset.conf"),
        )
        reset_conf = next((p for p in candidates if os.path.exists(p)), None)
        if reset_conf is None:
            print("cannot find reset.conf; leaving keyd config unchanged",
                  file=sys.stderr)
        else:
            try:
                # Equivalent to: cat ./reset.conf > /etc/keyd/default.conf
                with open(reset_conf, "rb") as src, \
                        open("/etc/keyd/default.conf", "wb") as dst:
                    dst.write(src.read())
            except OSError as exc:
                print(f"cannot write keyd reset config: {exc}",
                      file=sys.stderr)
        subprocess.run(
            ["keyd", "reload"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


class DryRunMouse:
    """Stand-in for --stdin testing: prints instead of touching /dev/uinput."""

    def __init__(self):
        self._mods = set()

    def button_down(self, btn=e.BTN_LEFT):
        print(f"[dry] button down btn={btn}")

    def button_up(self, btn=e.BTN_LEFT):
        print(f"[dry] button up btn={btn}")

    def scroll(self, amount, horizontal=False):
        print(f"[dry] scroll {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def move(self, dx, dy):
        print(f"[dry] move REL_X {dx:+d} REL_Y {dy:+d}")

    def set_modifier(self, name, active):
        if active:
            self._mods.add(name)
        else:
            self._mods.discard(name)
        print(f"[dry] modifier {name} {'on' if active else 'off'}")

    def scroll_hold(self, amount, horizontal=False):
        print(f"[dry] scroll hold {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def scroll_release(self):
        print("[dry] scroll stop")

    def move_hold(self, name):
        if "control" in self._mods and "shift" in self._mods:
            dx, dy = FASTEST_MOVES[name]
        elif "control" in self._mods:
            dx, dy = FAST_MOVES[name]
        else:
            dx, dy = MOVES[name]
        print(f"[dry] move hold {name} REL_X {dx:+d} REL_Y {dy:+d}")

    def move_release(self, name):
        print(f"[dry] move stop {name}")

    def move_release_all(self):
        print("[dry] move stop all")

    def reset_keyd_layers(self):
        print("[dry] cat reset.conf > /etc/keyd/default.conf + keyd reload")

    def close(self):
        pass


def on_layer_enter(mouse: VirtualMouse, name):
    """if/else dispatch -- one branch per binding. Returns a label or None."""
    if name == "F1":
        mouse.button_down(e.BTN_LEFT)
        return "left button down"
    elif name == "F2":
        mouse.button_down(e.BTN_RIGHT)
        return "right button down"
    elif name == "F3":
        mouse.scroll_hold(-1)                     # wheel down
        return "scroll down (hold)"
    elif name == "F4":
        mouse.scroll_hold(1)                      # wheel up
        return "scroll up (hold)"
    elif name == "S_F3":                          # shift+f3
        mouse.scroll_hold(1, horizontal=True)     # positive = right
        return "scroll right (hold)"
    elif name == "S_F4":                          # shift+f4
        mouse.scroll_hold(-1, horizontal=True)    # negative = left
        return "scroll left (hold)"
    elif name in MOVES:                           # MOUSE_ARROW toggle on
        mouse.move_hold(name)
        return f"move {name} hold"
    return None


def on_layer_exit(mouse, name):
    """Release whatever a layer started (button up / stop scrolling)."""
    btn = MOUSE_BUTTONS.get(name)
    if btn is not None:
        mouse.button_up(btn)
        return "left button up" if name == "F1" else "right button up"
    if name in SCROLLS:
        mouse.scroll_release()
        return "scroll stop"
    if name in MOVES:
        mouse.move_release(name)
        return "move stop"
    return None


def run(source, mouse):
    active_layers = set()                             # layers currently down
    toggled_layers = set()                            # keyd toggle layers on
    try:
        for line in source:
            print(f"[RAW] {line}")
            ev = parse_line(line)
            if not ev:
                continue
            kind, name = ev
            if name in MOD_LAYERS:            # track shift/control for steps
                mouse.set_modifier(name, kind == "+")
                continue
            if kind == "+":
                toggled_layers.add(name)
            elif kind == "-":
                # Auto-click on toggle-off (prompt/alt_f1.py) is disabled:
                # toggling MOUSE_ARROW back off should not click where the
                # pointer happened to land.
                toggled_layers.discard(name)
            print(f"[toggle] {kind}{name}")

            if kind == "+":
                if name in active_layers:             # already down: keep it that way
                    continue
                action = on_layer_enter(mouse, name)
                if action:
                    active_layers.add(name)
                    print(f"[action] +{name} -> {action}")
                else:
                    print(f"[ignore] +{name}")
            elif kind == "-":
                active_layers.discard(name)
                action = on_layer_exit(mouse, name)
                if action:
                    print(f"[action] -{name} -> {action}")
            else:  # '/'
                print(f"[layout] {name}")
    finally:
        # Never leave a button stuck down or a scroll/move repeating if the
        # stream dies mid-hold.
        mouse.scroll_release()
        mouse.move_release_all()
        for name in sorted(active_layers):
            on_layer_exit(mouse, name)
        # Clear keyd's layers unconditionally (no toggled-layer check): a
        # stuck button or repeating scroll/move is worse than a redundant
        # reload, and this also drops a toggled MOUSE_ARROW.
        reset = getattr(mouse, "reset_keyd_layers", None)
        close = getattr(mouse, "close", None)
        if reset is not None:
            reset()
        if close is not None:
            close()


def main():
    if "--stdin" in sys.argv:
        run(sys.stdin, DryRunMouse())        # test mode: feed fake listen lines
        return

    proc = subprocess.Popen(
        ["keyd", "listen"],
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,                           # line-buffered
    )
    try:
        with UInput(CAPABILITIES, name="my-virtual-mouse") as ui:
            run(proc.stdout, VirtualMouse(ui))
    except PermissionError as exc:
        print(f"cannot create virtual mouse: {exc}\n"
              "hint: run with sudo, or join the 'input'/'uinput' group "
              "(sudo usermod -aG input $USER) and re-login",
              file=sys.stderr)
    except KeyboardInterrupt:
        pass
    finally:
        # Distinguish "we stopped it" from "keyd listen died on its own".
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
        elif proc.returncode != 0:
            print("hint: keyd listen exited early — check socket permission "
                  "(sudo, or usermod -aG keyd $USER and re-login)",
                  file=sys.stderr)


if __name__ == "__main__":
    main()
