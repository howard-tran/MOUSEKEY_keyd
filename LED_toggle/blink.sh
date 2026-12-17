#!/usr/bin/env bash
# Alternately run ./on and ./off every second. Ctrl-C to stop.
sudo -v
cd "$(dirname "$0")" || exit 1

RATE="5.0"
while true; do
    echo "[ON] LED"
    ./on
    xdotool key h
    sleep $RATE
    echo "[OFF] LED"
    ./off
    xdotool key h
    sleep $RATE
done
