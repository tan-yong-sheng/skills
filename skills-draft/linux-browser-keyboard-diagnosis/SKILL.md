---
name: linux-browser-keyboard-diagnosis
description: >-
  Use when the physical keyboard works in native apps but appears dead in a
  Chromium-family browser (Chrome, Brave, Edge, Chromium) on Linux - typing
  does nothing, Ctrl+F / Ctrl+L / Ctrl+T do nothing, but the mouse still
  works and other applications still type. Covers IME (ibus) client
  failures, X keyboard grabs from automation tooling, and the test that
  separates a broken browser from a broken desktop.
metadata:
  version: 1.0.0
  created: "2026-12-14"
  updated: "2026-12-14"
  distinct_from: "x11-orphan-input-device-cleanup (removes leftover virtual input devices; this skill decides whether to remove them); simlock-setup (fleet connectivity, unrelated)"
---

# Linux Browser Keyboard Diagnosis

A keyboard that is dead only in a browser is almost never a hardware or
driver problem. On Linux, Chromium handles keyboard input through a
different path than native toolkits, and that path has two classic failure
modes: a wedged **IME (ibus) client**, and an **X keyboard grab** left behind
by automation tooling.

Learned diagnosing "my keyboard can no longer type anything to my browser
anymore, like ctrl+f" on Linux Mint 22.3 / X11 / Brave 159 on 2026-12-14.

## Symptom shape

- Typing in the browser does nothing. No characters appear.
- Browser accelerators (Ctrl+F, Ctrl+L, Ctrl+T) do nothing.
- The mouse still works in the same window.
- Native apps (terminal, file manager) still type normally.

That combination is the signature of the browser's input path being broken,
not the keyboard.

## The decisive first test

Type into a **native** app in the same session (terminal, Thunar, text
editor) while the browser has focus.

- **Native app also dead** -> the desktop keyboard path is broken. Go to
  "Desktop-wide causes" below.
- **Native app types fine** -> the fault is inside the browser's input
  path. Go to "Browser-side causes" below.

Do not skip this. It costs one keystroke and halves the search space.

## Browser-side causes

### 1. A wedged ibus IME client (most common)

Chromium on Linux reads `GTK_IM_MODULE=ibus` and `XMODIFIERS=@im=ibus` and
routes key events - including browser accelerators - through the GTK IM
context. If the ibus X11 input context is broken, the browser swallows
everything while native apps (which often use the raw X path) keep working.

```bash
ibus engine                       # "No engine is set." = wedged
ibus list-engine | grep -i xkb:us # is there a Latin engine available?
gdbus introspect --session --dest org.freedesktop.IBus \
  --object-path /org/freedesktop/IBus
```

Failure signals:

- `ibus engine` prints *"No engine is set."*
- `gdbus introspect` on `org.freedesktop.IBus` returns
  `Object does not exist at path "/org/freedesktop/IBus"` - the daemon is
  running but never exported its object, so clients wait for a context that
  never arrives.

Repair:

```bash
ibus restart
ibus engine                       # should now report e.g. xkb:us::eng
```

If the engine keeps reverting to a CJK engine (pinyin, libpinyin,
sunpinyin), keys will look "swallowed" again. Pin it:

```bash
ibus engine xkb:us::eng
gsettings set org.freedesktop.ibus.general preload-engines "['xkb:us::eng']"
```

Permanent bypass for a browser that stays broken:

```bash
GTK_IM_MODULE=xim XMODIFIERS= brave
```

### 2. An X keyboard grab from automation tooling

Agents and GUI automation create **virtual X input devices** (master
keyboard + master pointer). If the owning process dies without cleaning
up, the virtual master stays attached to the core keyboard and can hold a
grab that diverts key events from the focused window. The mouse keeps
working, which is exactly why this looks like "the browser is broken".

```bash
xinput --list --short
```

Look for devices whose name does not correspond to a live process:
`CUA ... keyboard`, `ydotoold virtual device`, `Virtual XTEST keyboard`.

