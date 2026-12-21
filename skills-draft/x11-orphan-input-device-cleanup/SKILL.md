---
name: x11-orphan-input-device-cleanup
description: >-
  Use when X11 shows virtual input devices (CUA, ydotoold, XTEST masters) that
  no live process owns, or when a GUI automation run left a keyboard grab
  that diverts key events. Finds the owning process via /dev/uinput, tells
  live devices from orphans, and removes only the orphans.
metadata:
  version: 1.0.0
  created: "2026-12-14"
  updated: "2026-12-14"
  distinct_from: "linux-browser-keyboard-diagnosis (decides whether the browser or the desktop is at fault; this skill removes the leftover devices)"
---

# X11 Orphan Input Device Cleanup

GUI automation creates virtual X input devices: a **master keyboard** and a
**master pointer**, each with an XTEST slave. They normally disappear with
their owner. When the owner is killed - a crashed agent session, a closed
terminal, a `kill -9` - the master can stay attached to the core keyboard.
That orphan can hold an X grab, and a grabbed keyboard looks exactly like a
dead keyboard: the mouse still works, native apps sometimes still type, and
one application (usually a browser) receives nothing.

Learned cleaning up 13 stale `cua-driver mcp` processes and their orphaned
X input masters on Linux Mint 22.3 / X11 on 2026-12-14.

## Find the devices

```bash
xinput --list --short
```

A virtual device looks like this:

```
| CUA v1.ik0mJ2adbXUq3CX_AEYCGA... pointer | id=16 | [master pointer (17)]
|   -> CUA ... XTEST pointer                | id=18 | [slave pointer (16)]
| CUA v1.ik0mJ2adbXUq3CX_AEYCGA... keyboard | id=17 | [master keyboard (16)]
|   -> CUA ... XTEST keyboard                | id=19 | [slave keyboard (17)]
```

(the real output uses box-drawing characters for the tree; the tree is
flattened here on purpose)

Note the master ids: **16** (pointer) and **17** (keyboard). The slave ids
go away with the master.

## Tell live devices from orphans

`ps` on the tool's name is not enough - the process may have a different
`comm` than its cmdline, and it may be gone while the device remains. Use
`/proc` directly:

```bash
# Which process owns /dev/uinput (the usual creator of virtual devices)?
for p in /proc/[0-9]*/fd; do
  for f in $p/*; do
    t=$(readlink "$f" 2>/dev/null)
    case "$t" in *"/dev/uinput"*) echo "${p%/fd} :: $t";; esac
  done
done 2>/dev/null | sort -u

# Is any live process running the tool that owns a virtual device?
for p in /proc/[0-9]*/exe; do
  t=$(readlink "$p" 2>/dev/null)
  case "$t" in *cua-driver*|*ydotoold*) echo "${p%/exe} -> $t";; esac
done 2>/dev/null
```

Reading the result:

| `xinput --list` shows | `/proc` scan shows | Verdict |
|---|---|---|
| CUA devices | a live `cua-driver` process | **live** - leave it, or kill the process and then the device |
| CUA devices | nothing | **orphan** - remove the master |
| `ydotoold virtual device` | `ydotoold` alive (owns `/dev/uinput`) | **live** - this is the legitimate helper, leave it |

## Remove the orphans

Remove the **master**, which takes its slaves with it. `xinput remove-master`
is the command; there is no `xinput remove`.

```bash
xinput remove-master 17   # keyboard master
xinput remove-master 16   # pointer master
```

Verify:

```bash
xinput --list --short | grep -c CUA   # expect 0
```

Notes on the command:

- `xinput --remove 16` does **not** exist and prints the usage text. The
  correct form is `xinput remove-master <id>`.
- Removing one master can take the other with it. In practice removing
  the keyboard master (17) also cleared the pointer master (16), and the
  follow-up `remove-master 16` failed with *"unable to find device '16'"*.
  Re-run `xinput --list --short` between removals rather than assuming the
  ids still hold, and treat "unable to find device" as success, not failure.

## Order of operations

1. Kill the owning processes **first**, if any are still alive. Removing the
   device out from under a live process leaves it writing to a dead fd.
2. Then remove the orphaned masters.
3. Then confirm with `xinput --list --short`.

## Do not remove these

- The **virtual core** keyboard and pointer (ids 2 and 3) and their XTEST
  slaves (4 and 5). They are the X server's own mechanism and removing them
  breaks `xdotool`, `xset`, and every tool that synthesises input.
- The **real** hardware devices: `AT Translated Set 2 keyboard` (the laptop
  keyboard), `MSFT0002 ... Touchpad` / `Mouse`, `PS/2 Generic Mouse`.
- `ydotoold virtual device` when `ydotoold` is alive. It is the intended
  automation helper and holds `/dev/uinput` legitimately.

## Verify the fix

Re-test typing in the application that was failing. If it still fails, the
orphan grab was not the cause - continue with
`linux-browser-keyboard-diagnosis`.
