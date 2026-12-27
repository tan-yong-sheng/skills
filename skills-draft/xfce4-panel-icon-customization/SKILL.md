---
name: xfce4-panel-icon-customization
description: >-
  Use when you need to change how XFCE panel (systray / notification area)
  icons are laid out or spaced - icons crammed together, two icons sharing one
  slot, icons in more than one row, wanting a small gap between icons, or
  adding your own app to the panel tray. Also use when a panel icon looks
  wrong after "sudo apt upgrade" or a panel restart, or when you need to tell
  whether a panel change survived a package upgrade. Covers the XFCE 4.18
  systray plugin's two rendering paths, the xfconf single-row flag, the user
  GTK stylesheet route for icon padding, and how to verify the result on a
  live panel.
metadata:
  version: 1.0.3
  created: "2026-12-27"
  updated: "2026-12-28"
  distinct_from: "x11-window-triage (that one is the general toolkit for looking at and driving windows; this one is the XFCE panel systray layout and appearance)"
  sources:
    - url: "https://gitlab.xfce.org/xfce/xfce4-panel/-/raw/xfce4-panel-4.18.4/plugins/systray/sn-button.c"
      sha: "46fe978e32b8192c5af1da3e14f86b81d970278a"
      synced: "2026-12-27"
      role: reference
    - url: "https://gitlab.xfce.org/xfce/xfce4-panel/-/raw/xfce4-panel-4.20.0/plugins/systray/sn-button.c"
      sha: "24db0e814dce98808f82a2439a0bc9d656e37cad"
      synced: "2026-12-27"
      role: reference
---

# XFCE Panel Icon Customization

An XFCE panel tray icon is not one thing. The systray plugin renders two
kinds of icon through two different code paths, and they respond to
different controls. Most confusion here comes from changing a setting that
only affects one path and expecting it to affect both.

Learned while fixing panel icon spacing on Linux Mint 22.3 / XFCE 4.18.4 /
GTK 3.24.41 on 2026-12-27.

## The one thing to understand first

`xfce4-panel` loads a single plugin, `libsystray.so`, but it contains two
independent rendering paths:

| Path | Source files | What it draws | How to control it |
|---|---|---|---|
| Legacy XEmbed | `systray-box.c`, `systray-socket.c` | Real X windows reparented into the panel | `square-icons` only - the spacing itself is compile-time |
| StatusNotifierItem (SNI) | `sn-box.c`, `sn-button.c`, `sn-item.c` | Icons the plugin paints itself | `single-row`, `square-icons`, `icon-size` |

A legacy icon is an actual X window sitting inside the panel. An SNI icon is
pixels the plugin draws. This is why CSS padding moves one and not the other,
and why the two kinds look inconsistent next to each other.

### Which kind is which, on your panel

Do not guess. Ask the panel. This machine has one panel, `panel-1`, but a
second display can add `panel-2`, so enumerate rather than assume:

```bash
# The systray plugin's own id, per panel (do not hardcode it)
for panel in $(xfconf-query -c xfce4-panel -l | grep -oE '^/panels/panel-[0-9]+' | sort -u); do
  ids=$(xfconf-query -c xfce4-panel -p "$panel/plugin-ids" 2>/dev/null | grep -E '^[0-9]+$')
  for id in $ids; do
    xfconf-query -c xfce4-panel -l | grep -q "^/plugins/plugin-$id/single-row$" \
      && echo "$panel systray plugin id = $id"
  done
done
```

Use the id that comes back for the panel you care about. Below, `$SYSTRAY`
stands for that id (`8` on this machine):

```bash
SYSTRAY=8

# What the plugin knows about
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/known-items        # SNI apps
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/known-legacy-items  # XEmbed apps
```

The `known-items` list holds SNI app identifiers (D-Bus service names,
`io.github.WoxLauncher.Wox`), `known-legacy-items` holds XEmbed window
titles (`networkmanager applet`, `ibus panel`). A name in `known-legacy-items`
can be stale - the app may have exited - so cross-check against what is
actually running.

