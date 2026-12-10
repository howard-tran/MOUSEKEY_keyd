#!/usr/bin/env python3
"""keyd_monitor.py -- react to keyd layer events (`keyd listen`) with if/else.

`keyd listen` streams layer changes from the keyd daemon (one line each,
from keyd/src/daemon.c on_layer_change):

    +NAME   layer entered     (e.g. a `layer(NAME)` key MOUSE_BUTTONS down)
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

    F1 MOUSE_BUTTONS -> left button down, release -> left button up (tap = click)
    F2 MOUSE_BUTTONS -> right button down, release -> right button up (tap = click)
    F3      -> scroll down      F4      -> scroll up
    S_F3    -> scroll right     S_F4    -> scroll left   (shift MOUSE_BUTTONS)

Numpad movement is toggled by numlock (see keyd.conf): while numlock is on
the keypad keeps its normal digits, while it is off this script turns the
keypad's tile keys into pointer movement -- one step on key down, then
continuous movement while the key stays MOUSE_BUTTONS:

    kp1 -> move left  (x - dx)      kp3 -> move right (x + dx)
    kp2 -> move down  (y + dy)      kp5 -> move up    (y - dy)

Because button down/up follow the layer enter/exit, a quick tap is a
normal click and holding the key drags (select, move windows, ...).
Scroll binds repeat too: one notch on key down, then continuous scrolling
while the key stays MOUSE_BUTTONS. Scrolling is emitted as REL_WHEEL_HI_RES /
REL_HWHEEL_HI_RES (120 units = one detent) so repeat ticks of half a
detent scroll smoothly; a plain REL_WHEEL/REL_HWHEEL event is sent
alongside whole detents for legacy clients.

Access: the daemon socket /var/run/keyd.socket is root:keyd and creating
the virtual mouse needs /dev/uinput, so either run with sudo or join the
groups:

    sudo usermod -aG keyd,input $USER    # 'uinput' on some distros; re-login

Test the parser without the daemon or /dev/uinput (dry run, no events sent):

    printf '+L_F1\\n-L_F1\\n+L_S_F3\\n+L_kp1\\n' | ./keyd_monitor.py --stdin
"""

import re
import subprocess
import sys
import threading

from evdev import UInput, ecodes as e

ANSI = re.compile(r"\x1b\[[0-9;]*m")

# Layers that hold a mouse button while the key is MOUSE_BUTTONS.
MOUSE_BUTTONS = {
    "F1": e.BTN_LEFT,
    "F2": e.BTN_RIGHT,
}

# Layers that keep scrolling while the key is MOUSE_BUTTONS.
SCROLLS = {"F3", "F4", "S_F3", "S_F4"}

# Hold-to-repeat timing for scroll (seconds).
SCROLL_REPEAT_DELAY = 0.3       # wait before the first repeat notch
SCROLL_REPEAT_INTERVAL = 0.06   # then one notch per interval
SCROLL_REPEAT_SPEED = 0.6       # detents per repeat tick (fractional = smooth)

# Hi-res wheel unit: 120 units = one detent (REL_WHEEL_HI_RES convention).
HI_RES = 120

# One-step pointer movement for the numpad (screen coordinates: +y is down).
DX = 10
DY = 10
MOVES = {
    "kp1": (-DX, 0),    # left
    "kp3": (+DX, 0),    # right
    "kp2": (0, +DY),    # down
    "kp5": (0, -DY),    # up
}

# Hold-to-repeat timing for numpad movement (seconds), same shape as scroll:
# one step on key down, then continuous movement while the key stays MOUSE_BUTTONS.
MOVE_REPEAT_DELAY = 0.3
MOVE_REPEAT_INTERVAL = 0.06

CAPABILITIES = {
    e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
    e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
               e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
}

def parse_line(line):
    """Return (kind, name) or None. kind: '+' enter, '-' exit, '/' layout."""
    event = ANSI.sub("", line).strip()
    if not event or event[0] not in "+-/" or len(event) < 2:
        return None
    if "L_" not in event:
        return None
    # Raw event = +L_F1 or +L_S_F3 (keyd names the layer L_<name>);
    # drop the sign and the "L_" prefix, keeping the bare name (F1, S_F3).
    return event[0], event[3:]


