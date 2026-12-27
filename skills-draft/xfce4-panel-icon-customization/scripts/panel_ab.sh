#!/bin/bash
# Safely restart the XFCE panel and capture the panel strip.
# Usage: panel_ab.sh <output.png>
#
# Why this exists instead of `xfce4-panel --restart`: on this machine
# --restart killed the panel and nothing brought it back. This asks the panel
# to quit, waits for the session manager to respawn it, and only launches one
# manually if nothing came back.
#
# The strip is captured at full screen width, so an x in the image is the same
# x on screen. profile_args.py relies on that, and it is why the panel strip
# must not be cropped to a narrow region before profiling.
set -u
out="$1"

if pgrep -x xfce4-panel >/dev/null; then
    xfce4-panel --quit
fi

for _ in $(seq 1 10); do
    pgrep -x xfce4-panel >/dev/null && break
    sleep 1
done

if ! pgrep -x xfce4-panel >/dev/null; then
    (xfce4-panel >/tmp/panel_start.log 2>&1 &)
    sleep 3
fi

pgrep -x xfce4-panel >/dev/null || { echo "PANEL NOT RUNNING"; exit 1; }

# Wait for the panel window itself, not just the process.
for _ in $(seq 1 10); do
    wid=$(xdotool search --onlyvisible --name xfce4-panel 2>/dev/null | head -1)
    [ -n "${wid:-}" ] && break
    sleep 1
done

if [ -n "${wid:-}" ]; then
    eval "$(xdotool getwindowgeometry --shell "$wid")"
else
    WIDTH=1920
    HEIGHT=41
    Y=1039
fi

screen_w=$(xdotool getdisplaygeometry | awk '{print $1}')
band_h=$((HEIGHT + 9))
band_y=$((Y - 9))

import -window root -crop "${screen_w}x${band_h}+0+${band_y}" +repage "$out"
identify "$out"