The ground truth for "is this icon a real X window" is the panel's own window
tree. Only legacy icons appear as children:

```bash
# The panel strip window: WM_CLASS is xfce4-panel and the window type is DOCK.
panel_window() {
    for w in $(xdotool search --class xfce4-panel); do
        xprop -id "$w" _NET_WM_WINDOW_TYPE 2>/dev/null |
            grep -q _NET_WM_WINDOW_TYPE_DOCK && { echo "$w"; return; }
    done
}

panel_window | xargs -I{} xwininfo -id {} -tree | grep -E '^\s+0x'
```

Do not use `xdotool search --name xfce4-panel` for this. It matches on the
window title, and any window whose title merely contains that string matches
too - a browser tab showing a page about the panel, for example. Match the
class and the dock type instead; only the real panel strip has both.

Each legacy icon shows up as a named child (`"IBus Panel"`,
`"NetworkManager Applet"`, `"printer-queue-indicator"`). SNI icons show up
as unnamed `1x1` placeholders with no window of their own, because the
plugin is painting them.

## Task: force every icon onto one row

Two icons can appear to share one slot because the plugin is drawing the SNI
items on a grid. In `sn_config_get_dimensions()` (`sn-config.c`):

```c
hx_size = MIN (icon_size + 2, panel_size);
nrows = single_row ? 1 : MAX (1, panel_size / hx_size);
hy_size = panel_size / nrows;
```

`nrows` is how many rows the grid has, and `sn-box.c` places items
round-robin across them (`row = (row + 1) % nrows`). With `nrows` at 2, two
SNI icons land in the same column and look crowded even though each has a
slot.

The fix is one xfconf property, which is what the plugin's own UI calls
"Force single row":

```bash
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/single-row -s true
```

The property id (`$SYSTRAY`, `8` here) is per machine. Find it with the
enumeration loop above; never hardcode it, because a different panel or a
plugin removal renumbers it.

This is the fix for "why are these two icons sharing a space". It does not
change legacy icons at all - they always had one slot each.

## Task: add a small gap between icons

This is the change most people actually want, and it has a hard limit.

### What works: SNI icons, via a user stylesheet

Upstream attaches this provider directly to each button's own style context
(`sn-button.c`, `sn_button_init`):

```c
css_provider = gtk_css_provider_new ();
gtk_css_provider_load_from_data (css_provider,
                                 "#sn-button {"
                                   "padding: 0px;"
                                   "border-width: 0px;"
                                 "}", -1, NULL);
gtk_style_context_add_provider (GTK_STYLE_CONTEXT (gtk_widget_get_style_context (GTK_WIDGET (button))),
                                GTK_STYLE_PROVIDER (css_provider),
                                GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
```

That zeroes the padding, which is why SNI icons sit flush against each other.
A user stylesheet in `~/.config/gtk-3.0/gtk.css` overrides it:

```css
#sn-button {
  padding-left: 2px;
  padding-right: 2px;
}
```

This was measured, not assumed. With 4px padding the gap between two
adjacent SNI icons went from 1px to 9-10px; with 2px it measures 5px. The
user stylesheet is added at screen level while upstream's is attached at
widget level, and the screen-level rule wins the cascade.

Two properties of this route matter:

- **It survives `apt upgrade`.** The stylesheet is a user file. dpkg never
  touches `~/.config/gtk-3.0/gtk.css`.
- **It needs a panel restart.** GTK does not re-read the user stylesheet into
  the running panel. Changing the file and waiting does nothing; the new
  padding appears only after the panel restarts. Verified by changing the
  file to 6px, waiting 15 seconds (no change), then restarting (gap jumped
  to 12-13px).

### What does not work: legacy icons

Legacy XEmbed icons are real X windows in `GtkSocket` children. They have no
widget name to target, and the space between them is a compile-time constant
in `systray-box.c`:

```c
#define SPACING    (2)
...
spacing = box->square_icons ? 0 : SPACING;
```

