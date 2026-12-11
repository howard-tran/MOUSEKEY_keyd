
"""

I want to change the design of mouse_full/keyd_monitor.py

timer_thread = threading.Timer(delay_sec, my_event_handler, args=("Hello, world!",))

Change the repeat design
I want 2 repeater
+ (ScrollRepeater : Repeater): repeat scroll
+ (MouseMoveRepeater : Repeater): repeat mouse move

Eech repeater have 2 things
+ A message queue
+ A loop thread with repeat interval

This is pseudocode
"""

from dataclasses import dataclass
from enum import Enum
import threading
from collections.abc import Callable

SCROLL_REPEAT_DELAY = 0
SCROLL_REPEAT_INTERVAL= 0
SCROLL_REPEAT_SPEED = 0
MOVE_REPEAT_DELAY = 0
MOVE_REPEAT_INTERVAL= 0

class KEY_STATE(Enum):
    UP      = "+"
    DOWN    = "-"

class REPEAT_TYPE(Enum):
    SCROLL      = "scroll"
    MOVE_UP     = "move_up"
    MOVE_DOWN   = "move_down"
    MOVE_LEFT   = "move_left"
    MOVE_RIGHT  = "move_right"
    NONE        = "none"

    @classmethod
    def from_name(cls, name):
        match name:
            case "kp1"  : return REPEAT_TYPE.MOVE_LEFT
            case "kp3"  : return REPEAT_TYPE.MOVE_RIGHT
            case "kp2"  : return REPEAT_TYPE.MOVE_DOWN
            case "kp5"  : return REPEAT_TYPE.MOVE_UP
            case _      : return REPEAT_TYPE.NONE

class UInput: # mock up class
    def syn(self): pass

@dataclass
class REPEAT_EVENT:
    key_state: KEY_STATE
    type: REPEAT_TYPE
    callback: Callable[[], None]

class Repeater:
    def __init__(self, repeat_interval, ui : UInput):
        self.events: list[REPEAT_EVENT] = []
        self.repeat_interval = repeat_interval
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=self.thread_callback, daemon=True
        )
        self.ui = ui

    def thread_callback(self):
        while not self.stop.wait(self.repeat_interval):
            top_idx = len(self.events) - 1
            if self.events:
                top_ev = self.events[top_idx]
                if top_ev.key_state == KEY_STATE.UP:
                    self.events = [
                        ev 
                        for ev in self.events 
                        if ev.key_state == KEY_STATE.DOWN and ev.type == top_ev.type
                    ]
                looped = False
                for ev in self.events:
                    if ev.type == REPEAT_TYPE.NONE: continue
                    looped |= True
                    ev.callback()

                if looped:
                    self.ui.syn()

    def add_event(self, event: REPEAT_EVENT):
        self.events.append(event)

    def start(self): self.thread.start()

class VirtualMouse:
    def __init__(self, ui : UInput):
        self._ui = ui
        self.scroll_repeater = Repeater(SCROLL_REPEAT_INTERVAL, ui)
        self.move_repeater = Repeater(MOVE_REPEAT_INTERVAL, ui)
        self.scroll_repeater.start()
        self.move_repeater.start()

    # Remove the lock logic
    def _emit(self, ev_type, code, value):
        self._ui.write(ev_type, code, value)
        self._ui.syn()

    # Remove the lock logic
    def _emit_no_syn(self, ev_type, code, value):
        self._ui.write(ev_type, code, value)
    
    def scroll(self, amount, horizontal=False): pass
    def move(self, dx, dy): pass

    def scroll_hold(self, amount, horizontal=False):
        self.scroll_release()
        self.scroll(amount, horizontal)
        
        def repeat():
            self.scroll_repeater.add_event(
                REPEAT_EVENT(
                    KEY_STATE.DOWN, 
                    REPEAT_TYPE.SCROLL,
                    lambda: self.scroll(amount * SCROLL_REPEAT_SPEED, horizontal))
            )
        
        threading.Timer(SCROLL_REPEAT_DELAY, repeat).start()

    def scroll_release(self):
        self.scroll_repeater.add_event(
            REPEAT_EVENT(
                KEY_STATE.UP,
                REPEAT_TYPE.SCROLL,
                lambda: None
            )
        )
    
    def move_hold(self, name, dx, dy):
        self.move_release(name)
        self.move(dx, dy)
        def repeat():
            self.move_repeater.add_event(
                REPEAT_EVENT(
                    KEY_STATE.DOWN,
                    REPEAT_TYPE.from_name(name),
                    lambda: self.move(dx, dy)
                )
            )

        threading.Timer(MOVE_REPEAT_DELAY, repeat)

    def move_release(self, name):
        self.move_repeater.add_event(
            REPEAT_EVENT(
                KEY_STATE.UP,
                REPEAT_TYPE.from_name(name),
                lambda: None
            )
        )