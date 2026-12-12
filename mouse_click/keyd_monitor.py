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

Restart the monitor after editing the file. When the listener exits (Ctrl-C,
closed terminal, keyd stream dies) it replaces /etc/keyd/default.conf with
reset.conf and runs `keyd reload`, which clears every layer so no button is
left stuck down. This also removes the bindings, so re-run keyd_monitor.sh
to use the mode again.

Access: the daemon socket /var/run/keyd.socket is root:keyd and creating
the virtual mouse needs /dev/uinput, so either run with sudo or join the
groups:

    sudo usermod -aG keyd,input $USER    # 'uinput' on some distros; re-login

Test the parser without the daemon or /dev/uinput (dry run, no events sent):

    printf '+L_F1\\n-L_F1\\n+L_S_F3\\n' | ./keyd_monitor.py --stdin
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
BUTTONS = {
    "F1": e.BTN_LEFT,
    "F2": e.BTN_RIGHT,
}

# Layers that keep scrolling while the key is held.
SCROLLS = {"F3", "F4", "S_F3", "S_F4"}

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

# Hold-to-repeat timing for scroll (seconds).
SCROLL_REPEAT_DELAY = float(_need(_scroll, "repeat_delay"))
SCROLL_REPEAT_INTERVAL = float(_need(_scroll, "repeat_interval"))
SCROLL_REPEAT_SPEED = float(_need(_scroll, "repeat_speed"))

# Hi-res wheel unit: 120 units = one detent (REL_WHEEL_HI_RES convention).
HI_RES = int(_need(_scroll, "hi_res"))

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


class KEY_STATE(Enum):
    UP = "+"
    DOWN = "-"


class REPEAT_TYPE(Enum):
    SCROLL = "scroll"
    NONE = "none"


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


class VirtualMouse:
    """Thin wrapper around one uinput virtual mouse device."""

    def __init__(self, ui):
        self._ui = ui
        self.scroll_repeater = ScrollRepeater(ui)
        self.scroll_repeater.start()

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

    def close(self):
        self.scroll_repeater.shutdown()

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

    def button_down(self, btn=e.BTN_LEFT):
        print(f"[dry] button down btn={btn}")

    def button_up(self, btn=e.BTN_LEFT):
        print(f"[dry] button up btn={btn}")

    def scroll(self, amount, horizontal=False):
        print(f"[dry] scroll {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def scroll_hold(self, amount, horizontal=False):
        print(f"[dry] scroll hold {'HWHEEL' if horizontal else 'WHEEL'} {amount:+g}")

    def scroll_release(self):
        print("[dry] scroll stop")

    def close(self):
        pass

    def reset_keyd_layers(self):
        print("[dry] cat reset.conf > /etc/keyd/default.conf + keyd reload")


def on_layer_enter(mouse, name):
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
    return None


def on_layer_exit(mouse, name):
    """Release whatever a layer started (button up / stop scrolling)."""
    btn = BUTTONS.get(name)
    if btn is not None:
        mouse.button_up(btn)
        return "left button up" if name == "F1" else "right button up"
    if name in SCROLLS:
        mouse.scroll_release()
        return "scroll stop"
    return None


def run(source, mouse):
    held = set()                             # button layers currently down
    try:
        for line in source:
            ev = parse_line(line)
            if not ev:
                continue
            kind, name = ev
            if kind == "+":
                if name in held:             # already down: keep it that way
                    continue
                action = on_layer_enter(mouse, name)
                if action:
                    if name in BUTTONS:
                        held.add(name)
                    print(f"[action] +{name} -> {action}")
                else:
                    print(f"[ignore] +{name}")
            elif kind == "-":
                held.discard(name)
                action = on_layer_exit(mouse, name)
                if action:
                    print(f"[action] -{name} -> {action}")
            else:  # '/'
                print(f"[layout] {name}")
    finally:
        # Never leave a button stuck down or a scroll repeating if the
        # stream dies mid-hold.
        mouse.scroll_release()
        for name in sorted(held):
            on_layer_exit(mouse, name)
        # Clear keyd's layers unconditionally (no toggled-layer check): a
        # stuck scroll or button is worse than a redundant reload.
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
