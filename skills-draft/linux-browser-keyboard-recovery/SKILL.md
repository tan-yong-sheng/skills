---
name: linux-browser-keyboard-recovery
description: >-
  Use when the keyboard works in native Linux apps but is dead in a Chromium
  browser (Chrome, Brave, Edge, Chromium) - typing and Ctrl+F / Ctrl+L do
  nothing while the mouse still works. Counts the X11 master keyboards, removes
  the extra master left behind by GUI automation, verifies the browser by
  reading the omnibox back, and stops it from recurring.
metadata:
  version: 1.0.0
  created: "2026-12-25"
  updated: "2026-12-25"
  distinct_from: "x11-window-triage (general toolkit for looking at and driving windows; this one is the keyboard recovery runbook)"
  sources:
    - "cua-driver LINUX.md, section 'Master pairs' (read 2026-12-25): driver-side pooling behaviour and the CUA_DRIVER_RS_REMOVE_MPX_MASTERS opt-out"
---

# Linux Browser Keyboard Recovery

A keyboard that is dead only in a browser is not a dead keyboard. On X11 the
usual cause is a **second master keyboard** left on the display by GUI
automation. Chromium-family browsers stop receiving key events when one
exists; native apps, the mouse, and everything else keep working.

The runbook below is ordered by cost. The first command answers the question
in about a second.

## Fast path

```bash
xinput --list --short | grep -c "master keyboard"
```

| Count | Meaning | Next |
|---|---|---|
| `1` | No extra master. This is not the cause. | "Other causes" |
| `2` or more | Extra master keyboard present. This is the cause. | "Remove the extra master" |

Then: relaunch the browser (Chromium reads the input device list at startup),
verify with "Verify the browser", and prevent a recurrence with "Stop it
recurring".

## Symptom shape

- Typing in the browser does nothing. No characters appear.
- Browser accelerators (Ctrl+F, Ctrl+L, Ctrl+T) do nothing.
- The mouse still works in the same window.
- Native apps (terminal, file manager, text editor) still type normally.

## Why the extra master breaks the browser

Chromium-family browsers take key events from the X core keyboard. When a
second master keyboard is registered on the display, core key events stop
reaching the browser. Native GTK and Qt apps keep working, so the keyboard
looks healthy and the browser looks broken.

Proven on this machine (Linux Mint 22.3, X11, Chrome and Brave) on
2026-12-25 with a controlled A/B, same browser, same test, one variable:

| Master keyboards | Typing into the omnibox |
|---|---|
| 1 (core only) | The text arrived; the clipboard read back `kbtest` |
| 2 (core + one extra) | Nothing arrived; the clipboard was empty |

The extra master is created by GUI automation. cua-driver takes an XInput2
master pointer and master keyboard pair for its background input sessions;
when a session ends the pair is parked and kept for the lifetime of the X
server, because removing a master device crashes running Qt 6.5+ clients
(QTBUG-146876). The parked pair is the extra master keyboard.

Driver-side detail and the opt-out live in cua-driver's own docs:
`LINUX.md`, section "Master pairs".

## Identify the extra master

```bash
xinput --list --short
```

A virtual pair looks like this (the real output draws a tree; flattened here):

```
| CUA v1.<id> pointer | id=16 | [master pointer (17)]
| CUA v1.<id> keyboard | id=17 | [master keyboard (16)]
| ydotoold virtual device | id=13 | [slave pointer (2)]
| ydotoold virtual device | id=14 | [slave keyboard (3)]
```

The name carries the creator: `CUA ...` is cua-driver, `ydotoold virtual
device` is ydotool. `ydotoold` registers a *slave* on the core keyboard, not
an extra master, so it does not cause this symptom.

**Liveness trap.** Do not decide a device is stale by asking whether the
tool's process is alive. On 2026-12-25 the CUA pair was parked by a driver
whose daemon had exited while `cua-driver mcp` client processes were still
running. Ask about the daemon, not the client:

```bash
cua-driver status
```

"daemon is not running" plus a CUA master keyboard on the display means a
stale parked pair. It stays there until the X server restarts.

## Remove the extra master

