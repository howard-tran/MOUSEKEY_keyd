#!/usr/bin/env bash

# The vim mouse-key layer, Alt+CapsLock-TOGGLE edition

# Alt+CapsLock -> TOGGLE mouse mode: press once for mouse mode ON (capslock
#              LED lights), press again for OFF (LED off, everything
#              released). AltGr counts as Alt. CapsLock alone is inert and
#              the key never types CapsLock in this mode.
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
# the toggle state by executing two compiled helpers, bin/on and bin/off,
# built below from caplock_led_on.cpp / caplock_led_off.cpp; they write
# the brightness of every /sys/class/leds *::capslock device, and the
# kernel mirrors the LED state across keyboards.

set -euo pipefail
sudo -v

pushd "$(dirname "${BASH_SOURCE[0]}")" > /dev/null

# Build the capslock LED helpers the monitor executes (bin/on, bin/off).
mkdir -p ./bin
g++ -O2 -Wall -std=c++17 -o ./bin/on  ./caplock_led_on.cpp
g++ -O2 -Wall -std=c++17 -o ./bin/off ./caplock_led_off.cpp

sudo systemctl status keyd --no-pager
sudo cp ./keyd.conf /etc/keyd/default.conf
sudo systemctl restart keyd

sudo chmod +x ./keyd_monitor.py
sudo cp ./keyd_monitor.py /usr/local/bin/keyd_monitor.py
# The monitor resolves bin/{on,off} next to its own file.
sudo mkdir -p /usr/local/bin/bin
sudo cp ./bin/on ./bin/off /usr/local/bin/bin/
sudo /usr/local/bin/keyd_monitor.py

popd > /dev/null
