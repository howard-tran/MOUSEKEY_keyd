#!/usr/bin/env bash
# Alternately run ./on and ./off every second. Ctrl-C to stop.
sudo -v
cd "$(dirname "$0")" || exit 1

RATE="1.0"
while true; do
    echo "[ON] LED"
    ./on
    xdotool key shift
    xdotool key ctrl
    xdotool key alt
    sleep $RATE
    echo "[OFF] LED"
    ./off
    xdotool key shift
    xdotool key ctrl
    xdotool key alt
    sleep $RATE
done
