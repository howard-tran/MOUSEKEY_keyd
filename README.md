# About

This project has 2 branches (2 folders):

+ `mouse_click`
  + Click and scroll are handled by the Function keys. Pointer movement stays on your trackpad.
+ `mouse_full`
  + Same Function-key click and scroll as `mouse_click`, plus pointer movement on the arrow keys.
  + Movement is a keyd toggle layer, switched on/off with `Alt+F1`.

## Table of contents

- [How to use ?](#how-to-use-)
  - [`mouse_click`](#mouse_click)
  - [`mouse_full`](#mouse_full)
- [Why i made this ?](#why-i-made-this-)
  - [Acceleration formula](#acceleration-formula)
  - [My new approach](#my-new-approach)
- [Requirements](#requirements)
- [Architecture](#architecture)
  - [File structure](#file-structure)
  - [Repeater](#repeater)
- [Mouse mode](#mouse-mode)
  - [`mouse_click` mode](#mouse_click-mode)
  - [`mouse_full` mode](#mouse_full-mode)
    - [Click and scroll](#click-and-scroll)
    - [Pointer movement](#pointer-movement)
- [Use CLIs](#useful-CLIs)
- [Testing the listener without keyd](#testing-the-listener-without-keyd)
- [Vibe coding specs](#vibe-coding-specs)

# How to use ?

Each mode has a launcher that installs its keyd config, restarts keyd, and runs
the monitor with `sudo`. Stop the monitor with `Ctrl+C`: on exit it resets the
keyd config, so no layer is left toggled on.

## `mouse_click`

```sh
sudo ./mouse_click/keyd_monitor.sh
```

Click and scroll on the Function keys; pointer movement stays on your trackpad.

| Key | Action |
|-----|--------|
| `F1` | Left button - click on tap, drag while held |
| `F2` | Right button - click on tap, drag while held |
| `F3` | Scroll down - one notch, repeats while held |
| `F4` | Scroll up - one notch, repeats while held |
| `Shift+F3` | Scroll right, repeats while held |
| `Shift+F4` | Scroll left, repeats while held |

## `mouse_full`

```sh
sudo ./mouse_full/keyd_monitor.sh
```

Everything from `mouse_click`, plus pointer movement on the arrow keys.

| Key | Action |
|-----|--------|
| `F1` / `F2` | Left / right button - click on tap, drag while held |
| `F3` / `F4` | Scroll down / up - repeats while held |
| `Shift+F3` / `Shift+F4` | Scroll right / left - repeats while held |
| `Alt+F1` | Toggle pointer movement layer on/off |
| `Arrow keys` | Move pointer one step, repeats while held |
| `Shift+Arrow` | Move pointer with the fast step |
| `Shift+Ctrl+Arrow` | Move pointer with the huge step (3-5 steps full screen) |

While the movement layer is on, the arrow keys move the pointer instead of the
text caret. Two arrows held together move diagonally. The speed is picked from
the modifiers held at key down and stays fixed for that hold.

# Requirements

+ Linux with [`keyd`](https://github.com/rvaiya/keyd) installed and running.
+ Python 3 (the monitor uses `match`) and `python-evdev`.
+ Permission to read `/var/run/keyd.socket`, create `/dev/uinput` devices, and write `/etc/keyd/default.conf`. The launchers run the monitor with `sudo`
  + Otherwise join the groups once and re-login:
  ```sh
  sudo usermod -aG keyd,input $USER    # 'uinput' on some distros
  ```
+ Disable adaptive acceleration profile
  + <img src="./docs/image.png" width=600>
  <!-- + ![alt text](./docs/image.png) -->

# Why i made this ?

I get lots of thing done using vim back then in college. Vim is cool but in professional work my stack have to be expanded, i need to use many tools to get the things done. Vim help me focus because i do not have to look at cursor all the time, but learning too much shortcuts + aesthetic setup also narrow me down to only using 1 tool. The balance of both word: mouse key.

## Acceleration formula

The default mouse key on OS move based on gradual acceleration. The longer your hold the faster the speed. The lenovo trackpoint offer similiar mechanism, the harder you press the faster pointer move.
The acceleration formula on XFCE desktop
```py
accel_delay = 3       # 3ms
repeat_interval = 11  # 11ms
accel_time = 43       # 43ms
max_speed = 43        # 43px / sec
accel_profile = 0     # curve

accel_base    = 1     # default
ev_start      = time.monotonic() # now
accel_factor  = 1 + (accel_profile / 1000)

def step_left(mouse):
  now = time.monotonic()
  step_count = (now - ev_start) // repeat_interval
  step = accel_base * (max_speed / accel_time) * (step_count ** accel_factor)
  return min(step, maxspeed)

x -= step_left(mouse)

```

Formula analysis
```
==========
accel_factor  = 1 + (accel_profile / 1000)
r = step_count ** accel_factor

Suppose step_count = 2
if accel_profile = -100  -> r ~ 1.8    -> Increase speed more gradually
if accel_profile = 0     -> r = 2      -> Increase speed by step precisely
if accel_profile = 100   -> r ~ 2.14   -> Increase speed more aggressively

==========
r = max_speed / accel_time
-> accel_time < max_speed   -> r > 1  -> Quicker to achieve max_speed
-> accel_time > max_speed   -> r < 1  -> Slower to achieve max_speed
-> accel_time = max_speed   -> r = 1  -> Linear acceleration

==========
If i want longer gradual mouse move speed
-> increase {accel_time, max_speed} on accel_time == max_speed
-> set accel_profile within [-500, -100]

If i want aggressive mouse move speed
-> decrease {accel_time, max_speed} on accel_time == max_speed
-> set accel_profile within [100, 500]
```

## My new approach

The acceleration formula is beautiful dynamically but in practical use it has too much movement, which do not align with my 1st purpose trying to reduce movement navigating through my desktop environment.
My approach: repeat move at the same pace, use modifier key (ctrl, shift) to increase the pace.

# Architecture

`keyd` is a well known virtual keyboard daemon for Linux, the best alternative to Windows' AutoHotkey. When `keyd` is installed your system has a new virtual keyboard device. This project uses `keyd` only to define layers, then listens for layer changes from the `keyd listen` process:

![Architecture: keyd.conf → keyd daemon → keyd_monitor.py → virtual mouse, with keyd reload on exit](docs/architecture.svg)

The keyd config maps keys to named layers (`layer(L_F1)`, `toggle(MOUSE_ARROW)`, ...), but leaves every layer body empty. The Python monitor reads the `+NAME` / `-NAME` enter/exit lines from `keyd listen` and translates them into evdev events on one virtual mouse, so no `xdotool` is needed.


## File structure

+ `keyd.conf` - key bindings installed at `/etc/keyd/default.conf`.
+ `mouse_key.yaml` - tunables, loaded at startup by a small built-in YAML subset reader (no PyYAML).
+ `reset.conf` - a blank keyd config. On exit the monitor writes it over `/etc/keyd/default.conf` and runs `keyd reload`, so no toggle layer can be left on (and the arrow keys swallowed) by a dead listener.
+ `keyd_monitor.py` - the listener described below.
+ `keyd_monitor.sh` - installs `keyd.conf`, restarts keyd, and runs the monitor with `sudo`.

## Repeater

Repeat behaviour (scroll, and pointer movement in `mouse_full`) is driven by `Repeater` objects: each one is a message queue drained by its own loop thread at a fixed interval. A `DOWN` event repeats on every tick once its delay has elapsed; an `UP` event cancels the matching events queued before it, while a new hold queued after it keeps running. Both modes emit one `SYN` per tick for everything they wrote.

An example of a repeater move the mouse diagonally.

![Diagonal movement through one repeater: two DOWN events share a queue, each tick emits REL_X and REL_Y with one SYN, and an UP drops only its own direction](docs/repeater-diagonal.svg)

# Mouse mode

## `mouse_click` mode

| Key | Action |
|-----|--------|
| `F1` | Left button - held while the key is held, released on key up |
| `F2` | Right button - held while the key is held, released on key up |
| `F3` | Scroll down - one notch on press, repeats while held |
| `F4` | Scroll up - one notch on press, repeats while held |
| `Shift+F3` | Scroll right - repeats while held |
| `Shift+F4` | Scroll left - repeats while held |

Because button down/up follow the layer enter/exit, a quick tap is a normal click and holding the key drags (select text, move windows, ...).

This mode has an unexpected functionality on KDE Plasma: while the mouse is moving, you can't scroll. This is a great feature to save your attention. This behaviour happens because each mouse event comes from a different device: `keyd` does not support mapping mouse move events. The behavior depends on how your desktop handles the OS and its input stack.

Difference mouse event source: `sudo libinput debug-events`
```
sudo libinput debug-events
event4   POINTER_MOTION          +0.131s         0.88/ -1.76 ( +1.00/ -2.00)
event4   POINTER_MOTION          +0.138s         0.00/ -0.88 ( +0.00/ -1.00)
event4   POINTER_MOTION          +0.145s         0.00/ -1.76 ( +0.00/ -2.00)
event4   POINTER_MOTION          +0.152s         0.88/ -0.88 ( +1.00/ -1.00)
event4   POINTER_MOTION          +0.167s         0.00/ -0.88 ( +0.00/ -1.00)
event4   POINTER_MOTION          +0.188s         0.85/ -0.85 ( +1.00/ -1.00)
event4   POINTER_MOTION          +0.224s         0.00/ -0.67 ( +0.00/ -1.00)
event22  POINTER_SCROLL_WHEEL    +0.937s       vert 15.00/120.0* horiz 0.00/0.0 (wheel)
event22  POINTER_SCROLL_WHEEL    +2.882s       vert 15.00/120.0* horiz 0.00/0.0 (wheel)
```

Timings and scroll speed live in `mouse_click/mouse_key.yaml`; the file is
commented inline.

## `mouse_full` mode

Same click and scroll as `mouse_click`, plus pointer movement.

### Click and scroll

| Key | Action |
|-----|--------|
| `F1` | Left button - held while the key is held, released on key up |
| `F2` | Right button - held while the key is held, released on key up |
| `F3` | Scroll down - repeats while held |
| `F4` | Scroll up - repeats while held |
| `Shift+F3` | Scroll right - repeats while held |
| `Shift+F4` | Scroll left - repeats while held |

### Pointer movement

`Alt+F1` toggles the `MOUSE_ARROW` layer (left or right Alt; keyd binds right Alt as the `altgr` layer). While it is on, the arrow keys move the pointer instead of moving the text caret:

| Key | Movement |
|-----|----------|
| `Left` | `x - dx` |
| `Right` | `x + dx` |
| `Down` | `y + dy` |
| `Up` | `y - dy` |

One step is sent on key down, then the movement repeats after a short delay while the key stays down. Holding two direction keys moves diagonally: each direction is its own repeat type, so their repeats run together.

The step size is chosen from the modifier layers that are down at key down and stays fixed for the whole hold (press again to change speed):

| Modifiers at key down | Step |
|-----------------------|------|
| none | `step_x` / `step_y` |
| `Shift` | `fast_step_x` / `fast_step_y` |
| `Shift+Ctrl` | `fastest_step_x` / `fastest_step_y` |

Step sizes and repeat timings live in `mouse_full/mouse_key.yaml` alongside the same `scroll` block; the file is commented inline.

# Testing the listener without keyd

`--stdin` feeds fake `keyd listen` lines through the same parser and dispatch with a dry-run mouse that prints instead of touching `/dev/uinput`

```sh
printf '+L_F1\n-L_F1\n+L_S_F3\n' | ./mouse_click/keyd_monitor.py --stdin
```

For `mouse_full`, add modifier and movement lines:

```sh
printf '+MOUSE_ARROW\n+shift\n+L_left\n-L_left\n-shift\n-MOUSE_ARROW\n' \
  | ./mouse_full/keyd_monitor.py --stdin
```

# Useful CLIs

```sh
keyd monitor # monitor all the key
keyd listen # only monitor the keyd conf
libinput debug-events # debug event
```

# Vibe coding specs

| Spec | Value |
|------|-------|
| Agent | `claude-code` |
| Model | `deepseek-v4.1-flash` |
| Provider | OpenCode |
| Cost | 1.13$ |
| Prompts | `prompt/` |