So the space between legacy icon slots is 2px, hardcoded in the binary, and
no user stylesheet can change it. The only ways to alter it are to rebuild
`libsystray.so` (which `apt upgrade` reverts, see below) or to accept it.

The visible gap between two legacy glyphs is not 2px, because each legacy
icon is a 20x20 window holding a smaller glyph on a 22px slot pitch - on
this panel it measures 7-10px. Do not mistake that for padding you can
tune.

If the user wants equal spacing everywhere, say so plainly rather than
implying the stylesheet fixed it. On a typical XFCE panel the mixed result
is fine: legacy icons already carry their slot spacing, and the stylesheet
adds the missing gap to the SNI ones.

### Applying it

```bash
# 1. edit ~/.config/gtk-3.0/gtk.css (create it if missing)
# 2. restart the panel - see the hazard below
# 3. verify
```

## Restarting the panel safely

`xfce4-panel --restart` killed the panel entirely on this machine. After it,
`pgrep xfce4-panel` returned nothing, the panel window was absent from
`xdotool search`, and a screenshot of the strip showed only wallpaper. The
session manager did not bring it back on its own.

The safe sequence is quit, wait for the session manager, and only launch
manually if nothing came back. `scripts/panel_ab.sh` does this and captures
the result in one step:

```bash
scripts/panel_ab.sh /tmp/strip.png
```

The paths in this skill are relative to the skill's own directory. Run the
commands from there, or prefix them with the skill's path.

The script restarts the panel, so the panel briefly disappears from the
user's desktop. Say that before running it rather than doing it silently -
it is reversible, but it is a visible change to someone's screen.

After any restart, confirm the panel actually came back and that its
configuration survived:

```bash
pgrep -x xfce4-panel
xdotool search --class xfce4-panel getwindowgeometry
xfconf-query -c xfce4-panel -p /panels/panel-1/plugin-ids
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/single-row
```

The `search --class` line can print more than one window (the panel keeps a
utility window as well as the strip). The strip is the one whose geometry is
a thin bar at a screen edge; `panel_ab.sh` picks it by window type.

`plugin-ids` changing length, or `single-row` flipping back to false, means
the restart went wrong. Fix the panel before touching the stylesheet again,
or you will be measuring a broken layout and blame the CSS.

## Measuring the result

Eyeballing a screenshot does not distinguish a 1px gap from a 5px gap. The
plugin draws at pixel scale and the difference is easy to miss.

`scripts/profile_args.py` prints the column runs of non-background pixels in a
crop, with the gap between each:

```bash
python3 -I scripts/profile_args.py /tmp/strip.png 1700 220 9 36
```

The crop arguments are `x width y height` in screen coordinates, which is
also image coordinates because `panel_ab.sh` captures the strip at full
screen width starting at x=0. Pick the region that holds the tray - the
systray wrapper's x range from `xwininfo -tree` gives it to you - and take
`y` and `height` from the panel band, 9 and 36 on a 41px panel.

The background colour defaults to `(46,46,51)`, the XFCE dark panel. On
another theme the profiler would treat the panel itself as foreground and
report one continuous run, so sample the background and pass it:

```bash
convert /tmp/strip.png -crop 1x1+900+20 +repage txt:-   # -> (46,46,51)
python3 -I scripts/profile_args.py /tmp/strip.png 1700 220 9 36 46,46,51
```

```
/tmp/strip.png  crop x1700 w220 y9 h36  bg (46, 46, 51)
  x 1700-1709  w 10   y 26-34  h 9
  x 1719-1743  w 25   y 19-40  h 22   gap 9
  x 1754-1767  w 14   y 23-35  h 13   gap 10
  x 1775-1790  w 16   y 24-36  h 13   gap 7
  x 1800-1803  w 4   y 26-33  h 8   gap 9
  x 1805-1810  w 6   y 26-33  h 8   gap 1
  x 1819-1836  w 18  y 20-39  h 20  gap 8
  x 1842-1861  w 20  y 20-39  h 20  gap 5
  x 1865-1918  w 54  y 16-42  h 27  gap 3
```