Remove the **master**; its slaves go with it.

Risk first: removing a master device can crash running Qt 6.5+ apps
(QTBUG-146876). Find them by their libraries, not by their process names -
`ps | grep qt` misses every Qt app whose name says nothing about Qt:

```bash
grep -l "libQt" /proc/[0-9]*/maps 2>/dev/null | cut -d/ -f3 | sort -u
```

Each pid printed is a process with Qt mapped. Close those applications before
removing the master.

```bash
xinput remove-master <keyboard-master-id>    # e.g. 17
```

- There is no `xinput --remove`. That form prints the usage text.
- Removing the keyboard master can take the pointer master with it. If the
  second removal reports "unable to find device '16'", the pair already went:
  that is success, not a failure.
- Re-run `xinput --list --short` between removals instead of assuming ids.

If closing a Qt app is not acceptable, logging out and back in clears every
master device at once, including the extra one.

Verify:

```bash
xinput --list --short | grep -c "master keyboard"   # expect 1
```

## Relaunch and verify the browser

Chromium reads the input device list at startup. A browser that was already
running keeps dropping keys after the fix. Quit it fully (every window and the
background process) and relaunch it.

Read the value back. The window title does **not** include omnibox text, so
the title is not a signal.

Use a fresh string for every run. A clipboard that still holds an older value
means the test failed, or never ran - reporting it as a pass is the one
mistake this runbook cannot make.

Check the focus before typing and again before the copy. A keystroke that
lands in the wrong window is worse than one that lands nowhere, because
`xdotool` sends to whatever holds the focus at that moment:

```bash
run="kbtest-$(date +%s)"
wid=<chrome-window-id>             # from: wmctrl -l
prev=$(xdotool getwindowfocus)
xdotool windowactivate --sync "$wid"
[ "$(xdotool getwindowfocus)" = "$wid" ] || echo "focus did not land on the browser"
xdotool key --clearmodifiers ctrl+l
sleep 0.5                          # the omnibox takes the focus a moment later
xdotool type --delay 80 "$run"
[ "$(xdotool getwindowfocus)" = "$wid" ] || echo "focus moved while typing"
xdotool key --clearmodifiers ctrl+a
xdotool key --clearmodifiers ctrl+c
xclip -selection clipboard -o      # expect: exactly $run
xdotool windowactivate --sync "$prev"
```

"target STRING not available" means the clipboard is empty, which means the
keystrokes did not arrive. Any value other than `$run` is a failure too, and
so is a clipboard still holding the string of an earlier run.

Measured on 2026-12-25: three runs of the plain sequence, two failures. One
dropped its first character - the text was typed before the omnibox had the
focus. One went to another window entirely: the copy never reached the
clipboard and the window that held the focus was a terminal, not the browser.
That is why the snippet checks the focus instead of assuming it.

Control test, to show the desktop keyboard path is fine and to rule out a
stuck key: type the same text into a native app and read it back (a text
editor saved to a file and then read is unambiguous).

**Correction to an earlier version of this skill.** It stated that Chromium
on Linux ignores XTEST-synthesized key events, so a negative `xdotool type`
result in a browser proves nothing. That is false for plain `xdotool type`,
which is XTEST: on 2026-12-25 the same test typed into Chrome, and the
clipboard read back `kbtest`. The earlier "nothing happens" observation was the
extra master keyboard, not a Chromium policy. `xdotool key --window <id>` is
a different path (synthetic events a browser can reject) and was not tested.

## Stop it recurring

The driver-side fix, in cua-driver's words (LINUX.md, "Master pairs"): with
`CUA_DRIVER_RS_REMOVE_MPX_MASTERS=1` in the driver's environment, pairs are
removed when a session ends or idles instead of being parked for the X server
lifetime, and a driver start also removes pairs left behind by a driver that
is gone. Only the value `1` turns it on and it is read once per process, so
the driver has to be restarted to pick it up.

The flag trades one problem for another: removal now happens automatically, so
the Qt 6.5+ crash risk (QTBUG-146876) moves from a step the operator takes
deliberately to something that happens at the end of every session. Run the
same `libQt` check as in "Remove the extra master" before turning it on. If
one of those applications has to stay open, leave the flag off and remove the
master by hand instead.

