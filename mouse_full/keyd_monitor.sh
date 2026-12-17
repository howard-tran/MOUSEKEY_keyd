#!/usr/bin/env bash

# The vim mouse-key layer, CapsLock-TOGGLE edition

# CapsLock  -> TOGGLE mouse mode: press once for mouse mode ON (capslock
#              LED lights), press again for OFF (LED off, everything
#              released). The key never types CapsLock in this mode.
# 0         -> in mouse mode: left button toggle (first press holds it
#              down, next press releases it; survives key and layer exit,
#              released when mouse mode toggles off)
#              outside mouse mode: types a plain 0
# -         -> left button  (held -> down, released -> up; tap = click)
# =         -> right button (tap = click, hold = drag)
#
# Vim navigation keys (always passed to the listener):
# mode on  -> h/l/k/j and the arrow keys move the pointer
#             (shift = fast, shift+control = fastest)
#             u/i/o/p scroll left/down/right/up (repeat while held)
# mode off -> the matching key is re-emitted (h/l/k/j/u/i/o/p type
#             normally, arrows navigate as usual, -/= act as plain
#             minus/equal, 0 types 0)

# Mouse events are emitted through evdev /dev/uinput (no xdotool),
# which is why the monitor runs as root here. The capslock LED mirrors
# the toggle state through /sys/class/leds/*capslock*/brightness of the
# virtual (keyd) keyboards; the kernel mirrors it to the physical ones.

set -euo pipefail
sudo -v

pushd "$(dirname "${BASH_SOURCE[0]}")" > /dev/null

sudo systemctl status keyd --no-pager
sudo cp ./keyd.conf /etc/keyd/default.conf
sudo systemctl restart keyd

sudo chmod +x ./keyd_monitor.py
sudo cp ./keyd_monitor.py /usr/local/bin/keyd_monitor.py
sudo /usr/local/bin/keyd_monitor.py

popd > /dev/null