class VirtualMouse:
    """Thin wrapper around one uinput virtual mouse device."""

    def __init__(self, ui):
        self._ui = ui
        self._lock = threading.Lock()
        self._scroll_stop = None
        self._scroll_thread = None
        self._move_stops = {}                # layer name -> Event
        self._move_threads = {}              # layer name -> Thread

    def _emit(self, ev_type, code, value):
        with self._lock:                     # main thread + repeat thread
            self._ui.write(ev_type, code, value)
            self._ui.syn()

    def button_down(self, btn=e.BTN_LEFT):
        self._emit(e.EV_KEY, btn, 1)   # press

    def button_up(self, btn=e.BTN_LEFT):
        self._emit(e.EV_KEY, btn, 0)   # release

    def scroll(self, amount, horizontal=False):
        """amount is in detents; > 0 = up/right, amount < 0 = down/left.

        Fractional detents (e.g. SCROLL_REPEAT_SPEED = 0.5) go out only as
        hi-res events, so repeat scrolling stays smooth instead of being
        truncated to zero. Whole detents also emit the classic REL_WHEEL /
        REL_HWHEEL event, matching real wheel hardware and keeping legacy
        clients that ignore hi-res working.
        """
        if horizontal:
            _wheel, hi_wheel = e.REL_HWHEEL, e.REL_HWHEEL_HI_RES
        else:
            _wheel, hi_wheel = e.REL_WHEEL, e.REL_WHEEL_HI_RES
        self._emit(e.EV_REL, hi_wheel, round(amount * HI_RES))

    def move(self, dx, dy):
        """Relative pointer move in pixels (+y is down)."""
        if dx:
            self._emit(e.EV_REL, e.REL_X, dx)
        if dy:
            self._emit(e.EV_REL, e.REL_Y, dy)

    def scroll_hold(self, amount, horizontal=False):
        """One notch now, then keep scrolling until scroll_release()."""
        self.scroll_release()
        self.scroll(amount, horizontal)
        stop = threading.Event()
        self._scroll_stop = stop

        def loop():
            if stop.wait(SCROLL_REPEAT_DELAY):
                return
            while not stop.wait(SCROLL_REPEAT_INTERVAL):
                self.scroll(SCROLL_REPEAT_SPEED * amount, horizontal)

        self._scroll_thread = threading.Thread(target=loop, daemon=True)
        self._scroll_thread.start()

    def scroll_release(self):
        if self._scroll_stop is not None:
            self._scroll_stop.set()
        if self._scroll_thread is not None:
            self._scroll_thread.join(timeout=0.5)
        self._scroll_stop = None
        self._scroll_thread = None

    def move_hold(self, name, dx, dy):
        """One step now, then keep moving until move_release(name).

        Keyed by layer name so pressing several keypad keys (e.g. kp2+kp3)
        keeps independent repeaters running for a diagonal.
        """
        self.move_release(name)
        self.move(dx, dy)
        stop = threading.Event()
        self._move_stops[name] = stop

        def loop():
            if stop.wait(MOVE_REPEAT_DELAY):
                return
            while not stop.wait(MOVE_REPEAT_INTERVAL):
                self.move(dx, dy)

        thread = threading.Thread(target=loop, daemon=True)
        self._move_threads[name] = thread
        thread.start()

    def move_release(self, name):
        stop = self._move_stops.pop(name, None)
        thread = self._move_threads.pop(name, None)
        if stop is not None:
            stop.set()
        if thread is not None:
            thread.join(timeout=0.5)

    def move_release_all(self):
        for name in list(self._move_stops):
            self.move_release(name)


class DryRunMouse:
    """Stand-in for --stdin testing: prints instead of touching /dev/uinput."""

    def button_down(self, btn=e.BTN_LEFT):
        print(f"[dry] button down btn={btn}")

    def button_up(self, btn=e.BTN_LEFT):
        print(f"[dry] button up btn={btn}")

    def scroll(self, amount, horizontal=False):
        print(f"[dry] scroll {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def move(self, dx, dy):
        print(f"[dry] move REL_X {dx:+d} REL_Y {dy:+d}")

    def scroll_hold(self, amount, horizontal=False):
        print(f"[dry] scroll hold {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def scroll_release(self):
        print("[dry] scroll stop")

    def move_hold(self, name, dx, dy):
        print(f"[dry] move hold {name} REL_X {dx:+d} REL_Y {dy:+d}")

    def move_release(self, name):
        print(f"[dry] move stop {name}")

    def move_release_all(self):
        print("[dry] move stop all")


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
    elif name in MOVES:                           # numpad, numlock off
        dx, dy = MOVES[name]
        mouse.move_hold(name, dx, dy)
        return f"move ({dx:+d}, {dy:+d}) hold"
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
    MOUSE_BUTTONS = set()                             # button layers currently down
    try:
        for line in source:
            print(f"[RAW] {line}")
            ev = parse_line(line)
            if not ev:
                continue
            kind, name = ev
            if kind == "+":
                if name in MOUSE_BUTTONS:             # already down: keep it that way
                    continue
                action = on_layer_enter(mouse, name)
                if action:
                    if name in MOUSE_BUTTONS:
                        MOUSE_BUTTONS.add(name)
                    print(f"[action] +{name} -> {action}")
                else:
                    print(f"[ignore] +{name}")
            elif kind == "-":
                MOUSE_BUTTONS.discard(name)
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
        for name in sorted(MOUSE_BUTTONS):
            on_layer_exit(mouse, name)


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
