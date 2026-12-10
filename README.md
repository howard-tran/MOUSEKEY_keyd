
# About

This project has 2 branchs (2 folders)
+ `mouse_click`
  + You can move your mouse using your trackpad. Click and scroll will be handled by Function key.
  + For best experience, disable scrolling and tap-to-click from your OS's trackpad setting.
+ `mouse_full`
  + Mouse click + scroll is handled by Function key.
  + Mouse move is handled by numpad, toggle by numlock.

# Architecture

`keyd` is a well known virtual keyboard daemon for linux, the best alternative to Window's Autohotkey. When `keyd` is installed your system has a new virtual keyboard device.
Use `keyd` as a virtual keyboard device to map keystroke then listen to layer changes event from `keyd listen` process.

# `mouse_click` mode

| Key | Action |
|-----|--------|
| `F1` | Left button — held while key held, released on key up |
| `F2` | Right button — held while key held, released on key up |
| `F3` | Scroll down — one notch on press, repeats while held |
| `F4` | Scroll up — one notch on press, repeats while held |
| `Shift+F3` | Scroll right — repeats while held |
| `Shift+F4` | Scroll left — repeats while held |

This mode has an unexpected functionality on KDE plasma desktop: while the mouse is moving, you can't scroll. This is a great feature to save your attention. This behavior happen due to different devices of each mouse event. `keyd` does not support mapping mouse move event, as a result we have mouse move and mouse scroll happened in different devices. This will depends your desktop OS, how it handle physical signals from different devices.

# `mouse_full` mode

Same as `mouse_click`, plus numpad pointer movement toggled by NumLock.

| Key | NumLock on | NumLock off |
|-----|------------|-------------|
| `KP1` | `1` | move left (`x - dx`) |
| `KP2` | `2` | move down (`x, y + dy`) |
| `KP3` | `3` | move right (`x + dx`) |
| `KP5` | `5` | move up (`x, y - dy`) |

Movement repeats while the key is held: one step on press (`dx = dy = 1` pixel,
tunable via `DX` / `DY`), then continuous movement after a short delay.
NumLock toggles a keyd layer (`togglem(L_NUMLOCK, numlock)`),
so the physical NumLock LED and the kernel's own keypad digits stay in sync.

# Is this a vibe coding project ?

No!