The `gap` column is the number, and one run can be one icon or a piece of
one icon. Cross-check against the panel's window tree before naming one -
`xwininfo -tree` gives the real geometry of every legacy icon:

| Run | Icon | Path |
|---|---|---|
| 1754-1767 | printer-queue-indicator | legacy |
| 1775-1790 | NetworkManager Applet | legacy |
| 1800-1810 | IBus Panel (split by its own internal gap) | legacy |
| 1819-1836 | MangoDisk | SNI |
| 1842-1861 | Wox | SNI |
| 1865-1918 | the clock, not an icon | - |

The systray wrapper in the tree is 113px wide at +1751, so it ends at 1864
and the last run is outside the tray plugin. Magnify it before naming it:
`convert strip.png -crop 60x41+1860+9 +repage -scale 400% out.png` shows a
clock (time over date), not an icon.

The gap between the two SNI runs (5px) is the padding the stylesheet added.
The gaps between legacy icons look larger (7-10px) but are not padding: each
legacy icon is a 20x20 window holding a smaller glyph, on a 22px slot pitch.

Capture the **full panel width** starting at screen x=0 - `panel_ab.sh` does
this and computes the band from the live panel geometry - so a column's x in
the crop equals its x on screen. Cropping a narrow region and then profiling
at absolute screen coordinates shifts every measurement by the crop origin -
that mistake costs an hour.

For a change like this, measure before and after rather than trusting either
image. A/B by toggling the stylesheet and re-running the capture is the
check that settles whether a change did anything.

## Surviving `apt upgrade`

dpkg overwrites any file it owns, without asking. So a patched
`libsystray.so` at `/usr/lib/x86_64-linux-gnu/xfce4/panel/plugins/` is
reverted by the next upgrade, silently.

The detector for modified package files:

```bash
dpkg -V xfce4-panel
```

Empty output and exit 0 means the package is stock - no file it owns has
been modified. Any output names the modified files.

Read that limit carefully: `dpkg -V` only looks at files dpkg owns. It says
nothing about your own files, so it cannot tell you that a user-file
customization survived. To prove that, record the value before the upgrade
and compare after:

```bash
# before
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/single-row
# after
xfconf-query -c xfce4-panel -p /plugins/plugin-$SYSTRAY/single-row
grep -A2 '#sn-button' ~/.config/gtk-3.0/gtk.css
```

What survives, and what does not:

| Change | Lives in | Survives `apt upgrade` |
|---|---|---|
| `single-row` flag | `~/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml` | yes |
| Icon padding | `~/.config/gtk-3.0/gtk.css` | yes |
| A tray app + autostart | `~/.local/bin/`, `~/.config/autostart/` | yes, if its runtime deps are packages you still have |
| Patched plugin binary | `/usr/lib/.../libsystray.so` | no - dpkg overwrites it |

## Adding your own app to the tray

`Gtk.StatusIcon` still works for this and is the shortest path - it is the
legacy XEmbed path, so it gets one slot each and no CSS weirdness.

A minimal tray icon that follows a condition:

```python
#!/usr/bin/python3
"""Tray icon that reflects the print queues' job state."""

import warnings

# Gtk.StatusIcon is the legacy XEmbed tray API and every setter on it is
# deprecated in GTK 3, so silence the warnings it raises on each poll.
warnings.simplefilter("ignore", DeprecationWarning)

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

import cups

DONE = (cups.IPP_JOB_CANCELED, cups.IPP_JOB_ABORTED, cups.IPP_JOB_COMPLETED)


def poll(icon):
    try:
        conn = cups.Connection()
        jobs = []
        for job_id, attrs in conn.getJobs(
            requested_attributes=["job-id", "job-state", "job-printer-uri"]
        ).items():
            if attrs.get("job-state") not in DONE:
                jobs.append(attrs)
        icon.set_from_icon_name("printer-symbolic" if not jobs else "printer-printing-symbolic")
        icon.set_tooltip_text("%d queued job(s)" % len(jobs))
    except Exception as exc:
        icon.set_from_icon_name("printer-error-symbolic")
        icon.set_tooltip_text("Print queue unavailable: %s" % exc)
    return True


icon = Gtk.StatusIcon()
icon.set_from_icon_name("printer-symbolic")
GLib.timeout_add_seconds(2, poll, icon)
Gtk.main()
```

