#!/usr/bin/env bash

# The F1..F4 mouse layer

# F1      -> left button (held while key held, released on key up)
# F2      -> right button (held while key held, released on key up)
# F3      -> scroll down (one notch on press, repeats while held)
# F4      -> scroll up (one notch on press, repeats while held)
# shift+F3 -> scroll right (repeats while held)
# shift+F4 -> scroll left (repeats while held)
#
# Numpad (toggled by NumLock):
# NumLock on  -> kp1/kp2/kp3/kp5 keep their normal digits
# NumLock off -> kp1 -> move left, kp3 -> move right
#                kp2 -> move down, kp5 -> move up (repeats while held)

# Mouse events are emitted through evdev /dev/uinput (no xdotool),
# which is why the monitor runs as root here.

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