```bash
# Which process owns /dev/uinput (the usual creator of virtual devices)?
for p in /proc/[0-9]*/fd; do
  for f in $p/*; do
    t=$(readlink "$f" 2>/dev/null)
    case "$t" in *"/dev/uinput"*) echo "${p%/fd} :: $t";; esac
  done
done 2>/dev/null | sort -u

# Is any live process still running the tool that owns a virtual device?
for p in /proc/[0-9]*/exe; do
  t=$(readlink "$p" 2>/dev/null)
  case "$t" in *cua-driver*|*ydotoold*) echo "${p%/exe} -> $t";; esac
done 2>/dev/null
```

A device with no owning process is an orphan. Remove it - see
`x11-orphan-input-device-cleanup`.

## Desktop-wide causes

Only if the native-app test also failed.

```bash
xinput --query-state 11     # AT Translated Set 2 keyboard: any key=down?
xinput --query-state 3      # virtual core keyboard
xset q | head -20           # XKB indicators: stuck Caps/Num/Scroll
setxkbmap -print            # expected: pc+us (or the user's layout)
```

- A key stuck at `down` explains everything, including "my browser ignores
  Ctrl". Fix by releasing it: `xdotool keyup <key>`.
- A switched XKB group explains "letters come out wrong", not "nothing
  happens".
- `xset q` showing *no* stuck modifier but no input at all: check whether an
  X input grab is active, then suspect the IME daemon.

## Testing inside the browser: know the trap

**Chromium on Linux ignores XTEST-synthesized key events.** `xdotool type`
into Chrome or Brave produces nothing even on a perfectly healthy browser.
A negative result there proves nothing.

Also true for `xdotool key --window <id>` (the synthetic-event path), which
bypasses the server's normal event routing entirely.

So:

- Do **not** use `xdotool type` to conclude "the browser is broken".
- Use it only as a positive control: if a **native** app shows the typed
  characters, the input path is alive.
- The load-bearing evidence for a browser-side fault is the **physical**
  keyboard failing in the browser while native apps still type.

Clicks and mouse movement are reliable in Chromium, so use them to place
focus precisely before a human retypes:

```bash
xdotool windowactivate --sync <wid>
xdotool mousemove --window <wid> <x> <y> click 1
```

## Isolation test: a fresh browser instance

Launch a browser with a throwaway profile. If the fresh instance also
ignores the keyboard, the fault is in the browser binary, the desktop, or
the IME - not the user's profile or extensions.

```bash
google-chrome --user-data-dir=/tmp/kbtest --no-first-run --no-default-browser-check &
```

To test whether the IME is the cause, launch without the IM variables:

```bash
env -u XMODIFIERS -u GTK_IM_MODULE \
  google-chrome --user-data-dir=/tmp/kbtest2 --no-first-run
```

## Reading the browser's environment

```bash
for p in $(pgrep -f "brave --disable-gpu-sandbox"); do
  tr '\0' '\n' < /proc/$p/environ | grep -iE "GTK_IM|XMODIFIERS|INPUT_METHOD|DISPLAY"
done
```

Compare against a known-good browser process. If the broken instance has
`GTK_IM_MODULE=ibus` and a healthy one does not (or the reverse), that is
the difference.

## Recovery checklist

1. `ibus restart`, confirm `ibus engine` reports a Latin engine.
2. Remove orphaned virtual input devices (see the companion skill).
3. Restart the browser.
4. If still broken, launch it with `GTK_IM_MODULE=xim XMODIFIERS=`.
5. Delete throwaway profiles and diagnostic artifacts afterwards.

## Cleanup discipline

Throwaway profiles are large (a fresh Chrome profile is ~175 MB). Delete
them:

```bash
rm -rf /tmp/kbtest /tmp/kbtest2 /tmp/bravetest
```

Remove screenshots and logs created for diagnosis in the same pass. A
throwaway artifact left behind is a future confusion, not evidence.

## Reporting

State plainly what was measured and what was inferred. Separate:

- **Measured**: what the commands actually printed.
- **Inferred**: the causal story connecting the measurements.

And name the limit of the evidence. Example: *"Chromium ignores XTEST
events, so my in-browser typing test is uninformative; the user's report
that the physical keyboard fails in the browser is the load-bearing
evidence."*