Note the API details this version of pycups and GTK 3 actually has:
`cups.getJobs()` does not exist - jobs come from `cups.Connection().getJobs()`,
which returns a dict keyed by job id. In its **plain** form the **values
carry only `job-uri`**, so there is no `job["state"]` to read; the job state
lives in the separate `conn.getJobAttributes(job_id)` call, under the key
`job-state`. Iterating `getJobs().values()` and reading `job["state"]` raises
`KeyError: 'state'`. Pass `requested_attributes=["job-id", "job-state",
"job-printer-uri"]` to `getJobs()` and the same call returns the state and
the owning queue per job, so a poll does not need one `getJobAttributes()`
round trip per job (verified on pycups 2.0.1 against CUPS 2.4.7). And the
GTK 3 method is `set_from_icon_name`, not `set_from_icon`.

`getJobs()` spans **every** queue, so one poll can count jobs for all of
them. Group them by `attrs["job-printer-uri"]` if you need to tell the
printers apart; two identical models are told apart only by serial, and
`conn.getDefault()` returns `None` when no default destination is set, so
never key a tray icon off "the default printer".

Run it with the system interpreter, not whatever `python3` resolves to on
`PATH` - a Homebrew or pyenv build has no `gi`:

```bash
/usr/bin/python3 tray-indicator.py
```

It needs `python3-gi` and `python3-cups` installed.

Two details that matter:

- **Scope it with `OnlyShowIn=XFCE;`.** The Desktop Entry Specification keys
  these off `XDG_CURRENT_DESKTOP`, and `OnlyShowIn` says where the entry
  should show and run. `Hidden=true` is the wrong tool: the spec defines it
  as "strictly equivalent to the `.desktop` file not existing at all, as far
  as that user is concerned", which is a heavier hammer than a tray app
  needs. Put the entry in `~/.config/autostart/` and give it an
  `OnlyShowIn=XFCE;` line:

  ```ini
  [Desktop Entry]
  Type=Application
  Name=printer-queue-indicator
  Exec=/home/you/.local/bin/printer-queue-indicator
  OnlyShowIn=XFCE;
  Terminal=false
  ```

- **Suppress the deprecation noise.** `Gtk.StatusIcon` is deprecated in
  GTK 3, so every setter call raises a `DeprecationWarning`. Filter it
  explicitly or the log fills with noise that hides real problems:

  ```python
  import warnings
  warnings.simplefilter("ignore", DeprecationWarning)
  ```

## Limits of this skill

- The layout details above were read from XFCE 4.18.4 source and spot-checked
  against 4.20.0, which has the same `#sn-button` name and the same provider
  block. Later versions may differ.
- `single-row` and the SNI grid logic are XFCE 4.18/4.20 behaviour. If the
  panel is on a different major version, re-read `plugins/systray/sn-box.c`
  and `sn-config.c` from the matching upstream tag before trusting the
  arithmetic above.
- The legacy path's `SPACING (2)` is a compile-time constant. If a future
  version makes it configurable, this skill's main limitation goes away -
  check `systray-box.c` again.
- Measurements here came from one panel at 1920x40 with `icon-size` 26.
  The arithmetic scales with panel size, but re-measure rather than assume.

## Upstream source

The plugin lives at `gitlab.xfce.org/xfce/xfce4-panel`, path
`plugins/systray/`. `github.com/xfce/xfce4-panel` does not exist - the
mirror is not there. Fetch a specific version with:

```bash
curl -s "https://gitlab.xfce.org/xfce/xfce4-panel/-/raw/xfce4-panel-4.18.4/plugins/systray/sn-box.c"
```

Replace the tag in that URL to read a different release.
