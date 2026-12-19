#!/usr/bin/env bash

# The vim mouse-key layer, Alt+CapsLock-TOGGLE edition

# Alt+CapsLock -> TOGGLE mouse mode: press once for mouse mode ON (capslock
#              LED lights), press again for OFF (LED off, everything
#              released). AltGr counts as Alt. CapsLock alone is inert and
#              the key never types CapsLock in this mode.
# \         -> in mouse mode: left button toggle (first press holds it
#              down, next press releases it; survives key and layer exit,
#              released when mouse mode toggles off)
#              outside mouse mode: types a plain backslash
# [         -> left button  (held -> down, released -> up; tap = click)
# ]         -> right button (tap = click, hold = drag)
# Alt+F1    -> TOGGLE click-arm: while armed, plain F1/F2 presses are
#              momentary left/right button clicks; a second Alt+F1 disarms
#              (unarmed, F1/F2 type themselves)
#
# Vim navigation keys (always passed to the listener):
# mode on  -> h/l/k/j and the arrow keys move the pointer
#             (shift = fast, shift+control = fastest)
#             u/i/o/p scroll left/down/right/up (repeat while held)
# mode off -> the matching key is re-emitted (h/l/k/j/u/i/o/p type
#             normally, arrows navigate as usual, [ ] type plain
#             brackets, \ types a plain backslash)

# Mouse events are emitted through evdev /dev/uinput (no xdotool),
# which is why the monitor runs as root here. The capslock LED mirrors
# the toggle state by executing two compiled helpers, bin/on and bin/off,
# built below from caplock_led_on.cpp / caplock_led_off.cpp; they write
# the brightness of every /sys/class/leds *::capslock device, and the
# kernel mirrors the LED state across keyboards.

# Options:
#   --DKB=on   Disable the built-in keyboard: install disable_builtin.rules
#              as a udev rule (libinput ignores "AT Translated Set 2
#              keyboard") AND uncomment the "-0001:0001" exclusion in the
#              INSTALLED copy of keyd.conf so keyd skips it too
#              (./keyd.conf keeps it commented).
#   --DKB=off  (default) Keep the built-in keyboard: remove the udev rule,
#              reload/trigger so libinput picks the device back up, and
#              install keyd.conf with the exclusion still commented.

DKB="off"
for arg in "$@"; do
    case "$arg" in
        --DKB=on)  DKB="on"  ;;
        --DKB=off) DKB="off" ;;
        -h|--help) echo "usage: $0 [--DKB=on|off]"; exit 0 ;;
        *) echo "usage: $0 [--DKB=on|off]" >&2; exit 1 ;;
    esac
done

set -euo pipefail
sudo -v

pushd "$(dirname "${BASH_SOURCE[0]}")" > /dev/null

# Build the capslock LED helpers the monitor executes (bin/on, bin/off).
mkdir -p ./bin
g++ -O2 -Wall -std=c++17 -o ./bin/on  ./caplock_led_on.cpp
g++ -O2 -Wall -std=c++17 -o ./bin/off ./caplock_led_off.cpp

UDEV_RULE=/etc/udev/rules.d/a7f3c92e-disable-internal-keyboard.rules
if [ "$DKB" = "on" ]; then
    # libinput drops the built-in keyboard; keyd gets the same device
    # excluded via the ids line below.
    sudo sh -c "cat ./disable_builtin.rules > $UDEV_RULE"
    sudo udevadm control --reload-rules
    sudo udevadm trigger
    # keyd ignores the device too: uncomment the exclusion, but only in
    # the deployed config -- ./keyd.conf itself keeps "# -0001:0001".
    sed 's/^[[:space:]]*#[[:space:]]*-0001:0001/-0001:0001/' ./keyd.conf \
        | sudo tee /etc/keyd/default.conf > /dev/null
else
    sudo rm -f "$UDEV_RULE"
    sudo udevadm control --reload-rules
    sudo udevadm trigger
    sudo cp ./keyd.conf /etc/keyd/default.conf
fi

sudo systemctl status keyd --no-pager
sudo systemctl restart keyd

sudo chmod +x ./keyd_monitor.py
sudo cp ./keyd_monitor.py /usr/local/bin/keyd_monitor.py
# The monitor resolves bin/{on,off} next to its own file.
sudo mkdir -p /usr/local/bin/bin
sudo cp ./bin/on ./bin/off /usr/local/bin/bin/
sudo /usr/local/bin/keyd_monitor.py

popd > /dev/null