Set it in the environment of the process that owns the runtime, because that
is the process that reads it.

Claude Code MCP server, in `~/.claude.json`:

```json
"cua-driver": {
  "type": "stdio",
  "command": "/home/<user>/.local/bin/cua-driver",
  "args": ["mcp"],
  "env": {
    "DO_NOT_TRACK": "1",
    "CUA_DRIVER_RS_REMOVE_MPX_MASTERS": "1"
  }
}
```

A standalone daemon:

```bash
CUA_DRIVER_RS_REMOVE_MPX_MASTERS=1 cua-driver serve
```

Restart Claude Code, or otherwise respawn the MCP server, after editing.
Driver processes started before the edit keep the old pooling behaviour.

Which process owns the runtime decides where the variable goes:

- Bare `cua-driver mcp` on Linux and Windows owns its runtime in that same
  process, so the MCP server's environment is the runtime's environment.
  Respawning the MCP server is enough.
- `cua-driver mcp --socket <endpoint>` proxies to a daemon that owns the
  runtime. The variable has to be in that daemon's environment and the daemon
  has to be restarted; respawning the client changes nothing.
- A `cua-driver serve` daemon serves CLI calls as well. Same rule: set it
  where the daemon starts, then restart the daemon.

Trade-off to state up front: with the flag on, the pair still exists for the
whole life of an active session, so a Chromium browser stays keyboard-dead
while a driver session is open. Keep sessions short, end the session when the
work is done, and prefer the CDP-based browser tools for browser work - they
do not inject through the X11 master keyboard.

## Other causes

Only if the master-keyboard count is 1.

### A wedged ibus IME client

Chromium on Linux reads `GTK_IM_MODULE=ibus` and `XMODIFIERS=@im=ibus` and
routes key events, including browser accelerators, through the GTK IM context.
A broken ibus X11 input context makes the browser swallow everything while
native apps keep working.

```bash
ibus engine                       # "No engine is set." = wedged
ibus list-engine | grep -i xkb:us # is a Latin engine available?
gdbus introspect --session --dest org.freedesktop.IBus \
  --object-path /org/freedesktop/IBus
```

Failure signals: `ibus engine` prints "No engine is set.", and `gdbus
introspect` returns "Object does not exist at path /org/freedesktop/IBus"
(the daemon runs but never exported its object, so clients wait for a context
that never arrives).

Repair:

```bash
ibus restart
ibus engine                       # should now report e.g. xkb:us::eng
```

If the engine keeps reverting to a CJK engine, pin it:

```bash
ibus engine xkb:us::eng
gsettings set org.freedesktop.ibus.general preload-engines "['xkb:us::eng']"
```

Permanent bypass for a browser that stays broken:

```bash
GTK_IM_MODULE=xim XMODIFIERS= brave
```

### Desktop-wide

Only if the native-app control test also failed.

```bash
xinput --query-state 11     # AT Translated Set 2 keyboard: any key=down?
xinput --query-state 3      # virtual core keyboard
xset q | head -20           # XKB indicators: stuck Caps/Num/Scroll
setxkbmap -print            # expected: pc+us (or the user's layout)
```

- A key stuck at `down` explains everything, including "my browser ignores
  Ctrl". Release it with `xdotool keyup <key>`.
- A switched XKB group explains "letters come out wrong", not "nothing
  happens".
- No stuck modifier and no input at all: suspect an active X input grab, then
  the IME daemon.

## Cleanup

- Delete throwaway browser profiles after testing (each one is about 175 MB):
  `rm -rf /tmp/<profile-dir>`.
- Close the test browser you launched; do not leave it running.
- Never touch the user's real browser profile.

## Reporting

Say what was measured, not what was inferred:

- Name the environment: "VERIFIED (Linux Mint 22.3, X11, Chrome 159, Brave
  159)", "UNVERIFIED - cause not reproduced", "BUILT ONLY".
- Report the count of master keyboards before and after, and the value read
  back from the browser.
- Say which step is unproven instead of implying the whole chain is proven.
