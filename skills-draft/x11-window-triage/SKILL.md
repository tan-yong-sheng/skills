---
name: x11-window-triage
description: >-
  Use when you need to see and steer the real GUI on an X11 desktop - find
  which window has focus, identify a window by class or title, capture a
  screenshot of it, click a specific spot, or read a window's properties.
  Covers wmctrl, xdotool, xprop, xwininfo and import, plus the traps
  (10x10 utility windows, stale ids, geometry vs screen coordinates).
metadata:
  version: 1.0.1
  created: "2026-12-14"
  updated: "2026-12-25"
  distinct_from: "linux-browser-keyboard-recovery (that one is the keyboard recovery runbook; this one is the general toolkit for looking at and driving windows)"
---

# X11 Window Triage

Looking at a GUI you cannot see is guesswork. This is the toolkit for
observing and steering windows on an X11 desktop without a screenshot tool
that hides state.

Learned while diagnosing a dead keyboard in Brave on Linux Mint 22.3 /
XFCE on 2026-12-14.

## The tools

| Need | Command |
|---|---|
| List all windows with class, title, desktop | `wmctrl -lx` |
| Window with input focus | `xdotool getwindowfocus getwindowname` |
| Currently active window (per EWMH) | `xprop -root _NET_ACTIVE_WINDOW` |
| Find windows by class or title | `xdotool search --class brave` |
| Read a window's properties | `xprop -id <wid>` |
| Geometry and position | `xdotool getwindowgeometry <wid>` |
| Detailed window info | `xwininfo -id <wid>` |
| PID behind a window | `xdotool getwindowpid <wid>` |
| Screenshot one window | `import -window <wid> /tmp/x.png` |
| Screenshot the whole screen | `import -window root /tmp/x.png` |
| Activate / focus a window | `xdotool windowactivate --sync <wid>` |
| Click at a window-relative point | `xdotool mousemove --window <wid> <x> <y> click 1` |
| Type text at the focused window | `xdotool type --delay 120 "text"` |

`import` comes from ImageMagick. `xwd` also works but needs conversion:
`xwd -root | convert xwd:- out.png`.

## Traps

### The 10x10 utility window

`xdotool search --class X` returns more than the visible application.
Browsers create a hidden 10x10 "utility" window:

```
88080385 brave Window 88080385   Position: 10,10   Geometry: 10x10
```

It matches the class but is not the browser window you want. Filter by
geometry, or pick the window whose title is meaningful:

```bash
xdotool search --class brave | while read w; do
  echo "$w | $(xdotool getwindowname $w) | $(xdotool getwindowgeometry $w | tr '\n' ' ')"
done
```

### Geometry is window-relative

`xdotool mousemove --window <wid> <x> <y>` uses coordinates relative to the
window's top-left, which is what you want. A raw `xdotool mousemove <x> <y>`
uses screen coordinates. Check the window position with
`xdotool getwindowgeometry` before mixing the two.

### Activation is asynchronous

`xdotool windowactivate` returns before the WM has granted focus. Use
`--sync`, then verify:

```bash
xdotool windowactivate --sync <wid>
xdotool getwindowfocus getwindowname
```

### The focused window may not be the active window

`xdotool getwindowfocus` reports the X input focus; `xprop -root
_NET_ACTIVE_WINDOW` reports the EWMH active window. They can disagree,
especially when a modal or override-redirect window is up. Check both when
the distinction matters.

### Stale window ids

Between two commands a window can be destroyed. A vanished id shows up as
`xdotool: window id ... does not exist` or a `BadWindow` error. Re-enumerate
rather than retrying the old id.

### Title changes

`xdotool getwindowname` reads the current title. A browser tab change
rewrites it. Prefer matching on the window **class** for anything that must
survive a navigation.

## Reading a window's properties

`xprop -id <wid>` is where the interesting flags live:

```
_NET_WM_STATE(ATOM) = _NET_WM_STATE_FOCUSED     <- focus is here
WM_STATE(WM_STATE):
        window state: Normal
        icon window: 0x429c400
_NET_WM_PID(CARDINAL) = 1390032                  <- the owning process
WM_CLASS(STRING) = "brave-browser", "Brave-browser"
```

Use `_NET_WM_PID` to connect a window to a process, then inspect that
process's environment and file descriptors - that is how a window's IME
settings and its owning automation tool get found.

## Driving the mouse

Clicks keep working in Chromium on Linux while the keyboard is dead there,
so the mouse is the reliable channel for placing focus:

```bash
xdotool windowactivate --sync <wid>
xdotool mousemove --window <wid> 500 70 click 1
```

Capture before and after a change to verify the click landed where you
intended.

## Screenshot and look

Do not just capture - read the image back. The screenshot is the ground
truth for what the user sees, and it catches things that window properties
cannot (a modal, a toast, a focus ring).

```bash
import -window <wid> /tmp/shot.png
```

Then view `/tmp/shot.png`. Delete it once you are done, along with every
other throwaway diagnostic artifact.

## A triage loop that works

1. Enumerate windows with class and title.
2. Identify the target by title, not by class alone.
3. `windowactivate --sync`, then confirm focus.
4. Capture a screenshot and read it.
5. Act (click, type, send a key).
6. Capture again and read it to confirm the effect.
7. Clean up the captures.
