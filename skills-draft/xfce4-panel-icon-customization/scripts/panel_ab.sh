#!/bin/bash
# Safely restart the XFCE panel and capture the panel strip.
# Usage: panel_ab.sh <output.png>
#
# Why this exists instead of `xfce4-panel --restart`: on this machine
# --restart killed the panel and nothing brought it back. This asks the panel
# to quit, waits for the old process to actually exit, waits for the session
# manager to respawn it, and only launches one manually if nothing came back.
#
# The strip is captured at full screen width, so an x in the image is the same
# x on screen. profile_args.py relies on that, and it is why the panel strip
# must not be cropped to a narrow region before profiling.
set -u
out="$1"

# PIDs of the panel that is running now. `xfce4-panel --quit` returns before
# the process has gone, so without this list the wait below can accept the
# dying process and skip the fallback launch, leaving the panel stopped.
old_pids=$(pgrep -x xfce4-panel | tr '\n' ' ')

if [ -n "$old_pids" ]; then
    xfce4-panel --quit
    for _ in $(seq 1 10); do
        alive=0
        for pid in $old_pids; do
            kill -0 "$pid" 2>/dev/null && alive=1
        done
        [ "$alive" -eq 0 ] && break
        sleep 1
    done
    for pid in $old_pids; do
        if kill -0 "$pid" 2>/dev/null; then
            echo "OLD PANEL PID $pid STILL RUNNING - aborting before capture"
            exit 1
        fi
    done
fi

# Now wait for the session manager to respawn the panel.
for _ in $(seq 1 10); do
    pgrep -x xfce4-panel >/dev/null && break
    sleep 1
done

if ! pgrep -x xfce4-panel >/dev/null; then
    (xfce4-panel >/tmp/panel_start.log 2>&1 &)
    sleep 3
fi

pgrep -x xfce4-panel >/dev/null || { echo "PANEL NOT RUNNING"; exit 1; }

# Find the panel strip window.
#
# `xdotool search --name xfce4-panel` matches on the window title, and any
# window whose title merely contains that string matches too - a browser tab
# showing a page about the panel, for example. Match the window CLASS and
# require the dock type instead: only the real panel strip has both.
find_panel_window() {
    local w
    for w in $(xdotool search --class xfce4-panel 2>/dev/null); do
        if xprop -id "$w" _NET_WM_WINDOW_TYPE 2>/dev/null |
           grep -q '_NET_WM_WINDOW_TYPE_DOCK'; then
            printf '%s\n' "$w"
            return 0
        fi
    done
    return 1
}

# Wait for the panel window itself, not just the process.
for _ in $(seq 1 10); do
    wid=$(find_panel_window)
    [ -n "${wid:-}" ] && break
    sleep 1
done

# No fallback geometry: a strip taken at coordinates from another desktop
# layout would not contain the panel, and would look like a successful
# capture of nothing.
if [ -z "${wid:-}" ]; then
    echo "PANEL WINDOW NOT FOUND - cannot locate the panel to capture"
    exit 1
fi

eval "$(xdotool getwindowgeometry --shell "$wid")"

screen_w=$(xdotool getdisplaygeometry | awk '{print $1}')
band_h=$((HEIGHT + 9))
band_y=$((Y - 9))
# The band starts 9px above the panel top so the strip shows a little
# wallpaper. A panel at the very top of the screen clamps to 0, which moves
# the panel top to strip y=0 instead of y=9.
[ "$band_y" -lt 0 ] && band_y=0

echo "panel window $wid at ${X},${Y} ${WIDTH}x${HEIGHT}; strip band ${screen_w}x${band_h}+0+${band_y}"

if ! import -window root -crop "${screen_w}x${band_h}+0+${band_y}" +repage "$out"; then
    echo "CAPTURE FAILED"
    exit 1
fi
identify "$out"
